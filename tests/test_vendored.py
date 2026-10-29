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


def test_personal_handle_from_quoted_dotenv(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text('X_HANDLE="@Quoted_User"  # mine\n', encoding="utf-8")
    monkeypatch.delenv("X_HANDLE", raising=False)
    monkeypatch.setattr(secrets_check, "ROOT", tmp_path)
    assert secrets_check.personal_handle() == "quoted_user"


def test_handle_only_in_staged_version_fails(monkeypatch, tmp_path, capsys):
    (tmp_path / "notes.md").write_text("clean on disk", encoding="utf-8")
    monkeypatch.setenv("X_HANDLE", "some_user")
    monkeypatch.setattr(secrets_check, "ROOT", tmp_path)
    monkeypatch.setattr(secrets_check, "candidate_files", lambda: ["notes.md"])
    monkeypatch.setattr(secrets_check, "staged_files", lambda: ["notes.md"])
    monkeypatch.setattr(secrets_check, "staged_text", lambda rel: "follow @some_user")
    assert secrets_check.main() == 1
    assert "notes.md (staged): contains your X handle" in capsys.readouterr().out


def test_encoding_check_flags_bare_path_open():
    import ast
    enc_spec = importlib.util.spec_from_file_location("check_text_encoding",
                                                      SCRIPTS / "check_text_encoding.py")
    enc = importlib.util.module_from_spec(enc_spec)
    enc_spec.loader.exec_module(enc)
    tree = ast.parse("p.open()\nwebbrowser.open(url)\np.open('rb')\nopen(x)\np.open(encoding='utf-8')")
    assert sorted(line for line, _ in enc.unencoded_text_io(tree)) == [1, 4]
