#!/usr/bin/env python3.14
import sys
import argparse
import random
import subprocess
from pathlib import Path
from typing import Optional

try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QColor, QIcon, QPalette, QImage
    from PySide6.QtWidgets import QApplication
except ModuleNotFoundError:
    if not getattr(sys, "frozen", False) and sys.platform == "win32":
        for ver in ("-3.14", "-3.13"):
            try:
                res = subprocess.run(["py", ver, "-c", "import PySide6"], capture_output=True)
                if res.returncode == 0:
                    sys.exit(subprocess.call(["py", ver, *sys.argv]))
            except Exception:
                pass
    raise

from core.utils import attach_console_if_needed, get_windows_accent_color, resource_path
from core.project import KaraokeProject
from core.ass_parser import style_set_color, style_get_int
from core.colors import extract_palette_from_qimage, parse_ass_color
from core.collision import compute_safe_font_size
from core.presets import (
    apply_extracted_colors_to_doc,
    apply_preset_to_style,
    load_presets_from_settings,
)
from ui.main_window import MainWindow

APP_VERSION = "v1.17.0"
BASE_PREVIEW_SCALE = 0.45

def run_cli_mode(args) -> Optional[str]:
    print(f"ChromaLyric {APP_VERSION} CLI Mode")
    print(f"Loading {args.file}...")
    project = KaraokeProject()
    try:
        project.load(args.file)
    except Exception as e:
        print(f"Error loading ASS file: {e}")
        return None

    # Randomize
    if args.randomize:
        print("Applying random colors...")
        for st in project.doc.styles:
            style_set_color(st, "PrimaryColour", (random.randint(0,255), random.randint(0,255), random.randint(0,255), 0))
            style_set_color(st, "SecondaryColour", (random.randint(0,255), random.randint(0,255), random.randint(0,255), 0))
            style_set_color(st, "OutlineColour", (random.randint(0,255), random.randint(0,255), random.randint(0,255), 0))
            style_set_color(st, "BackColour", (random.randint(0,255), random.randint(0,255), random.randint(0,255), 100))
            if st.fields.get("ChromaOutlineWipe", "False") == "True":
                style_set_color(st, "ChromaOutlineWipeColor", (random.randint(0,255), random.randint(0,255), random.randint(0,255), 0))

    # Apply Preset
    if args.apply_preset:
        print(f"Applying preset: {args.apply_preset}")
        presets, is_corrupted = load_presets_from_settings()
        if is_corrupted:
            print("Error parsing presets: Theme Library data appears corrupted.")
        else:
            target = next((p for p in presets if p.get("name", "").lower() == args.apply_preset.lower()), None)
            if target:
                for st in project.doc.styles:
                    apply_preset_to_style(st, target)
            else:
                print(f"Preset '{args.apply_preset}' not found in library.")

    # Extract Theme
    if args.extract_theme:
        print(f"Extracting theme from {args.extract_theme}...")
        img = QImage(args.extract_theme)
        if not img.isNull():
            colors = extract_palette_from_qimage(img, max_colors=6)
            if colors:
                apply_extracted_colors_to_doc(project.doc, colors)
            else:
                print("No distinct colors found in image.")
        else:
            print("Failed to load image for extraction.")

    # Granular Shadows
    if args.shadow_layers is not None or args.pseudo_3d is not None:
        print("Applying granular shadow settings...")
        for st in project.doc.styles:
            if args.shadow_layers is not None:
                st.fields["ChromaSteps"] = str(max(1, min(15, args.shadow_layers)))
            if args.pseudo_3d is not None:
                st.fields["Chroma3D"] = "True" if args.pseudo_3d else "False"

    if args.bake_3d_shadows:
        print("Baking 3D shadows is implicitly enabled when saving ASS file.")

    # Outline Wipe
    if args.outline_wipe is not None or args.outline_wipe_color:
        parsed_wo_rgba = None
        if args.outline_wipe_color:
            raw_c = args.outline_wipe_color.strip()
            if raw_c.startswith("#"):
                qc = QColor(raw_c)
                if qc.isValid():
                    ass_a = 255 - qc.alpha()
                    parsed_wo_rgba = (qc.red(), qc.green(), qc.blue(), ass_a)
            else:
                try:
                    parsed_wo_rgba = parse_ass_color(raw_c)
                except ValueError:
                    print(f"Warning: Could not parse --outline-wipe-color {raw_c!r}")
        for st in project.doc.styles:
            if args.outline_wipe is not None:
                st.fields["ChromaOutlineWipe"] = "True" if args.outline_wipe else "False"
            if parsed_wo_rgba is not None:
                style_set_color(st, "ChromaOutlineWipeColor", parsed_wo_rgba)

    # Auto Safe Size
    if args.auto_safe_size:
        print("Running safe size optimization...")
        if project.doc.styles and project.doc.parsed_dialogues:
            first_st = project.doc.styles[0]
            start_sz = style_get_int(first_st, "Fontsize", 48)
            fname = first_st.fields.get("Fontname", "Arial")
            is_bold = style_get_int(first_st, "Bold", 0) != 0
            is_italic = style_get_int(first_st, "Italic", 0) != 0
            safe_sz = compute_safe_font_size(
                project.doc,
                first_st,
                start_sz,
                fname,
                is_bold,
                is_italic,
                sync_sz=True,
                sync_tf=False,
            )
            for st in project.doc.styles:
                st.fields["Fontsize"] = str(safe_sz)
        else:
            print("No styles or dialogues found; skipping safe size optimization.")

    out_path = args.out
    if not out_path:
        out_path = str(Path(args.file).with_suffix("")) + "_edited.ass"
    
    project.save(out_path)
    print(f"Saved successfully to: {out_path}")
    return out_path

