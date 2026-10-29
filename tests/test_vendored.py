"""Vendored path list and the personal handle guard."""
import importlib.util
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _vendored  # noqa: E402

spec = importlib.util.spec_from_file_location("check_no_secrets", SCRIPTS / "check_no_secrets.py")
secrets_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(secrets_check)


def test_manifest_lists_last30days():
    assert ".kiro/skills/last30days/" in _vendored.vendored_prefixes()


def test_is_vendored_matches_prefix_only():
    prefixes = (".kiro/skills/last30days/",)
    assert _vendored.is_vendored(".kiro/skills/last30days/SKILL.md", prefixes)
    assert _vendored.is_vendored(".kiro\\skills\\last30days\\scripts\\x.py", prefixes)
    assert not _vendored.is_vendored(".kiro/skills/x-post-writer/SKILL.md", prefixes)


def test_manifest_without_block_vendors_nothing(tmp_path):
    manifest = tmp_path / "VENDORED.md"
    manifest.write_text("# nothing here\n", encoding="utf-8")
    assert _vendored.vendored_prefixes(manifest) == ()


def test_personal_handle_from_env(monkeypatch):
    monkeypatch.setenv("X_HANDLE", "@Some_User")
    assert secrets_check.personal_handle() == "some_user"
