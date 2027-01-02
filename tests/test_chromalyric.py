import sys
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton

from core.ass_parser import AssDoc, AssStyle, style_get_color, style_get_float, style_get_int, style_set_color
from core.collision import check_timeline_safety, compute_safe_font_size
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

    def _load_ass_from_text(self, text: str) -> AssDoc:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "snap_test.ass"
            p.write_text(text, encoding="utf-8")
            return AssDoc.load(str(p))

    def test_snap_bidirectional_convergence_and_boundary_exactness(self):
        unpos_ass = """[Script Info]
Title: Unpos Snap
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,This is a sample line for snapping
"""
        pos_ass = """[Script Info]
Title: Pos Snap
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,540)}Positioned lyric line
"""
        for label, src in (("unpositioned", unpos_ass), ("positioned", pos_ass)):
            with self.subTest(label=label):
                doc = self._load_ass_from_text(src)
                st = doc.styles[0]
                up = compute_safe_font_size(doc, st, 1, "Arial", False, False, sync_sz=True)
                down = compute_safe_font_size(doc, st, 300, "Arial", False, False, sync_sz=True)
                self.assertGreater(up, 1)
                self.assertLess(up, 300)
                self.assertEqual(up, down)
                self.assertTrue(check_timeline_safety(doc, st, up, "Arial", False, False, sync_sz=True)[0])
                self.assertFalse(check_timeline_safety(doc, st, up + 1, "Arial", False, False, sync_sz=True)[0])

    def test_snap_positioned_crash_collision_limit(self):
        ass_src = """[Script Info]
Title: Pos Collision
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,12,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,480)}Top line
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,560)}Bottom line
"""
        doc = self._load_ass_from_text(ass_src)
        st = doc.styles[0]
        k = compute_safe_font_size(doc, st, 1, "Arial", False, False, sync_sz=True)
        self.assertGreater(k, 1)
        safe_ok, _ = check_timeline_safety(doc, st, k, "Arial", False, False, sync_sz=True)
        next_ok, next_msg = check_timeline_safety(doc, st, k + 1, "Arial", False, False, sync_sz=True)
        self.assertTrue(safe_ok)
        self.assertFalse(next_ok)
        self.assertEqual(next_msg, "Overlapping lyrics detected! (Crash collision)")

    def test_snap_cross_alignment_unpositioned_collision_limit(self):
        ass_src = """[Script Info]
Title: Cross Align Collision
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Bottom,Arial,12,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,2,20,20,20,1
Style: Top,Arial,12,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,8,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Bottom,,0,0,0,,Line 1\\NLine 2\\NLine 3
Dialogue: 0,0:00:01.00,0:00:04.00,Top,,0,0,0,,Top 1\\NTop 2\\NTop 3
"""
        doc = self._load_ass_from_text(ass_src)
        st = doc.styles[0]
        k = compute_safe_font_size(doc, st, 1, "Arial", False, False, sync_sz=True)
        self.assertGreater(k, 1)
        safe_ok, _ = check_timeline_safety(doc, st, k, "Arial", False, False, sync_sz=True)
        next_ok, next_msg = check_timeline_safety(doc, st, k + 1, "Arial", False, False, sync_sz=True)
        self.assertTrue(safe_ok)
        self.assertFalse(next_ok)
        self.assertEqual(next_msg, "Overlapping lyrics detected! (Crash collision)")

    def test_snap_single_style_grow_and_unused_style_guard(self):
        ass_src = """[Script Info]
Title: Single Style Snap
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Active,Arial,12,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1
Style: Fixed,Arial,80,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1
Style: Unused,Arial,36,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Active,,0,0,0,,{\\pos(960,440)}Moving line
Dialogue: 0,0:00:01.00,0:00:04.00,Fixed,,0,0,0,,{\\pos(960,560)}Anchor line
"""
        doc = self._load_ass_from_text(ass_src)
        active_st, fixed_st, unused_st = doc.styles

        k = compute_safe_font_size(doc, active_st, 1, "Arial", False, False, sync_sz=False)
        self.assertGreater(k, 1)
        self.assertEqual(style_get_int(fixed_st, "Fontsize"), 80)
        self.assertTrue(check_timeline_safety(doc, active_st, k, "Arial", False, False, sync_sz=False)[0])
        self.assertFalse(check_timeline_safety(doc, active_st, k + 1, "Arial", False, False, sync_sz=False)[0])

        # Unused style with sync_sz=False checks against song dialogues so oversizing is caught and snapped
        self.assertFalse(
            check_timeline_safety(doc, unused_st, 300, "Arial", False, False, sync_sz=False)[0]
        )
        u_down = compute_safe_font_size(doc, unused_st, 300, "Arial", False, False, sync_sz=False)
        u_up = compute_safe_font_size(doc, unused_st, 1, "Arial", False, False, sync_sz=False)
        self.assertEqual(u_down, u_up)
        self.assertGreater(u_up, 1)
        self.assertLess(u_up, 300)
        self.assertTrue(
            check_timeline_safety(doc, unused_st, u_up, "Arial", False, False, sync_sz=False)[0]
        )
        self.assertFalse(
            check_timeline_safety(doc, unused_st, u_up + 1, "Arial", False, False, sync_sz=False)[0]
        )

        # Oversizing an unrelated style (Fixed) must not falsely fail or crush Active when sync_sz=False
        isolated_ass = """[Script Info]
Title: Isolated Unsynced Style
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Active,Arial,40,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1
Style: Fixed,Arial,300,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Active,,0,0,0,,{\\pos(960,540)}Safe active line
Dialogue: 0,0:00:05.00,0:00:08.00,Fixed,,0,0,0,,{\\pos(960,540)}Huge separate line exceeding screen
"""
        iso_doc = self._load_ass_from_text(isolated_ass)
        iso_active = iso_doc.styles[0]
        self.assertTrue(
            check_timeline_safety(iso_doc, iso_active, 40, "Arial", False, False, sync_sz=False)[0]
        )
        iso_k = compute_safe_font_size(iso_doc, iso_active, 40, "Arial", False, False, sync_sz=False)
        self.assertGreater(iso_k, 40)

    def test_snap_max_size_cap_and_always_unsafe_fallback(self):
        tiny_ass = """[Script Info]
Title: Tiny Lyric
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,12,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,A
"""
        tiny_doc = self._load_ass_from_text(tiny_ass)
        self.assertEqual(
            compute_safe_font_size(tiny_doc, tiny_doc.styles[0], 1, "Arial", False, False, max_size=400),
            400,
        )

        always_unsafe_ass = """[Script Info]
Title: Always Unsafe
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,12,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,540)}First text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,540)}Second text
"""
        unsafe_doc = self._load_ass_from_text(always_unsafe_ass)
        self.assertEqual(
            compute_safe_font_size(unsafe_doc, unsafe_doc.styles[0], 48, "Arial", False, False, min_size=1),
            1,
        )

    def test_mainwindow_snap_to_safe_size_grows_and_respects_undo(self):
        win = MainWindow(app_version="v1.16.1", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")
            win.load_ass(str(p))

            win.font_size_spin.setValue(1)
            undo_before = len(win.project.undo_stack)

            win.snap_to_safe_size()
            snapped = win.font_size_spin.value()
            self.assertGreater(snapped, 1)
            self.assertEqual(len(win.project.undo_stack), undo_before + 1)
            self.assertEqual(win.font_size_spin.styleSheet(), "")

            # Second consecutive snap is a no-op and must not push an extra undo entry
            win.snap_to_safe_size()
            self.assertEqual(win.font_size_spin.value(), snapped)
            self.assertEqual(len(win.project.undo_stack), undo_before + 1)

            # Undo restores size 1
            self.assertTrue(win.project.undo())
            win._refresh_ui_after_state_change()
            self.assertEqual(win.font_size_spin.value(), 1)

    def test_mainwindow_unsynced_style_error_snap_and_resync(self):
        template_ass = """[Script Info]
Title: Template Styles
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Style01_Default,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,0,8,0,0,0,0
Style: Style02_Male,Arial,48,&H00DDDD00,&H00FFFFCC,&H00333300,&H64000000,-1,0,0,0,100,100,0,0,1,4,0,8,0,0,0,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Style01_Default,,0,0,0,,{\\pos(960,120)}This is a moderately long karaoke lyric line
Dialogue: 0,0:00:05.00,0:00:08.00,Style02_Male,,0,0,0,,{\\pos(960,120)}This is a moderately long male lyric line
"""
        win = MainWindow(app_version="v1.16.1", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "template.ass"
            p.write_text(template_ass, encoding="utf-8")
            win.load_ass(str(p))

            # Select Style02_Male, uncheck Sync All Styles, oversize to 250
            win.styles_list.setCurrentRow(1)
            win.sync_sizes_cb.setChecked(False)
            win.font_size_spin.setValue(250)
            self.assertIn("#8B0000", win.font_size_spin.styleSheet())

            # Snap fixes Style02_Male only and clears error
            win.snap_to_safe_size()
            safe_sz = win.font_size_spin.value()
            self.assertLess(safe_sz, 250)
            self.assertEqual(win.font_size_spin.styleSheet(), "")
            self.assertEqual(win.project.doc.styles[0].fields["Fontsize"], "48")

            # Oversize again while unchecked, then recheck Sync All Styles
            win.font_size_spin.setValue(250)
            self.assertIn("#8B0000", win.font_size_spin.styleSheet())
            win.sync_sizes_cb.setChecked(True)
            self.assertEqual(
                [s.fields["Fontsize"] for s in win.project.doc.styles],
                ["250", "250"],
            )
            self.assertIn("#8B0000", win.font_size_spin.styleSheet())

            # Snap now shrinks ALL styles to the stricter combined safe size and clears the error
            win.snap_to_safe_size()
            synced_safe_sz = win.font_size_spin.value()
            self.assertLessEqual(synced_safe_sz, safe_sz)
            self.assertLess(synced_safe_sz, 250)
            self.assertEqual(
                [s.fields["Fontsize"] for s in win.project.doc.styles],
                [str(synced_safe_sz), str(synced_safe_sz)],
            )
            self.assertEqual(win.font_size_spin.styleSheet(), "")

            # Uncheck, oversize Style01_Default, switch to safe Style02_Male, recheck -> error clears and sizes sync
            win.sync_sizes_cb.setChecked(False)
            win.styles_list.setCurrentRow(0)
            win.font_size_spin.setValue(250)
            self.assertIn("#8B0000", win.font_size_spin.styleSheet())
            win.styles_list.setCurrentRow(1)
            self.assertEqual(win.font_size_spin.value(), synced_safe_sz)
            self.assertEqual(win.font_size_spin.styleSheet(), "")
            win.sync_sizes_cb.setChecked(True)
            self.assertEqual(
                [s.fields["Fontsize"] for s in win.project.doc.styles],
                [str(synced_safe_sz), str(synced_safe_sz)],
            )
            self.assertEqual(win.font_size_spin.styleSheet(), "")

    def test_mainwindow_hides_unused_styles_and_preserves_on_save(self):
        mixed_ass = """[Script Info]
Title: Mixed Styles
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Style01_Default,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1
Style: Style02_Male,Arial,48,&H00DDDD00,&H00FFFFCC,&H00333300,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1
Style: Style03_Female,Arial,48,&H00FF33FF,&H00FFCCFF,&H00330033,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1
Style: Style04_Other,Arial,48,&H00881188,&H00004499,&H00777700,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Style02_Male,,0,0,0,,{\\k50}Hello male line
Dialogue: 0,0:00:04.00,0:00:05.00,Style03_Female,,0,0,0,,{\\k50}
Dialogue: 0,0:00:05.00,0:00:08.00,Style04_Other,,0,0,0,,{\\k50}Hello other line
"""
        no_dialogue_ass = """[Script Info]
Title: Template Only
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: StyleA,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1
Style: StyleB,Arial,48,&H00DDDD00,&H00FFFFCC,&H00333300,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        win = MainWindow(app_version="v1.16.1", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "mixed.ass"
            p.write_text(mixed_ass, encoding="utf-8")
            win.load_ass(str(p))

            visible_names = [
                win.styles_list.item(i).text() for i in range(win.styles_list.count())
            ]
            self.assertEqual(visible_names, ["Style02_Male", "Style04_Other"])
            self.assertEqual(len(win.project.doc.styles), 4)

            win.styles_list.setCurrentRow(0)
            self.assertIs(win.current_style(), win.project.doc.styles[1])
            win.styles_list.setCurrentRow(1)
            self.assertIs(win.current_style(), win.project.doc.styles[3])

            win.sync_sizes_cb.setChecked(False)
            win.font_size_spin.setValue(60)
            self.assertEqual(win.project.doc.styles[3].fields["Fontsize"], "60")
            self.assertEqual(win.project.doc.styles[1].fields["Fontsize"], "48")

            self.assertTrue(win.project.undo())
            win._refresh_ui_after_state_change()
            self.assertEqual(win.project.doc.styles[3].fields["Fontsize"], "48")
            self.assertEqual(win.font_size_spin.value(), 48)

            self.assertTrue(win.project.redo())
            win._refresh_ui_after_state_change()
            self.assertEqual(win.project.doc.styles[3].fields["Fontsize"], "60")
            self.assertEqual(win.font_size_spin.value(), 60)

            out_p = Path(tmp) / "mixed_saved.ass"
            win.project.save(str(out_p))
            reloaded = AssDoc.load(str(out_p))
            self.assertEqual(
                [s.name for s in reloaded.styles],
                ["Style01_Default", "Style02_Male", "Style03_Female", "Style04_Other"],
            )
            self.assertEqual(reloaded.styles[3].fields["Fontsize"], "60")

            # Fallback: a 0-dialogue template file still displays all styles
            empty_p = Path(tmp) / "empty.ass"
            empty_p.write_text(no_dialogue_ass, encoding="utf-8")
            win.load_ass(str(empty_p))
            empty_visible = [
                win.styles_list.item(i).text() for i in range(win.styles_list.count())
            ]
            self.assertEqual(empty_visible, ["StyleA", "StyleB"])

    def test_kerning_ui_toggle_reset_sync_and_undo(self):
        win = MainWindow(app_version="v1.16.1", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kern_ui.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")
            win.load_ass(str(p))

            # Hidden initially when Spacing == 0
            self.assertFalse(win.kerning_cb.isChecked())
            self.assertTrue(win.kerning_controls.isHidden())

            # Check Kerning -> shows controls without pushing spurious undo
            undo_len = len(win.project.undo_stack)
            win.kerning_cb.setChecked(True)
            self.assertFalse(win.kerning_controls.isHidden())
            self.assertEqual(len(win.project.undo_stack), undo_len)

            # Set kerning with Sync All Styles ON -> updates both styles
            win.kerning_spin.setValue(4.5)
            self.assertEqual(win.project.doc.styles[0].fields["Spacing"], "4.5")
            self.assertEqual(win.project.doc.styles[1].fields["Spacing"], "4.5")
            self.assertEqual(len(win.project.undo_stack), undo_len + 1)

            # Reset sets back to 0
            win.reset_kerning()
            self.assertEqual(win.kerning_spin.value(), 0.0)
            self.assertEqual(win.project.doc.styles[0].fields["Spacing"], "0")
            self.assertEqual(win.project.doc.styles[1].fields["Spacing"], "0")

            # Undo restores 4.5
            self.assertTrue(win.project.undo())
            win._refresh_ui_after_state_change()
            self.assertEqual(win.kerning_spin.value(), 4.5)
            self.assertTrue(win.kerning_cb.isChecked())

            # Uncheck Kerning -> hides controls & resets to 0
            win.kerning_cb.setChecked(False)
            self.assertTrue(win.kerning_controls.isHidden())
            self.assertEqual(win.project.doc.styles[0].fields["Spacing"], "0")
            self.assertEqual(win.project.doc.styles[1].fields["Spacing"], "0")

            # Unsync and change only style 0
            win.sync_kerning_cb.setChecked(False)
            win.kerning_cb.setChecked(True)
            win.kerning_spin.setValue(-2.5)
            self.assertEqual(win.project.doc.styles[0].fields["Spacing"], "-2.5")
            self.assertEqual(win.project.doc.styles[1].fields["Spacing"], "0")

            # Reloading a file with non-zero Spacing auto-checks Kerning and shows controls
            out_p = Path(tmp) / "kern_saved.ass"
            win.project.save(str(out_p))
            win.load_ass(str(out_p))
            self.assertTrue(win.kerning_cb.isChecked())
            self.assertFalse(win.kerning_controls.isHidden())
            self.assertAlmostEqual(win.kerning_spin.value(), -2.5)

    def test_kerning_ass_roundtrip_fsp_idempotence_and_stacking(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kern_rt.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")

            doc = AssDoc.load(str(p))
            lead = doc.styles[0]

            # Positive spacing roundtrip (no \fsp tag needed)
            lead.fields["Spacing"] = "6"
            out_pos = Path(tmp) / "pos.ass"
            doc.save_as(str(out_pos))
            pos_txt = out_pos.read_text(encoding="utf-8")
            self.assertNotIn(r"\fsp", pos_txt)
            self.assertNotIn('"spacing":', pos_txt)
            re_pos = AssDoc.load(str(out_pos))
            self.assertAlmostEqual(style_get_float(re_pos.styles[0], "Spacing"), 6.0)

            # Negative spacing with 3D shadow + Outline Wipe
            lead.fields["Spacing"] = "-4"
            lead.fields["Shadow"] = "4"
            lead.fields["Chroma3D"] = "True"
            lead.fields["ChromaSteps"] = "3"
            lead.fields["ChromaOutlineWipe"] = "True"
            style_set_color(lead, "ChromaOutlineWipeColor", (0, 255, 0, 0))
            out_neg1 = Path(tmp) / "neg1.ass"
            out_neg2 = Path(tmp) / "neg2.ass"
            doc.save_as(str(out_neg1))
            doc.save_as(str(out_neg2))
            neg_txt1 = out_neg1.read_text(encoding="utf-8")
            neg_txt2 = out_neg2.read_text(encoding="utf-8")
            self.assertEqual(neg_txt1, neg_txt2)
            self.assertIn(r"\fsp-4", neg_txt1)
            self.assertIn('"spacing":-4', neg_txt1)
            # No duplicate \fsp tags inside a single Dialogue line
            for ln in neg_txt1.splitlines():
                if ln.startswith("Dialogue:") and ",Lead," in ln:
                    self.assertEqual(ln.count(r"\fsp-4"), 1, f"Duplicate \\fsp in: {ln}")

            # Reload and re-save -> identical, then reset to 0 removes \fsp
            re_neg = AssDoc.load(str(out_neg1))
            self.assertAlmostEqual(style_get_float(re_neg.styles[0], "Spacing"), -4.0)
            self.assertEqual(len(re_neg.all_dialogues), 2)
            out_neg3 = Path(tmp) / "neg3.ass"
            re_neg.save_as(str(out_neg3))
            self.assertEqual(out_neg3.read_text(encoding="utf-8"), neg_txt1)

            # Also test decimal negative spacing with no shadow / no wipe
            re_neg.styles[0].fields["Shadow"] = "0"
            re_neg.styles[0].fields["Chroma3D"] = "False"
            re_neg.styles[0].fields["ChromaOutlineWipe"] = "False"
            re_neg.styles[0].fields["Spacing"] = "-1.5"
            out_dec = Path(tmp) / "dec.ass"
            re_neg.save_as(str(out_dec))
            dec_txt = out_dec.read_text(encoding="utf-8")
            self.assertIn(r"\fsp-1.5", dec_txt)
            self.assertIn('"spacing":-1.5', dec_txt)

            # Reset to 0 -> strips all \fsp cleanly
            re_dec = AssDoc.load(str(out_dec))
            self.assertAlmostEqual(style_get_float(re_dec.styles[0], "Spacing"), -1.5)
            re_dec.styles[0].fields["Spacing"] = "0"
            out_zero = Path(tmp) / "zero.ass"
            re_dec.save_as(str(out_zero))
            zero_txt = out_zero.read_text(encoding="utf-8")
            self.assertNotIn(r"\fsp", zero_txt)
            self.assertNotIn('"spacing":', zero_txt)

    def test_ffmpeg_libass_renders_positive_and_negative_kerning(self):
        import shutil
        import subprocess

        ffmpeg = shutil.which("ffmpeg") or (
            r"C:\ffmpeg\bin\ffmpeg.exe" if Path(r"C:\ffmpeg\bin\ffmpeg.exe").is_file() else None
        )
        if not ffmpeg:
            self.skipTest("FFmpeg not installed")

        ass_src = """[Script Info]
Title: Kerning Pixel Test
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:02.00,Lead,,0,0,0,,{\\pos(960,540)}HELLO
"""
        widths = {}
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            src_p = tp / "src.ass"
            src_p.write_text(ass_src, encoding="utf-8")
            for sp in (-10.0, 0.0, 12.0):
                doc = AssDoc.load(str(src_p))
                doc.styles[0].fields["Spacing"] = f"{sp:g}"
                out_ass = tp / f"k_{sp:g}.ass"
                doc.save_as(str(out_ass))
                out_png = tp / f"k_{sp:g}.png"
                subprocess.run(
                    [
                        ffmpeg,
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-filter_complex",
                        f"color=color=000000:d=1:r=5:s=1920x1080[s0];[s0]ass={out_ass.name}[s1]",
                        "-map",
                        "[s1]",
                        "-frames:v",
                        "1",
                        "-y",
                        str(out_png),
                    ],
                    cwd=str(tp),
                    check=True,
                )
                img = QImage(str(out_png))
                min_x, max_x = 1920, 0
                for y in range(440, 640, 2):
                    for x in range(400, 1520):
                        if img.pixelColor(x, y).red() > 128:
                            min_x = min(min_x, x)
                            max_x = max(max_x, x)
                widths[sp] = max_x - min_x

        self.assertLess(widths[-10.0], widths[0.0])
        self.assertGreater(widths[12.0], widths[0.0])

    def test_kerning_collision_overlap_and_snap_integration(self):
        from core.collision import check_kerning_overlap, collect_document_typography_issues

        av_ass = """[Script Info]
Title: AV Pair
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lead,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Lead,,0,0,0,,{\\pos(960,540)}AVATAR Hello world
"""
        doc = self._load_ass_from_text(av_ass)
        st = doc.styles[0]

        # At 0 px spacing, "AV" diagonal pair must NOT false-positive
        ok0, _ = check_kerning_overlap(doc, st, 48, "Arial", False, False, spacing=0.0)
        self.assertTrue(ok0)
        self.assertEqual(collect_document_typography_issues(doc), [])

        # At -10 px spacing, letters overlap
        ok_tight, tight_msg = check_kerning_overlap(doc, st, 48, "Arial", False, False, spacing=-10.0)
        self.assertFalse(ok_tight)
        self.assertIn("overlap", tight_msg.lower())

        # Wide positive spacing causes border overflow and Snap to 100% shrinks size accordingly
        safe_no_kern = compute_safe_font_size(doc, st, 48, "Arial", False, False, spacing=0.0)
        safe_with_kern = compute_safe_font_size(doc, st, 48, "Arial", False, False, spacing=40.0)
        self.assertLess(safe_with_kern, safe_no_kern)

        # UI highlights spinboxes & warning label properly
        win = MainWindow(app_version="v1.16.1", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "av.ass"
            p.write_text(av_ass, encoding="utf-8")
            win.load_ass(str(p))

            # Wide positive kerning -> both size & kerning spinboxes red + warning label visible
            win.font_size_spin.setValue(90)
            win.kerning_cb.setChecked(True)
            win.kerning_spin.setValue(80.0)
            self.assertIn("#8B0000", win.font_size_spin.styleSheet())
            self.assertIn("#8B0000", win.kerning_spin.styleSheet())
            self.assertFalse(win.typography_warn_lbl.isHidden())

            # Tight negative kerning at small size -> kerning spinbox red, size spinbox clear
            win.font_size_spin.setValue(48)
            win.kerning_spin.setValue(-12.0)
            self.assertEqual(win.font_size_spin.styleSheet(), "")
            self.assertIn("#8B0000", win.kerning_spin.styleSheet())
            self.assertFalse(win.typography_warn_lbl.isHidden())

            # Reset -> both clear and warning label hidden
            win.reset_kerning()
            self.assertEqual(win.font_size_spin.styleSheet(), "")
            self.assertEqual(win.kerning_spin.styleSheet(), "")
            self.assertTrue(win.typography_warn_lbl.isHidden())

    def test_save_confirmation_dialog_on_typography_issues(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox

        win = MainWindow(app_version="v1.16.1", base_preview_scale=0.45, check_updates=False)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "save_warn.ass"
            p.write_text(SAMPLE_ASS, encoding="utf-8")
            out_p = Path(tmp) / "saved_out.ass"
            win.load_ass(str(p))

            # Safe file saves without warning dialog
            with patch.object(QMessageBox, "warning") as mock_warn, patch.object(QMessageBox, "information"):
                win._do_save(str(out_p))
                mock_warn.assert_not_called()
            self.assertTrue(out_p.is_file())
            out_p.unlink()

            # Oversized font triggers warning; clicking No aborts save & keeps project dirty
            win.font_size_spin.setValue(400)
            self.assertTrue(win.project.is_dirty())
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.No) as mock_warn, patch.object(QMessageBox, "information"):
                win._do_save(str(out_p))
                mock_warn.assert_called_once()
            self.assertFalse(out_p.exists())
            self.assertTrue(win.project.is_dirty())

            # Clicking Yes saves the file
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes) as mock_warn, patch.object(QMessageBox, "information"):
                win._do_save(str(out_p))
                mock_warn.assert_called_once()
            self.assertTrue(out_p.is_file())
            self.assertFalse(win.project.is_dirty())

            # Tight overlapping kerning also triggers warning dialog
            out_p.unlink()
            win.font_size_spin.setValue(48)
            win.kerning_cb.setChecked(True)
            win.kerning_spin.setValue(-12.0)
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.No) as mock_warn, patch.object(QMessageBox, "information"):
                win._do_save(str(out_p))
                mock_warn.assert_called_once()
                self.assertIn("overlap", mock_warn.call_args[0][2].lower())
            self.assertFalse(out_p.exists())


if __name__ == "__main__":
    unittest.main()


