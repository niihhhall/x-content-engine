"""Fact check gate: a draft with an unchecked public fact never reaches Slack.

Input is the list of claims in a draft, one true or false fact each, with the
value the draft states (`answer`). The draft writer (MARKEYE-118) produces this
list; for now the caller builds it.

The loop follows fastfetch's web-vs-memory rule (vendor/fastfetch/docs/WEB-VS-MEMORY.md):

1. `ff decide` routes every claim: answer from memory, search, or wait.
2. Each claim to search gets `ff research` on its angles.
3. A judge reads each page and says which answer it gives (its stance), or "".
4. Repeat 1 to 3 until decide says done, at most `max_rounds` times.

Gate (all must hold, or the draft is held):
- every public claim ends with a label in `pass_labels` (default: verified, likely),
- the answer the web supports matches the value the draft states,
- every personal claim (`kind="own"`) names its story-bank entry (`story_bank_ref`).
  Personal facts are never checked on the web and never invented.

The judge is the only step that needs a language model. Until the LLM client
exists (MARKEYE-114) the default judge takes no side, so every public claim
stays unconfirmed and the draft is held. That is the safe default.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

import psycopg

from ..config import load_settings
from ..research import fastfetch
from ..sources.runlog import run_logged

DEFAULT_PASS_LABELS = ("verified", "likely")
LOCAL_LABELS = {"user", "context", "compute", "reason"}   # routes with no web question
PERSONAL_KINDS = {"own"}
MAX_CLAIMS = 20


@dataclass
class Claim:
    id: str                      # short id, e.g. "c1" (ff cuts ids at 60 characters)
    text: str                    # the fact as one sentence
    answer: str = ""             # the value the draft states, e.g. "25,000 characters"
    angles: list[str] = field(default_factory=list)   # 3 to 5 search angles
    kind: str = "fact"           # fact | own | math | ... (WEB-VS-MEMORY "kind")
    half_life_days: float | str | None = None
    prominence: float | None = None
    stakes: float | None = None
    expect: str | None = None    # best source class: primary, expert, reference, press, ...
    official: list[str] = field(default_factory=list)
    story_bank_ref: str | None = None   # required for kind="own"


class Judge(Protocol):
    def __call__(self, claim: Claim, pages: list[dict]) -> list[str]:
        """One stance per page: the answer that page gives, or "" if it takes no side."""


def no_judge(claim: Claim, pages: list[dict]) -> list[str]:
    """The safe default until the LLM judge exists: no page takes a side."""
    return [""] * len(pages)


@dataclass
class ClaimResult:
    id: str
    text: str
    stated: str
    label: str
    web_answer: str | None
    passed: bool
    why: str
    sources: list[str] = field(default_factory=list)


@dataclass
class FactCheck:
    passed: bool
    claims: list[ClaimResult]
    report: str
    rounds: int

    def held_reasons(self) -> list[str]:
        return [f"{c.id}: {c.why}" for c in self.claims if not c.passed]

    def as_json(self) -> dict:
        """For `drafts.voice_report` and the Slack card."""
        return {"passed": self.passed, "report": self.report, "rounds": self.rounds,
                "claims": [vars(c) for c in self.claims]}


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _request_claim(c: Claim, state: dict) -> dict:
    # No "votes": the draft's value is the thing under test, not a memory to trust. With no
    # votes and no cutoff, ff starts every answer equal and lets the pages decide.
    out: dict = {"id": c.id, "text": c.text, "kind": c.kind}
    for key in ("half_life_days", "prominence", "stakes", "expect"):
        value = getattr(c, key)
        if value is not None:
            out[key] = value
    if c.official:
        out["official"] = c.official
    out["pages"] = state["pages"]
    out["batches_done"] = state["done"]
    out["batches_found"] = state["found"]
    return out


def _settings() -> dict:
    return load_settings().get("factcheck") or {}


def check(claims: list[Claim], *, judge: Judge = no_judge, conn: psycopg.Connection | None = None,
          max_rounds: int | None = None, pass_labels: tuple[str, ...] | None = None,
          decide=fastfetch.decide, research=fastfetch.research,
          today: str | None = None) -> FactCheck:
    """Run the fact check loop over a draft's claims and return the gate result."""
    if len(claims) > MAX_CLAIMS:
        raise ValueError(f"at most {MAX_CLAIMS} claims per draft")
    ids = [c.id for c in claims]
    if len(set(ids)) != len(ids) or any(not i or len(i) > 60 for i in ids):
        raise ValueError("claim ids must be unique, non-empty and at most 60 characters")
    cfg = _settings()
    # None means "not given"; an explicit 0 rounds or () labels is respected
    if max_rounds is None:
        max_rounds = cfg.get("max_rounds", 3)
    max_rounds = max(0, int(max_rounds))
    if pass_labels is None:
        pass_labels = cfg.get("pass_labels", DEFAULT_PASS_LABELS)
    pass_labels = tuple(str(x).lower() for x in pass_labels)

    for c in claims:                      # "Own" and "own" are the same kind
        c.kind = (c.kind or "fact").strip().lower()
    personal = [c for c in claims if c.kind in PERSONAL_KINDS]
    public = [c for c in claims if c.kind not in PERSONAL_KINDS]
    if public and judge is no_judge:
        # nothing can be confirmed without a judge, so do not spend search quota
        held = [ClaimResult(c.id, c.text, c.answer, "unchecked", None, False,
                            "no judge yet: public facts cannot be confirmed (MARKEYE-114)") for c in public]
        results = held + [_personal_result(c) for c in personal]
        return FactCheck(False, results, "held: no judge", 0)
    state = {c.id: {"pages": [], "done": 0, "found": 0} for c in public}
    by_id = {c.id: c for c in public}
    decision: dict = {"claims": [], "report": "no public claims", "done": True}
    rounds = 0

    while public:
        request = {"now": today or date.today().isoformat(), "mode": "research",
                   "claims": [_request_claim(c, state[c.id]) for c in public]}
        decision = decide(request, learn=False)
        if decision.get("done") or rounds >= max_rounds:
            break
        todo = [t for t in decision.get("todo") or [] if t.get("id") in by_id]
        if not todo:
            break
        rounds += 1
        for item in todo:
            claim = by_id[item["id"]]
            angles = claim.angles or [claim.text]
            pages = _search(claim, angles, int(item.get("ask_pages") or 6), conn, research)
            stances = list(judge(claim, pages)) if pages else []
            stances += [""] * (len(pages) - len(stances))
            st = state[claim.id]
            for page, stance in zip(pages, stances):
                st["pages"].append({"url": page.get("url"), "text": (page.get("text") or "")[:1500],
                                    "stance": stance or ""})
            st["done"] += 1
            st["found"] += 1 if any(stances) else 0

    results = [_public_result(c, decision, state[c.id], pass_labels) for c in public]
    results += [_personal_result(c) for c in personal]
    passed = all(r.passed for r in results)
    report = decision.get("report") or ""
    return FactCheck(passed, results, report, rounds)


