"""keys.json setup / check / repair. Nothing here may print a key value or lose a readable key."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from ffcore import engines, keyset

SECRET = "sk-THIS-MUST-NEVER-PRINT-123456"


class Keyset(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ff-keys-")
        self.path = os.path.join(self.tmp, "keys.json")
        for p in (mock.patch.object(keyset, "PATH", self.path), mock.patch.object(engines, "BASE", self.tmp)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _raw(self, text, bom=False):
        with open(self.path, "w", encoding="utf-8-sig" if bom else "utf-8") as f:
            f.write(text)

    def _out(self, fn, *a):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = fn(*a)
        self.assertNotIn(SECRET, buf.getvalue())
        return code, buf.getvalue()

    def test_missing_and_empty_file_are_fine(self):
        self.assertEqual(keyset.read(self.path), ({}, ""))
        self._raw("   ")
        self.assertEqual(keyset.read(self.path), ({}, ""))

    def test_missing_comma_keeps_every_key(self):                 # the real failure of 23 Oct 2026
        self._raw('{\n  "FF_PARALLEL_KEY": "p1",\n  "FF_TAVILY_KEY": "t1"\n"FF_SERPER_KEY": "%s"\n}\n' % SECRET)
        keys, err = keyset.read(self.path)
        self.assertIn("broken", err)
        self.assertEqual(keys, {"FF_PARALLEL_KEY": "p1", "FF_TAVILY_KEY": "t1", "FF_SERPER_KEY": SECRET})
        self.assertEqual(engines.keys().get("FF_SERPER_KEY"), SECRET)   # lanes keep working

    def test_notepad_bom_is_read(self):
        self._raw('{"FF_TAVILY_KEY": "t1"}', bom=True)
        self.assertEqual(keyset.read(self.path), ({"FF_TAVILY_KEY": "t1"}, ""))
        self.assertEqual(engines.keys().get("FF_TAVILY_KEY"), "t1")

    def test_wrong_shapes_never_raise(self):
        for raw in ("[]", "null", "42", '"x"', "{", "}{", '{"a": [1,2]}', "\x00\xff", '{"FF_TAVILY_KEY": null}'):
            self._raw(raw)
            keys, err = keyset.read(self.path)
            self.assertIsInstance(keys, dict, raw)
            self.assertIsInstance(engines.keys(), dict, raw)

    def test_env_overrides_file(self):
        self._raw('{"FF_TAVILY_KEY": "file"}')
        with mock.patch.dict(os.environ, {"FF_TAVILY_KEY": "env"}):
            self.assertEqual(engines.keys()["FF_TAVILY_KEY"], "env")

    def test_write_is_complete_and_keeps_extras(self):
        keyset.write({"FF_TAVILY_KEY": "t1", "MY_OTHER": "x"})
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(set(keyset.NAMES) - set(data), set())
        self.assertEqual((data["FF_TAVILY_KEY"], data["MY_OTHER"], data["FF_SERPER_KEY"]), ("t1", "x", ""))
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_check_reports_without_values(self):
        self._raw('{"FF_SERPER_KEY": "%s"}' % SECRET)
        code, out = self._out(keyset.check)
        self.assertEqual(code, 0)
        self.assertRegex(out, r"FF_SERPER_KEY\s+set")
        self._raw('{"FF_SERPER_KEY": "%s"' % SECRET)
        code, out = self._out(keyset.check)
        self.assertEqual(code, 1)
        self.assertIn("ff keys --fix", out)

    def test_fix_rebuilds_and_is_idempotent(self):
        self._raw('{"FF_TAVILY_KEY": "t1" "FF_SERPER_KEY": "%s"}' % SECRET)
        self.assertEqual(self._out(keyset.fix)[0], 0)
        self.assertEqual(keyset.read(self.path)[1], "")
        self.assertEqual(keyset.read(self.path)[0]["FF_SERPER_KEY"], SECRET)
        code, out = self._out(keyset.fix)
        self.assertIn("Nothing changed", out)

    def test_wizard_without_keyboard_writes_blanks_and_keeps_keys(self):
        self._raw('{"FF_SERPER_KEY": "%s"}' % SECRET)
        with mock.patch("sys.stdin", io.StringIO("")):
            code, out = self._out(keyset.wizard)
        self.assertEqual(code, 0)
        keys = keyset.read(self.path)[0]
        self.assertEqual(keys["FF_SERPER_KEY"], SECRET)
        self.assertEqual(keys["FF_TAVILY_KEY"], "")

    def test_wizard_with_keyboard(self):
        tty = io.StringIO()
        tty.isatty = lambda: True
        answers = iter(["new-p", "", "-", ""])           # set, keep, clear, keep (NAMES order)
        self._raw('{"FF_TAVILY_KEY": "old-t", "FF_SERPER_KEY": "%s"}' % SECRET)
        with mock.patch("sys.stdin", tty), mock.patch.object(keyset.getpass, "getpass", lambda *_: next(answers)):
            self._out(keyset.wizard)
        keys = keyset.read(self.path)[0]
        want = dict(zip(keyset.NAMES, ["new-p", keys[keyset.NAMES[1]], "", keys[keyset.NAMES[3]]]))
        self.assertEqual({n: keys[n] for n in keyset.NAMES}, want)
        self.assertEqual(keys[keyset.NAMES[2]], "")

    def test_every_key_lane_has_a_where_to_get_it_line(self):
        self.assertEqual(set(keyset.NAMES), set(keyset.WHERE))

    def test_defaults_follow_the_current_path(self):
        """Regression (23 Oct 2026): a default bound at import time made tests overwrite the
        real keys.json. Every call without a path must use keyset.PATH as it is NOW."""
        keyset.write({"FF_TAVILY_KEY": "t1"})
        self.assertTrue(os.path.exists(self.path))
        self.assertEqual(keyset.read()[0]["FF_TAVILY_KEY"], "t1")
        import inspect
        for fn in (keyset.read, keyset.write):
            self.assertIsNone(inspect.signature(fn).parameters["path"].default, fn.__name__)


class RealFileUntouched(unittest.TestCase):
    """The whole keys suite must leave the real keys.json byte-for-byte as it was."""

    def test_suite_does_not_touch_real_file(self):
        real = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "keys.json")
        before = open(real, "rb").read() if os.path.exists(real) else None
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Keyset)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        after = open(real, "rb").read() if os.path.exists(real) else None
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
