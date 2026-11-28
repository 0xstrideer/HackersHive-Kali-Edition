import tempfile
import unittest
from pathlib import Path

from core.textedit import MarkerError, block_get, block_set, ini_get, ini_set
from core.utils import (UnsafePathError, ensure_within, hex_to_rgba, is_font, normalize_hex, rgba_to_hex,
                        safe_relative)
from core.xfconf import XfValue, parse_get_output


class HexTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_hex("ffd000"), "#FFD000")
        self.assertEqual(normalize_hex("#fd0"), "#FFDD00")
        for bad in ("#GGGGGG", "FFD00", "", None, "#FFD0000"):
            with self.assertRaises(ValueError):
                normalize_hex(bad)

    def test_rgba_roundtrip(self):
        rgba = hex_to_rgba("#FFD000", 0.5)
        self.assertEqual(rgba[3], 0.5)
        self.assertEqual(rgba_to_hex(rgba), ("#FFD000", 0.5))

    def test_font(self):
        self.assertTrue(is_font("Fira Code 11"))
        self.assertFalse(is_font("Fira Code"))
        self.assertFalse(is_font("Bad;rm -rf 11\n"))


class PathTests(unittest.TestCase):
    def test_safe_relative(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(safe_relative(base, "a/b.png"), (base / "a/b.png").resolve())
            for bad in ("../x", "/etc/passwd", "~/x", "a/../../x"):
                with self.assertRaises(UnsafePathError):
                    safe_relative(base, bad)
            with self.assertRaises(UnsafePathError):
                ensure_within(base.parent, base)


class BlockTests(unittest.TestCase):
    def test_insert_replace_remove_preserves_rest(self):
        original = "export A=1\n# comentário\n"
        text = block_set(original, "PROMPT", "hash", "PROMPT='x'")
        self.assertIn("export A=1", text)
        self.assertEqual(block_get(text, "PROMPT", "hash"), "PROMPT='x'")
        text = block_set(text, "PROMPT", "hash", "PROMPT='y'")
        self.assertEqual(block_get(text, "PROMPT", "hash"), "PROMPT='y'")
        self.assertEqual(text.count("KTC:PROMPT BEGIN"), 1)
        self.assertEqual(block_set(text, "PROMPT", "hash", None), original)

    def test_css_block_and_unclosed_marker(self):
        text = block_set("", "ACCENT", "css", "a { color: red; }")
        self.assertTrue(text.startswith("/* >>> KTC:ACCENT"))
        broken = text.splitlines()[0] + "\nfoo\n"
        with self.assertRaises(MarkerError):
            block_set(broken, "ACCENT", "css", None)


class IniTests(unittest.TestCase):
    SAMPLE = "[General]\nfontFamily=Fira Code\nfontSize=10\n\n[Shortcuts]\nCopy=Ctrl+Shift+C\n"

    def test_get_set_preserves(self):
        self.assertEqual(ini_get(self.SAMPLE, "General", "fontSize"), "10")
        text = ini_set(self.SAMPLE, "General", "colorScheme", "Hive")
        self.assertEqual(ini_get(text, "General", "colorScheme"), "Hive")
        self.assertEqual(ini_get(text, "Shortcuts", "Copy"), "Ctrl+Shift+C")
        self.assertLess(text.index("colorScheme"), text.index("[Shortcuts]"))
        self.assertEqual(ini_set(text, "General", "colorScheme", None), self.SAMPLE)

    def test_new_section_and_top_level(self):
        text = ini_set("", "General", "colorScheme", "X")
        self.assertEqual(text, "[General]\ncolorScheme=X\n")
        rc = ini_set("button-title=Menu\n", None, "button-icon", "/a.png")
        self.assertEqual(ini_get(rc, None, "button-icon"), "/a.png")
        with self.assertRaises(ValueError):
            ini_set("", "General", "x", "a\nb")


class XfconfParseTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_get_output("Kali-Dark\n"), ["Kali-Dark"])
        out = "Value is an array with 4 items:\n\n0.020000\n0.020000\n0.020000\n1.000000\n"
        self.assertEqual(parse_get_output(out), ["0.020000"] * 3 + ["1.000000"])

    def test_same_as_numeric(self):
        value = XfValue.array_of("double", [0.02, 0.02, 0.02, 1.0])
        self.assertTrue(value.same_as(["0.020000", "0.020000", "0.020000", "1.000000"]))
        self.assertTrue(XfValue.of("bool", True).same_as(["true"]))
        self.assertFalse(XfValue.of("string", "a").same_as(None))


if __name__ == "__main__":
    unittest.main()
