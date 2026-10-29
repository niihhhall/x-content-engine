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
