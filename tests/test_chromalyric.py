import sys
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

from core.ass_parser import AssDoc, AssStyle, style_get_color, style_get_float, style_get_int, style_set_color
from core.colors import (
    ass_alpha_to_qt,
    extract_palette_from_qimage,
    format_ass_color,
    nearest_color_name,
    parse_ass_color,
    strip_ass_tags,
)
from core.presets import apply_extracted_colors_to_doc, apply_preset_to_style, extract_style_preset_data
from core.utils import is_newer_version, parse_version
from ui.main_window import MainWindow
from ui.widgets.color_picker import AnglePicker, ImageDropper


SAMPLE_ASS = """[Script Info]
Title: Test Song
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
; Comment inside styles section
Style: Lead,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,2.5,3,2,20,20,20,1
Style: Chorus,Verdana,42,&H00FF00FF,&H00FFFF00,&H00000000,&H64000000,0,-1,0,0,100,100,0,0,1,2,0,8,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\k50}Hello {\\k50}world
Dialogue: 0,0:00:05.00,0:00:08.00,Chorus,,0,0,0,,{\\k40}Sing {\\k60}along
"""


class TestChromaLyric(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_version_comparison(self):
        self.assertEqual(parse_version("v1.14.8"), (1, 14, 8))
        self.assertFalse(is_newer_version("v1.9.2", "v1.14.8"))
        self.assertFalse(is_newer_version("v1.14.8", "v1.14.8"))
        self.assertTrue(is_newer_version("v1.14.9", "v1.14.8"))
        self.assertTrue(is_newer_version("v1.15.0", "v1.14.8"))
        self.assertTrue(is_newer_version("v2.0.0", "v1.14.8"))

    def test_color_parsing_and_formatting(self):
        rgba = parse_ass_color("&H64FF8000")
        self.assertEqual(rgba, (0x00, 0x80, 0xFF, 0x64))
        formatted = format_ass_color(*rgba)
        self.assertEqual(formatted, "&H64FF8000")
        self.assertEqual(ass_alpha_to_qt(0), 255)
        self.assertEqual(ass_alpha_to_qt(255), 0)
        self.assertEqual(nearest_color_name(0x70, 0x80, 0x90), "Matt Joy Slate")
        self.assertEqual(strip_ass_tags("{\\k50}Hello\\NWorld"), "Hello\nWorld")

    def test_decimal_style_get_int_and_float(self):
        st = AssStyle(name="Test", fields={"Outline": "2.6", "Shadow": "1.4", "Invalid": "abc"})
        self.assertEqual(style_get_int(st, "Outline", 0), 3)
        self.assertEqual(style_get_int(st, "Shadow", 0), 1)
        self.assertAlmostEqual(style_get_float(st, "Outline", 0.0), 2.6)
        self.assertEqual(style_get_int(st, "Invalid", 5), 5)

    def test_ass_roundtrip_and_repeated_3d_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")

            doc = AssDoc.load(str(p))
            self.assertEqual(len(doc.styles), 2)
            lead = doc.styles[0]
            self.assertEqual(style_get_int(lead, "Outline"), 2)  # round(2.5) == 2

            # Enable 3D shadow with 5 steps at 135 deg
            lead.fields["ChromaAngle"] = "135"
            lead.fields["Chroma3D"] = "True"
            lead.fields["ChromaSteps"] = "5"
            lead.fields["Shadow"] = "4"

            out1 = Path(tmp) / "out1.ass"
            doc.save_as(str(out1), bg_color_hex="#80112233")
            # Save a second time on the same AssDoc instance to verify idempotence
            out2 = Path(tmp) / "out2.ass"
            doc.save_as(str(out2), bg_color_hex="#80112233")

            text1 = out1.read_text(encoding="utf-8")
            text2 = out2.read_text(encoding="utf-8")
            self.assertEqual(text1, text2)
            self.assertIn("; Comment inside styles section", text1)

            # Reload saved file and check metadata restoration + clean dialogue stripping
            reloaded = AssDoc.load(str(out1))
            self.assertEqual(reloaded.bg_color, "#80112233")
            r_lead = reloaded.styles[0]
            self.assertEqual(r_lead.fields.get("ChromaAngle"), "135")
            self.assertEqual(r_lead.fields.get("Chroma3D"), "True")
            self.assertEqual(r_lead.fields.get("ChromaSteps"), "5")
            self.assertEqual(len(reloaded.all_dialogues), 2)

    def test_palette_extraction_distributes_across_image(self):
        img = QImage(100, 100, QImage.Format.Format_RGB32)
        # Fill top-left corner with black, rest of image with vibrant distinct bands
        img.fill(QColor(10, 10, 10))
        for y in range(20, 50):
            for x in range(20, 80):
                img.setPixelColor(x, y, QColor(240, 30, 60))
        for y in range(50, 80):
            for x in range(20, 80):
                img.setPixelColor(x, y, QColor(20, 200, 220))
        for y in range(80, 100):
            for x in range(20, 80):
                img.setPixelColor(x, y, QColor(250, 210, 20))

        palette = extract_palette_from_qimage(img, max_colors=4)
        self.assertGreaterEqual(len(palette), 3)
        # Ensure vibrant bands were found
        has_red = any(r > 200 and g < 80 for r, g, b in palette)
        has_cyan = any(b > 180 and g > 160 and r < 80 for r, g, b in palette)
        self.assertTrue(has_red)
        self.assertTrue(has_cyan)

    def test_angle_picker_commit_on_release_and_typography_underline_strikeout(self):
        win = MainWindow(app_version="v1.14.8", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")
            win.load_ass(str(p))

            initial_undo_len = len(win.project.undo_stack)

            # Simulate dragging angle picker: preview_shadow_angle shouldn't push undo states
            win.preview_shadow_angle(90)
            win.preview_shadow_angle(135)
            self.assertEqual(len(win.project.undo_stack), initial_undo_len)

            # Releasing commits once
            win.on_shadow_angle_changed(135)
            self.assertEqual(len(win.project.undo_stack), initial_undo_len + 1)

            # Test Underline & Strikeout checkboxes
            win.underline_cb.setChecked(True)
            win.strikeout_cb.setChecked(True)
            st = win.current_style()
            self.assertEqual(st.fields.get("Underline"), "-1")
            self.assertEqual(st.fields.get("StrikeOut"), "-1")


if __name__ == "__main__":
    unittest.main()

