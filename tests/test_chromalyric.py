import sys
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton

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
from ui.widgets.color_picker import AnglePicker, ChromaPickerWindow, ImageDropper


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

    def test_outline_wipe_roundtrip_toggle_and_shadow_stacking(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")

            doc = AssDoc.load(str(p))
            lead = doc.styles[0]
            lead.fields["ChromaOutlineWipe"] = "True"
            style_set_color(lead, "ChromaOutlineWipeColor", (255, 0, 0, 0))

            out1 = Path(tmp) / "ow1.ass"
            doc.save_as(str(out1), bg_color_hex="#000000")
            out2 = Path(tmp) / "ow2.ass"
            doc.save_as(str(out2), bg_color_hex="#000000")

            text1 = out1.read_text(encoding="utf-8")
            text2 = out2.read_text(encoding="utf-8")
            self.assertEqual(text1, text2)
            self.assertIn("ChromaOutlineWipe", text1)
            self.assertIn(r"\iclip(", text1)
            self.assertIn(r"\clip(", text1)
            self.assertIn('"outline_wipe":true', text1)

            # Reload and re-save -> identical output and logical dialogue count unchanged
            reloaded = AssDoc.load(str(out1))
            self.assertEqual(len(reloaded.all_dialogues), 2)
            self.assertEqual(reloaded.styles[0].fields.get("ChromaOutlineWipe"), "True")
            self.assertEqual(style_get_color(reloaded.styles[0], "ChromaOutlineWipeColor"), (255, 0, 0, 0))
            out3 = Path(tmp) / "ow3.ass"
            reloaded.save_as(str(out3), bg_color_hex="#000000")
            self.assertEqual(out3.read_text(encoding="utf-8"), text1)

            # Combine with 2D shadow and 3D shadow
            reloaded.styles[0].fields["Shadow"] = "4"
            reloaded.styles[0].fields["Chroma3D"] = "False"
            out_2d = Path(tmp) / "ow_2d.ass"
            reloaded.save_as(str(out_2d), bg_color_hex="#000000")
            text_2d = out_2d.read_text(encoding="utf-8")
            self.assertIn("ChromaShadow2D", text_2d)
            reloaded_2d = AssDoc.load(str(out_2d))
            self.assertEqual(len(reloaded_2d.all_dialogues), 2)
            self.assertEqual(reloaded_2d.styles[0].fields.get("Chroma3D", "False"), "False")

            reloaded_2d.styles[0].fields["Chroma3D"] = "True"
            reloaded_2d.styles[0].fields["ChromaSteps"] = "4"
            out_3d = Path(tmp) / "ow_3d.ass"
            reloaded_2d.save_as(str(out_3d), bg_color_hex="#000000")
            reloaded_3d = AssDoc.load(str(out_3d))
            self.assertEqual(len(reloaded_3d.all_dialogues), 2)
            self.assertEqual(reloaded_3d.styles[0].fields.get("Chroma3D"), "True")
            self.assertEqual(reloaded_3d.styles[0].fields.get("ChromaOutlineWipe"), "True")

            # Turning outline wipe OFF restores clean single-layer dialogue with \k tags intact
            reloaded_3d.styles[0].fields["ChromaOutlineWipe"] = "False"
            reloaded_3d.styles[0].fields["Shadow"] = "0"
            reloaded_3d.styles[0].fields["Chroma3D"] = "False"
            out_off = Path(tmp) / "ow_off.ass"
            reloaded_3d.save_as(str(out_off), bg_color_hex="#000000")
            text_off = out_off.read_text(encoding="utf-8")
            self.assertNotIn("ChromaOutlineWipe", text_off)
            self.assertNotIn(r"\iclip(", text_off)
            self.assertIn(r"\k50", text_off)

    def test_outline_wipe_fallback_without_metadata_and_fontsize_recalc(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "no_meta.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")
            doc = AssDoc.load(str(p))
            doc.styles[0].fields["ChromaOutlineWipe"] = "True"
            style_set_color(doc.styles[0], "ChromaOutlineWipeColor", (0, 255, 0, 0))
            baked_path = Path(tmp) / "baked.ass"
            doc.save_as(str(baked_path))

            # Strip the chromalyric_style_meta comment to test fallback detection
            stripped_lines = [
                ln for ln in baked_path.read_text(encoding="utf-8").splitlines()
                if not ln.startswith("; chromalyric_style_meta:")
            ]
            no_meta_path = Path(tmp) / "stripped_meta.ass"
            no_meta_path.write_text("\n".join(stripped_lines) + "\n", encoding="utf-8")

            reloaded = AssDoc.load(str(no_meta_path))
            self.assertEqual(reloaded.styles[0].fields.get("ChromaOutlineWipe"), "True")
            self.assertEqual(style_get_color(reloaded.styles[0], "ChromaOutlineWipeColor"), (0, 255, 0, 0))

            # Changing Fontsize recalculates \clip coordinates
            reloaded.styles[0].fields["Fontsize"] = "96"
            bigger_path = Path(tmp) / "bigger.ass"
            reloaded.save_as(str(bigger_path))
            self.assertNotEqual(
                baked_path.read_text(encoding="utf-8"),
                bigger_path.read_text(encoding="utf-8"),
            )

    def test_outline_wipe_presets_preview_and_mainwindow_ui(self):
        win = MainWindow(app_version="v1.15.0", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")
            win.load_ass(str(p))

            self.assertFalse(win.outline_wipe_cb.isChecked())
            self.assertFalse(win.sw_outline_wipe.isEnabled())

            win.outline_wipe_cb.setChecked(True)
            self.assertTrue(win.sw_outline_wipe.isEnabled())
            st = win.current_style()
            self.assertEqual(st.fields.get("ChromaOutlineWipe"), "True")

            style_set_color(st, "ChromaOutlineWipeColor", (255, 40, 80, 0))
            win.on_style_selected(0)
            preset_data = win.get_current_style_colors()
            self.assertTrue(preset_data["outline_wipe"])
            self.assertEqual(preset_data["outline_wipe_color"], (255, 40, 80, 0))

            # Untouched style always extracts explicit outline_wipe=False
            untouched_data = extract_style_preset_data(win.project.doc.styles[1])
            self.assertIn("outline_wipe", untouched_data)
            self.assertFalse(untouched_data["outline_wipe"])

            # Apply legacy preset (no outline_wipe keys) -> explicitly turns Outline Wipe OFF
            win.project.doc.styles[1].fields["ChromaOutlineWipe"] = "True"
            legacy_preset = {
                "primary": (255, 255, 255, 0),
                "secondary": (0, 255, 255, 0),
                "outline": (0, 0, 0, 0),
                "shadow_color": (0, 0, 0, 100),
                "outline_thick": 2,
                "shadow_dist": 0,
            }
            apply_preset_to_style(win.project.doc.styles[1], legacy_preset)
            self.assertEqual(win.project.doc.styles[1].fields.get("ChromaOutlineWipe"), "False")

            # Render preview widget with outline wipe ON
            img = win.preview.grab().toImage()
            self.assertFalse(img.isNull())

            # Undo disables outline wipe checkbox again
            self.assertTrue(win.project.undo())
            win._refresh_ui_after_state_change()
            self.assertFalse(win.outline_wipe_cb.isChecked())

    def test_ffmpeg_libass_renders_chromalyric_outline_wipe_with_3d_shadow(self):
        import shutil
        import subprocess
        ffmpeg = shutil.which("ffmpeg") or (r"C:\ffmpeg\bin\ffmpeg.exe" if Path(r"C:\ffmpeg\bin\ffmpeg.exe").is_file() else None)
        if not ffmpeg:
            self.skipTest("FFmpeg not installed")

        ass_src = """[Script Info]
Title: Pixel Test
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,120,&H0000FFFF,&H00FFFFFF,&H00FF0000,&H64000000,-1,0,0,0,100,100,0,0,1,4,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,540)}{\\kf150}Hello {\\kf150}world
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            in_ass = tmp_p / "in.ass"
            in_ass.write_text(ass_src, encoding="utf-8")

            doc = AssDoc.load(str(in_ass))
            st = doc.styles[0]
            st.fields["ChromaOutlineWipe"] = "True"
            style_set_color(st, "ChromaOutlineWipeColor", (0, 255, 0, 0))  # Green wipe outline
            st.fields["Shadow"] = "6"
            st.fields["Chroma3D"] = "True"
            st.fields["ChromaSteps"] = "4"

            out_ass = tmp_p / "out.ass"
            doc.save_as(str(out_ass), bg_color_hex="#000000")

            out_png = tmp_p / "frame.png"
            cmd = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-filter_complex",
                f"color=color=000000:d=4:r=10:s=1920x1080[s0];[s0]ass={out_ass.name}[s1]",
                "-map",
                "[s1]",
                "-ss",
                "1.5",
                "-frames:v",
                "1",
                "-y",
                str(out_png),
            ]
            res = subprocess.run(cmd, cwd=str(tmp_p), capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)

            img = QImage(str(out_png))
            self.assertFalse(img.isNull())

            green_left = 0
            blue_left = 0
            blue_right = 0
            green_right = 0
            for y in range(440, 640, 2):
                for x in range(600, 930, 2):
                    c = img.pixelColor(x, y)
                    if c.green() > 180 and c.red() < 60 and c.blue() < 60:
                        green_left += 1
                    elif c.blue() > 180 and c.red() < 60 and c.green() < 60:
                        blue_left += 1
                for x in range(1050, 1320, 2):
                    c = img.pixelColor(x, y)
                    if c.blue() > 180 and c.red() < 60 and c.green() < 60:
                        blue_right += 1
                    elif c.green() > 180 and c.red() < 60 and c.blue() < 60:
                        green_right += 1

            self.assertGreater(green_left, 20)
            self.assertEqual(blue_left, 0)
            self.assertGreater(blue_right, 20)
            self.assertEqual(green_right, 0)

    def test_chromapicker_palette_row_border_buffer(self):
        picker = ChromaPickerWindow()
        try:
            picker.show()
            for hex_color in ["#000000", "#9C806C", "#947761"]:
                picker.add_color_to_list(QColor(hex_color))
            QApplication.processEvents()

            self.assertFalse(picker.color_list.horizontalScrollBar().isVisible())
            row = picker.color_list.itemWidget(picker.color_list.item(0))
            bg_btn = [b for b in row.findChildren(QPushButton) if b.text() == "BG"][0]
            viewport_w = picker.color_list.viewport().width()
            swatch_left = row.swatch.geometry().left()
            bg_right_edge = bg_btn.geometry().right() + 1
            right_gap = viewport_w - bg_right_edge

            self.assertEqual(swatch_left, 6)
            self.assertEqual(right_gap, 6)
            self.assertLessEqual(bg_right_edge, viewport_w - 6)

            for i in range(17):
                picker.add_color_to_list(QColor(i * 10, i * 10, i * 10))
            QApplication.processEvents()

            self.assertTrue(picker.color_list.verticalScrollBar().isVisible())
            self.assertFalse(picker.color_list.horizontalScrollBar().isVisible())
            row = picker.color_list.itemWidget(picker.color_list.item(0))
            bg_btn = [b for b in row.findChildren(QPushButton) if b.text() == "BG"][0]
            viewport_w = picker.color_list.viewport().width()
            swatch_left = row.swatch.geometry().left()
            bg_right_edge = bg_btn.geometry().right() + 1
            right_gap = viewport_w - bg_right_edge

            self.assertEqual(swatch_left, 6)
            self.assertEqual(right_gap, 6)
            self.assertLessEqual(bg_right_edge, viewport_w - 6)
        finally:
            picker.close()


if __name__ == "__main__":
    unittest.main()