def _search(claim: Claim, angles: list[str], pages: int, conn, research) -> list[dict]:
    """One ff research batch for one claim. A failed search counts as a batch with no pages."""
    holder: dict = {}

    def fetch():
        res = research(angles[:fastfetch.MAX_ANGLES], pages=max(1, min(pages, 20)))
        holder["res"] = res
        return res.pages, {"verdict": res.verdict, "report": res.report}

    angles = [a.strip() for a in angles if a and a.strip()]
    if not angles:                       # nothing to search: the claim stays unconfirmed
        return []
    try:
        if conn is not None:
            run_logged(conn, "factcheck", "fastfetch", f"{claim.id}: {claim.text}"[:500], fetch)
        else:
            fetch()
    except (fastfetch.FastfetchError, ValueError):
        return []
    return holder["res"].pages


def _public_result(c: Claim, decision: dict, st: dict, pass_labels) -> ClaimResult:
    row = next((r for r in decision.get("claims") or [] if r.get("id") == c.id), {})
    label = str(row.get("label") or "unchecked")
    web_answer = row.get("answer")
    sources = [p["url"] for p in st["pages"] if p.get("stance") and p.get("url")]
    if label in LOCAL_LABELS:
        return ClaimResult(c.id, c.text, c.answer, label, web_answer, True,
                           f"no web question ({label})", sources)
    if label == "searching":
        return ClaimResult(c.id, c.text, c.answer, "unconfirmed", web_answer, False,
                           f"still unconfirmed after {st['done']} search rounds", sources)
    if label not in pass_labels:
        why = f"label {label}: {row.get('why') or 'not confirmed'}"
        return ClaimResult(c.id, c.text, c.answer, label, web_answer, False, why, sources)
    if row.get("stale_risk"):
        return ClaimResult(c.id, c.text, c.answer, label, web_answer, False, "may be out of date", sources)
    if not _norm(c.answer):
        return ClaimResult(c.id, c.text, c.answer, label, web_answer, False,
                           "draft states no value to compare with the web", sources)
    if _norm(web_answer) != _norm(c.answer):
        why = f"web says {web_answer!r}, draft says {c.answer!r}"
        return ClaimResult(c.id, c.text, c.answer, label, web_answer, False, why, sources)
    if not sources:
        return ClaimResult(c.id, c.text, c.answer, label, web_answer, False,
                           "no opened page backs it", sources)
    return ClaimResult(c.id, c.text, c.answer, label, web_answer, True, f"{label}, {len(sources)} sources",
                       sources)


def _personal_result(c: Claim) -> ClaimResult:
    if c.story_bank_ref:
        return ClaimResult(c.id, c.text, c.answer, "user", None, True,
                           f"from story bank: {c.story_bank_ref}")
    return ClaimResult(c.id, c.text, c.answer, "user", None, False,
                       "personal fact without a story-bank entry; never invent it")
