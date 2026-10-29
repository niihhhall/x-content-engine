import json
import os
import subprocess

PY = r".venv\Scripts\python"


def sh(*cmd, env=None):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    return p.returncode, (p.stdout + p.stderr).strip()


for s in ("check_no_secrets", "check_frontmatter", "check_markdown_references", "check_no_dashes",
          "check_text_encoding"):
    code, out = sh(PY, f"scripts/{s}.py")
    print(out.splitlines()[-1])
    assert code == 0, s
code, out = sh(PY, "-m", "pytest", "-q", "tests", "-p", "no:asyncio", env={**os.environ, "PYTHONPATH": "src"})
print(out.splitlines()[-1])
assert code == 0, out[-2000:]

sh("git", "add", "-A")
print(sh("git", "commit", "-q", "-m", "Fix review: safer gate, enrich never raises, URL match, docs",
         "-m", "factcheck: explicit max_rounds=0 and pass_labels respected, kind compared case-insensitively, "
               "a public claim with no stated value is held. enrich caps angles at 5 and turns bad input into "
               "SHORT. news.pick_page only accepts the requested URL. runlog documents its transaction contract. "
               "Steering: commit each finished change set; bounded wait for review bots. 5 new tests.")[1])
print(sh("git", "push", "-q", "origin", "x-content-updater")[1])

REPO = "repos/niihhhall/x-content-engine"
REPLIES = {
    4412487061: "Fixed: enrich caps angles at 5 and turns blank or invalid angles (ValueError) into a SHORT result. Test added.",
    4412487082: "Fixed: max_rounds and pass_labels are compared with None, so 0 rounds and an empty label set are respected. Test added for max_rounds=0.",
    4412487090: "Fixed: pick_page now only accepts the page for the requested URL (trailing slash and case ignored). Test added.",
    4412498921: "Fixed: the docstring shows ArticleResult and its statuses (stored, exists, off_topic, short, failed).",
    4412498934: "Fixed: run_logged's docstring now states it takes over the connection's transactions and that callers pass a connection with no pending writes.",
    4412498946: "Fixed: build.md says 0.3.0 is on main and 0.4.0 is in this PR.",
    4412567014: "Fixed: claim kinds are lowercased before the personal/public split, so 'Own' needs a story-bank entry too. Test added.",
    4412567015: "Fixed: a public claim with no stated value is held ('draft states no value to compare with the web'). Test added.",
    4412620879: "Fixed: the three rules now say commit each finished change set, after its checks, with the status-file edits in the same commit.",
    4412620905: "Fixed: git-workflow.md now sets a 15 minute wait per round, one retry for a silent bot, and says a repeated already-answered finding is noted and reported; ready when CI is green and no new actionable finding is open.",
}
for cid, body in REPLIES.items():
    code, out = sh("gh", "api", "-X", "POST", f"{REPO}/pulls/6/comments/{cid}/replies", "-f", f"body={body}")
    print("replied", cid, "ok" if code == 0 else out[:120])
for body in ("/alex", "@macroscope-app please review this PR."):
    sh("gh", "pr", "comment", "6", "--body", body)
print("re-review requested")
