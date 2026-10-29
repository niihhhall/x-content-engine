"""fastfetch wrapper: argument building and output parsing. No web calls."""
import json
import subprocess

import pytest

from engine.research import fastfetch as ff

DONE = {"verdict": "DONE", "report": "DONE | searches 3", "next": "",
        "pages": [{"url": "https://a.example", "title": "A", "text": "t"}, "junk"],
        "sources": 3.5, "p_hit": 0.4}


class FakeRun:
    def __init__(self, stdout):
        self.stdout = stdout
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout=self.stdout, stderr="")


@pytest.fixture
def fake(monkeypatch):
    run = FakeRun("log line\n" + json.dumps(DONE))
    monkeypatch.setattr(ff.subprocess, "run", run)
    return run


def test_research_builds_args_and_parses(fake):
    result = ff.research(["  a b ", "c", ""], pages=6, budget=4, near=["x", " y"], max_chars=900)
    cmd = fake.calls[0][0]
    assert cmd[1].endswith("ff.py")
    assert cmd[2:] == ["research", "a b", "c", "-p", "6", "-b", "4", "-t", "x,y", "-n", "900"]
    assert result.done and result.report.startswith("DONE")
    assert [p["url"] for p in result.pages] == ["https://a.example"]  # non-dict entries dropped
    assert fake.calls[0][1]["env"]["PYTHONIOENCODING"] == "utf-8"


def test_research_angle_limits():
    with pytest.raises(ValueError):
        ff.research(["", "  "])
    with pytest.raises(ValueError):
        ff.research(["1", "2", "3", "4", "5", "6"])


def test_get_needs_http_urls(fake):
    with pytest.raises(ValueError):
        ff.get(["file:///etc/passwd"])
    ff.get(["https://x.example/a"], topic="ai agents", pages=1)
    assert fake.calls[0][0][2:] == ["get", "https://x.example/a", "-q", "ai agents", "-p", "1"]


def test_short_verdict_is_not_done(monkeypatch):
    monkeypatch.setattr(ff.subprocess, "run",
                        FakeRun(json.dumps({"verdict": "SHORT 2/6", "next": "ff get ..."})))
    result = ff.research(["q"])
    assert not result.done and result.next == "ff get ..."


def test_bad_output_raises():
    with pytest.raises(ff.FastfetchError):
        ff.parse_output("no json here")
    with pytest.raises(ff.FastfetchError):
        ff.parse_output("{broken")
    with pytest.raises(ff.FastfetchError):
        ff.parse_output("[1, 2]")


def test_timeout_raises(monkeypatch):
    def boom(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)
    monkeypatch.setattr(ff.subprocess, "run", boom)
    with pytest.raises(ff.FastfetchError, match="timed out"):
        ff.research(["q"], timeout=1)


def test_decide_passes_a_json_file(monkeypatch):
    seen = {}

    def run(cmd, **kwargs):
        with open(cmd[3], encoding="utf-8") as fh:
            seen["req"] = json.load(fh)
        seen["flag"] = cmd[4]
        return subprocess.CompletedProcess(cmd, 0, stdout='{"claims": []}', stderr="")
    monkeypatch.setattr(ff.subprocess, "run", run)
    assert ff.decide({"claims": [{"id": "c1"}]}, learn=False) == {"claims": []}
    assert seen == {"req": {"claims": [{"id": "c1"}]}, "flag": "--no-learn"}


def test_vendored_ff_is_present():
    assert ff.FF_SCRIPT.is_file()
