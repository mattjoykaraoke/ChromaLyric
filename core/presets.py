import json
from typing import Any, Dict, List, Optional, Tuple
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor

from core.ass_parser import AssDoc, AssStyle, style_get_color, style_get_int, style_set_color


def format_bg_hex(c: QColor) -> str:
    """Format a QColor as #RRGGBB (when opaque) or #AARRGGBB (when transparent)."""
    if c.alpha() == 255:
        return c.name(QColor.NameFormat.HexRgb).upper()
    return c.name(QColor.NameFormat.HexArgb).upper()


def extract_style_preset_data(
    st: AssStyle,
    shadow_angle: int = 45,
    shadow_3d: bool = False,
    shadow_steps: int = 10,
) -> Dict[str, Any]:
    """Build a preset dictionary from an AssStyle and shadow settings."""
    data: Dict[str, Any] = {
        "primary": style_get_color(st, "PrimaryColour") or (255, 255, 255, 0),
        "secondary": style_get_color(st, "SecondaryColour") or (255, 255, 0, 0),
        "outline": style_get_color(st, "OutlineColour") or (0, 0, 0, 0),
        "shadow_color": style_get_color(st, "BackColour") or (0, 0, 0, 0),
        "outline_thick": style_get_int(st, "Outline", 0),
        "shadow_dist": style_get_int(st, "Shadow", 0),
        "shadow_angle": shadow_angle,
        "shadow_3d": shadow_3d,
        "shadow_steps": shadow_steps,
        "outline_wipe": st.fields.get("ChromaOutlineWipe", "False") == "True",
    }
    wo_col = style_get_color(st, "ChromaOutlineWipeColor")
    if wo_col is not None:
        data["outline_wipe_color"] = wo_col
    return data


def apply_preset_to_style(st: AssStyle, preset: Dict[str, Any]) -> None:
    """Apply a theme preset dictionary to an AssStyle."""
    style_set_color(st, "PrimaryColour", tuple(preset["primary"]))
    style_set_color(st, "SecondaryColour", tuple(preset["secondary"]))
    style_set_color(st, "OutlineColour", tuple(preset["outline"]))

    if "shadow_color" in preset:
        style_set_color(st, "BackColour", tuple(preset["shadow_color"]))
    if "outline_thick" in preset:
        st.fields["Outline"] = str(preset["outline_thick"])
    if "shadow_dist" in preset:
        st.fields["Shadow"] = str(preset["shadow_dist"])
    if "shadow_angle" in preset:
        st.fields["ChromaAngle"] = str(preset["shadow_angle"])
    if "shadow_3d" in preset:
        st.fields["Chroma3D"] = "True" if preset["shadow_3d"] else "False"
    if "shadow_steps" in preset:
        st.fields["ChromaSteps"] = str(preset["shadow_steps"])
    st.fields["ChromaOutlineWipe"] = "True" if preset.get("outline_wipe", False) else "False"
    if "outline_wipe_color" in preset and preset["outline_wipe_color"] is not None:
        style_set_color(st, "ChromaOutlineWipeColor", tuple(preset["outline_wipe_color"]))


def apply_extracted_colors_to_doc(
    doc: AssDoc, colors: List[Tuple[int, int, int]]
) -> None:
    """Apply up to 5 extracted RGB colors to all styles and the document background."""
    if not doc or not colors:
        return

    for st in doc.styles:
        style_set_color(st, "PrimaryColour", (*colors[0], 0))
        if len(colors) >= 2:
            style_set_color(st, "SecondaryColour", (*colors[1], 0))
        if len(colors) >= 3:
            style_set_color(st, "OutlineColour", (*colors[2], 0))
        if len(colors) >= 4:
            # Preserve existing shadow alpha if present, otherwise default to 0
            current_back = style_get_color(st, "BackColour")
            back_alpha = current_back[3] if current_back else 0
            style_set_color(st, "BackColour", (*colors[3], back_alpha))
        if len(colors) >= 6 and st.fields.get("ChromaOutlineWipe", "False") == "True":
            style_set_color(st, "ChromaOutlineWipeColor", (*colors[5], 0))

    if len(colors) >= 5:
        bg_col = QColor(colors[4][0], colors[4][1], colors[4][2])
        doc.bg_color = format_bg_hex(bg_col)


def load_presets_from_settings(
    settings: Optional[QSettings] = None,
) -> Tuple[List[Dict[str, Any]], bool]:
    """Load presets from QSettings. Returns (presets_list, is_corrupted)."""
    if settings is None:
        settings = QSettings("MattJoy", "ChromaLyric")
    saved_data = str(settings.value("theme_presets", "[]"))
    try:
        presets = json.loads(saved_data)
        if not isinstance(presets, list):
            return [], True
        return presets, False
    except json.JSONDecodeError:
        return [], True

