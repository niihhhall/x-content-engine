"""The no-dash check finds both characters and nothing else."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_no_dashes.py"
spec = importlib.util.spec_from_file_location("check_no_dashes", SCRIPT)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_finds_em_and_en_dash_with_position():
    text = "fine line\nbad \u2014 here\nrange 5\u201310"
    assert check.find_dashes(text) == [(2, 5, "em dash"), (3, 8, "en dash")]


def test_plain_hyphens_and_double_hyphens_pass():
    assert check.find_dashes("a - b, 5-10, x--y, U+2014 named only") == []


def test_read_text_any_suffix_binary_and_bad_encoding(tmp_path):
    html = tmp_path / "page.html"
    html.write_text("<p>a \u2014 b</p>", encoding="utf-8")
    assert check.find_dashes(check.read_text(html)) == [(1, 6, "em dash")]

    binary = tmp_path / "blob.bin"
    binary.write_bytes(b"\x89PNG\0\0data")
    assert check.read_text(binary) is None

    latin = tmp_path / "notes.txt"
    latin.write_bytes("caf\u00e9".encode("latin-1"))
    try:
        check.read_text(latin)
    except UnicodeDecodeError:
        pass
    else:
        raise AssertionError("a non-UTF-8 text file must raise, so the check fails on it")


def _fake_repo(monkeypatch, tmp_path, files, staged=None):
    """Point the check at tmp_path with a fixed file list and staged contents."""
    for rel, data in files.items():
        (tmp_path / rel).write_bytes(data)
    staged = staged or {}
    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "candidate_files", lambda: sorted(files))
    monkeypatch.setattr(check, "staged_files", lambda: sorted(staged))
    monkeypatch.setattr(check, "staged_bytes", lambda rel: staged[rel])


def test_main_scans_html_end_to_end(monkeypatch, tmp_path, capsys):
    _fake_repo(monkeypatch, tmp_path, {"page.html": "<p>a \u2013 b</p>".encode(), "ok.md": b"fine"})
    assert check.main() == 1
    assert "page.html:1:6: en dash" in capsys.readouterr().out


def test_main_catches_dash_only_in_staged_version(monkeypatch, tmp_path, capsys):
    _fake_repo(monkeypatch, tmp_path, {"notes.md": b"clean on disk"},
               staged={"notes.md": "staged \u2014 dash".encode()})
    assert check.main() == 1
    assert "notes.md (staged):1:8: em dash" in capsys.readouterr().out


def test_main_passes_clean_repo(monkeypatch, tmp_path):
    _fake_repo(monkeypatch, tmp_path, {"a.py": b"x = 1  # 5-10", "b.md": b"ok"},
               staged={"a.py": b"x = 1  # 5-10"})
    assert check.main() == 0