def main():
    if any(arg in ("--cli", "-h", "--help") for arg in sys.argv[1:]):
        attach_console_if_needed()

    parser = argparse.ArgumentParser(description="ChromaLyric Application")
    parser.add_argument("file", nargs="?", help="Optional ASS file to open")
    parser.add_argument("--cli", action="store_true", help="Run completely headless in CLI mode")
    parser.add_argument("--apply-preset", type=str, help="Name of theme preset to apply")
    parser.add_argument("--auto-safe-size", action="store_true", help="Auto-fit text size (grow or shrink) to 1080p boundaries without collisions")
    parser.add_argument("--extract-theme", type=str, metavar="IMG_PATH", help="Apply colors from an image")
    parser.add_argument("--randomize", action="store_true", help="Randomize all style colors")
    parser.add_argument("--bake-3d-shadows", action="store_true", help="Enable shadow baking")
    parser.add_argument("--shadow-layers", type=int, help="Number of 3D shadow layers (1-15)")
    parser.add_argument("--pseudo-3d", type=lambda x: (str(x).lower() in ['true', '1', 'yes']), help="Enable Pseudo-3D effect (true/false)")
    parser.add_argument("--outline-wipe", type=lambda x: (str(x).lower() in ['true', '1', 'yes']), help="Enable Outline Wipe effect (true/false)")
    parser.add_argument("--outline-wipe-color", type=str, help="Outline Wipe color (#RRGGBB or &HAABBGGRR)")
    parser.add_argument("--out", type=str, help="Output file path")
    parser.add_argument("--gui", action="store_true", help="Open GUI after CLI operations")

    args, unknown = parser.parse_known_args()

    app = QApplication(sys.argv)
    
    cli_out_path = None
    if args.cli:
        if not args.file:
            print("ERROR: Must provide an ASS file in --cli mode.")
            sys.exit(1)
        cli_out_path = run_cli_mode(args)
        if not args.gui:
            return

    app.setStyle("Fusion")
    accent_color = get_windows_accent_color()

    dark_palette = QPalette()
    dark_palette.setColor(QPalette.ColorRole.Window, QColor(30, 30, 30))
    dark_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Base, QColor(18, 18, 18))
    dark_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(30, 30, 30))
    dark_palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Button, QColor(45, 45, 45))
    dark_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
    dark_palette.setColor(QPalette.ColorRole.Link, accent_color)
    dark_palette.setColor(QPalette.ColorRole.Highlight, accent_color)
    dark_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)

    app.setPalette(dark_palette)
    app.setApplicationName("ChromaLyric")
    app.setWindowIcon(QIcon(resource_path("assets/ChromaLyric.ico")))
    
    win = MainWindow(app_version=APP_VERSION, base_preview_scale=BASE_PREVIEW_SCALE)

    file_to_load = cli_out_path if (cli_out_path and Path(cli_out_path).exists()) else args.file
    if file_to_load and Path(file_to_load).exists() and file_to_load.lower().endswith(".ass"):
        win.load_ass(file_to_load)

    if args.extract_theme:
        # Use a singleShot timer to ensure the window is rendered before we open the picker
        # this helps with image scaling and layout.
        abs_theme_path = str(Path(args.extract_theme).absolute())
        apply_in_gui = not bool(args.cli and cli_out_path)
        QTimer.singleShot(
            100,
            lambda: win.extract_theme_from_path(abs_theme_path, apply_to_project=apply_in_gui),
        )

    win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
