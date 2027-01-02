import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.colors import parse_ass_color, format_ass_color, strip_ass_tags
from core.outline_wipe import (
    compute_dialogue_clip_tags,
    format_fill_override,
    format_outline_override,
    strip_baked_outline_wipe_prefix,
    strip_karaoke_tags,
)

@dataclass
class AssStyle:
    name: str
    fields: Dict[str, str]

def style_get_int(style: AssStyle, key: str, default: int = 0) -> int:
    v = style.fields.get(key)
    if v is None or v == "":
        return default
    try:
        return int(round(float(v)))
    except ValueError:
        return default

def style_get_float(style: AssStyle, key: str, default: float = 0.0) -> float:
    v = style.fields.get(key)
    if v is None or v == "":
        return default
    try:
        return float(v)
    except ValueError:
        return default


def _format_ass_spacing(val: float) -> str:
    if abs(val) < 1e-6:
        return "0"
    return f"{val:g}"

def style_get_color(style: AssStyle, key: str) -> Optional[Tuple[int, int, int, int]]:
    v = style.fields.get(key)
    if not v:
        return None
    try:
        return parse_ass_color(v)
    except ValueError:
        return None

def style_set_color(style: AssStyle, key: str, rgba: Tuple[int, int, int, int]) -> None:
    if key not in style.fields and not key.startswith("Chroma"):
        # If the style doesn't have this field in its format, we just skip it
        # rather than crashing the UI.
        return
    r, g, b, a = rgba
    style.fields[key] = format_ass_color(r, g, b, a)

@dataclass
class AssDoc:
    lines: List[str]
    format_cols: List[str]
    styles: List[AssStyle]
    style_line_indices: List[int]
    all_dialogues: List[str]
    dialogues_by_style: Dict[str, List[str]]
    bg_color: Optional[str]
    parsed_dialogues: List[Dict]
    play_res_x: int = 1920
    play_res_y: int = 1080

    @staticmethod
    def load(path: str) -> "AssDoc":
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        raw_lines = text.splitlines()

        lines = []
        bg_color = None
        style_meta_json = None
        play_res_x = 1920
        play_res_y = 1080
        detected_3d_styles = set()
        detected_outline_wipe_styles = set()
        detected_outline_wipe_colors: Dict[str, str] = {}
        shadow_layers_by_event = {}

        for l in raw_lines:
            l_low = l.strip().lower()
            if l_low.startswith("playresx:"):
                try:
                    play_res_x = max(1, int(round(float(l.split(":", 1)[1].strip()))))
                except ValueError:
                    pass
            elif l_low.startswith("playresy:"):
                try:
                    play_res_y = max(1, int(round(float(l.split(":", 1)[1].strip()))))
                except ValueError:
                    pass

            if l.startswith("Dialogue:"):
                parts = l.split(":", 1)[1].split(",", 9)
                if len(parts) == 10:
                    layer, start, end, stylename, name, ml, mr, mv, effect, d_text = parts
                    stylename = stylename.strip()
                    effect_s = effect.strip()
                    if effect_s.startswith("ChromaShadow2D"):
                        continue
                    if effect_s.startswith("ChromaShadow"):
                        detected_3d_styles.add(stylename)
                        key = (start.strip(), end.strip(), stylename)
                        shadow_layers_by_event[key] = shadow_layers_by_event.get(key, 0) + 1
                        continue
                    if effect_s.startswith("ChromaOutlineWipe"):
                        detected_outline_wipe_styles.add(stylename)
                        if stylename not in detected_outline_wipe_colors:
                            c_m = re.search(r"\\3c(&H[0-9A-Fa-f]+&?)", d_text)
                            if c_m:
                                col_val = c_m.group(1).rstrip("&")
                                a_m = re.search(r"\\3a&H([0-9A-Fa-f]{2})&?", d_text)
                                hex_part = col_val[2:].upper()
                                if len(hex_part) == 6:
                                    aa = a_m.group(1).upper() if a_m else "00"
                                    col_val = f"&H{aa}{hex_part}"
                                elif len(hex_part) == 8 and a_m:
                                    col_val = f"&H{a_m.group(1).upper()}{hex_part[2:]}"
                                detected_outline_wipe_colors[stylename] = col_val
                        continue

                    clean_d_text, had_iclip, had_wipe_zero_shad = strip_baked_outline_wipe_prefix(d_text)
                    if had_iclip:
                        detected_outline_wipe_styles.add(stylename)

                    has_zero_shad = (
                        had_wipe_zero_shad
                        or (
                            ("\\xshad0" in clean_d_text or "\\xshad0.00" in clean_d_text)
                            and ("\\yshad0" in clean_d_text or "\\yshad0.00" in clean_d_text)
                        )
                    )
                    if has_zero_shad:
                        if not had_iclip:
                            detected_3d_styles.add(stylename)
                        clean_d_text = re.sub(
                            r"\{(?:\\fsp-?[0-9.]+)?\\xshad0(?:\.00)?\\yshad0(?:\.00)?(?:\\fsp-?[0-9.]+)?\}",
                            "",
                            clean_d_text,
                        )
                        try:
                            l_int = int(layer)
                            if l_int > 0:
                                layer = str(l_int - 1)
                        except ValueError:
                            pass

                    if clean_d_text != d_text or has_zero_shad:
                        prefix = l.split(":", 1)[0]
                        l = f"{prefix}:{layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{clean_d_text}"
            elif l.startswith("; kbputils_background_1.0 color:"):
                bg_color = l.split("color:", 1)[1].strip()
            elif l.startswith("; chromalyric_style_meta:"):
                style_meta_json = l.split(":", 1)[1].strip()
            lines.append(l)

        section_name = (
            "V4+ Styles"
            if any(l.strip() == "[V4+ Styles]" for l in lines)
            else "V4 Styles"
        )

        in_styles = False
        style_section_indices: List[int] = []
        for i, l in enumerate(lines):
            s = l.strip()
            if s.startswith("[") and s.endswith("]"):
                in_styles = s == f"[{section_name}]"
                continue
            if in_styles:
                style_section_indices.append(i)

        format_cols: List[str] = []
        for i in style_section_indices:
            if lines[i].strip().lower().startswith("format:"):
                fmt = lines[i].split(":", 1)[1]
                format_cols = [c.strip() for c in fmt.split(",") if c.strip()]
                break

        styles: List[AssStyle] = []
        style_line_indices: List[int] = []
        for i in style_section_indices:
            if not lines[i].strip().lower().startswith("style:"):
                continue
            payload = lines[i].split(":", 1)[1].lstrip()
            parts = [p.strip() for p in payload.split(",")]

            if len(parts) < len(format_cols):
                parts += [""] * (len(format_cols) - len(parts))
            elif len(parts) > len(format_cols):
                head = parts[: len(format_cols) - 1]
                tail = ",".join(parts[len(format_cols) - 1 :])
                parts = head + [tail]

            fields = dict(zip(format_cols, parts))
            name = fields.get("Name", f"Style@{i}")
            styles.append(AssStyle(name=name, fields=fields))
            style_line_indices.append(i)

        # Restore Chroma properties (Angle, 3D, Steps)
        meta_dict = {}
        if style_meta_json:
            try:
                meta_dict = json.loads(style_meta_json)
            except Exception:
                meta_dict = {}

        for st in styles:
            if st.name in meta_dict:
                sm = meta_dict[st.name]
                if "angle" in sm:
                    st.fields["ChromaAngle"] = str(sm["angle"])
                if "is_3d" in sm:
                    st.fields["Chroma3D"] = "True" if sm["is_3d"] else "False"
                if "steps" in sm:
                    st.fields["ChromaSteps"] = str(sm["steps"])
                if "outline_wipe" in sm:
                    st.fields["ChromaOutlineWipe"] = "True" if sm["outline_wipe"] else "False"
                if "outline_wipe_color" in sm:
                    st.fields["ChromaOutlineWipeColor"] = str(sm["outline_wipe_color"])
                if "spacing" in sm and abs(style_get_float(st, "Spacing", 0.0)) < 1e-6:
                    try:
                        st.fields["Spacing"] = _format_ass_spacing(float(sm["spacing"]))
                    except (TypeError, ValueError):
                        pass

            # Fallback for 3D & steps if not present in metadata
            if "Chroma3D" not in st.fields and st.name in detected_3d_styles:
                st.fields["Chroma3D"] = "True"
                counts = [c for (s, e, sname), c in shadow_layers_by_event.items() if sname == st.name]
                if counts:
                    st.fields["ChromaSteps"] = str(max(1, min(15, max(counts))))

            if "ChromaOutlineWipe" not in st.fields and st.name in detected_outline_wipe_styles:
                st.fields["ChromaOutlineWipe"] = "True"
            if "ChromaOutlineWipeColor" not in st.fields and st.name in detected_outline_wipe_colors:
                st.fields["ChromaOutlineWipeColor"] = detected_outline_wipe_colors[st.name]

            # Fallback for angle from dialogue tags if not present in metadata
            if "ChromaAngle" not in st.fields:
                for l in raw_lines:
                    if l.startswith("Dialogue:"):
                        d_parts = l.split(":", 1)[1].split(",", 9)
                        if len(d_parts) == 10 and d_parts[3].strip() == st.name:
                            d_txt = d_parts[9]
                            x_m = re.search(r"\\xshad(-?[\d.]+)", d_txt)
                            y_m = re.search(r"\\yshad(-?[\d.]+)", d_txt)
                            if x_m and y_m:
                                try:
                                    dx = float(x_m.group(1))
                                    dy = float(y_m.group(1))
                                    if abs(dx) > 0.001 or abs(dy) > 0.001:
                                        angle_rad = math.atan2(dy, dx)
                                        angle_deg = math.degrees(angle_rad) % 360
                                        for snap in [0, 45, 90, 135, 180, 225, 270, 315, 360]:
                                            if abs(angle_deg - snap) < 5 or abs(angle_deg - (snap - 360)) < 5:
                                                angle_deg = snap % 360
                                                break
                                        st.fields["ChromaAngle"] = str(int(round(angle_deg)))
                                        break
                                except ValueError:
                                    pass

        styles_with_baked_fsp = set()
        for st in styles:
            sm = meta_dict.get(st.name) if isinstance(meta_dict, dict) else None
            has_meta_sp = isinstance(sm, dict) and "spacing" in sm
            if style_get_float(st, "Spacing", 0.0) < -1e-6 or has_meta_sp:
                styles_with_baked_fsp.add(st.name)
                st.fields["ChromaManageFsp"] = "True"

        if styles_with_baked_fsp:
            for idx_ln, ln in enumerate(lines):
                if not ln.startswith("Dialogue:"):
                    continue
                d_parts = ln.split(":", 1)[1].split(",", 9)
                if len(d_parts) == 10 and d_parts[3].strip() in styles_with_baked_fsp:
                    d_txt = d_parts[9]
                    cleaned_txt = re.sub(r"\\fsp-?[0-9.]+", "", d_txt).replace("{}", "")
                    if cleaned_txt != d_txt:
                        prefix = ln.split(":", 1)[0]
                        d_parts[9] = cleaned_txt
                        lines[idx_ln] = f"{prefix}:" + ",".join(d_parts)

        all_dialogues, by_style, parsed_dialogues = AssDoc._extract_dialogues(lines)

        return AssDoc(
            lines=lines,
            format_cols=format_cols,
            styles=styles,
            style_line_indices=style_line_indices,
            all_dialogues=all_dialogues,
            dialogues_by_style=by_style,
            bg_color=bg_color,
            parsed_dialogues=parsed_dialogues,
            play_res_x=play_res_x,
            play_res_y=play_res_y,
        )

    @staticmethod
    def _extract_dialogues(
        lines: List[str],
    ) -> Tuple[List[str], Dict[str, List[str]], List[Dict]]:
        in_events = False
        event_format: Optional[List[str]] = None
        all_dialogues = []
        by_style = {}
        parsed_dialogues = []

        def parse_time(t_str: str) -> int:
            try:
                h, m, s = t_str.split(":")
                s, cs = s.split(".")
                return int(h) * 3600000 + int(m) * 60000 + int(s) * 1000 + int(cs) * 10
            except:
                return 0

        for l in lines:
            s = l.strip()
            if s.startswith("[") and s.endswith("]"):
                in_events = s == "[Events]"
                event_format = None
                continue
            if not in_events:
                continue

            if s.lower().startswith("format:"):
                fmt = s.split(":", 1)[1]
                event_format = [c.strip() for c in fmt.split(",") if c.strip()]
                continue

            if s.lower().startswith("dialogue:"):
                payload = s.split(":", 1)[1].lstrip()
                parts = [p.strip() for p in payload.split(",")]

                if event_format and len(parts) >= len(event_format):
                    if len(parts) > len(event_format):
                        head = parts[: len(event_format) - 1]
                        tail = ",".join(parts[len(event_format) - 1 :])
                        parts = head + [tail]

                    data = dict(zip(event_format, parts))
                    txt = data.get("Text") or data.get("text")
                    style = data.get("Style") or data.get("style", "")
                    start_t = data.get("Start", "0:00:00.00")
                    end_t = data.get("End", "0:00:00.00")

                    if txt:
                        pos_match = re.search(
                            r"\\pos\(([\d.-]+)\s*,\s*([\d.-]+)\)", txt
                        )
                        pos_data = (
                            (float(pos_match.group(1)), float(pos_match.group(2)))
                            if pos_match
                            else None
                        )

                        clean_txt = strip_ass_tags(txt)
                        all_dialogues.append(clean_txt)
                        if style:
                            if style not in by_style:
                                by_style[style] = []
                            by_style[style].append(clean_txt)

                        clean_lines = clean_txt.split("\n")
                        parsed_dialogues.append(
                            {
                                "start": parse_time(start_t),
                                "end": parse_time(end_t),
                                "style": style,
                                "lines": clean_lines,
                                "pos": pos_data,
                                "raw_text_clean": clean_txt,
                            }
                        )

        return all_dialogues, by_style, parsed_dialogues

    def save_as(self, out_path: str, bg_color_hex: Optional[str] = None) -> None:
        if len(self.style_line_indices) == len(self.styles):
            for idx, st in zip(self.style_line_indices, self.styles):
                clean_fields = {
                    k: v for k, v in st.fields.items() if not k.startswith("Chroma")
                }
                row = [clean_fields.get(col, "") for col in self.format_cols]
                self.lines[idx] = "Style: " + ",".join(row)
        elif self.style_line_indices:
            new_style_lines = []
            for st in self.styles:
                clean_fields = {
                    k: v for k, v in st.fields.items() if not k.startswith("Chroma")
                }
                row = [clean_fields.get(col, "") for col in self.format_cols]
                new_style_lines.append("Style: " + ",".join(row))
            start = self.style_line_indices[0]
            end = self.style_line_indices[-1]
            self.lines[start : end + 1] = new_style_lines
            self.style_line_indices = list(range(start, start + len(new_style_lines)))

        final_lines = []

        for line in self.lines:
            if line.startswith("; kbputils_background_1.0 color:") or line.startswith("; chromalyric_"):
                continue

            if line.startswith("Dialogue:"):
                prefix, payload = line.split(":", 1)
                parts = payload.split(",", 9)

                if len(parts) == 10:
                    layer, start, end, stylename, name, ml, mr, mv, effect, text = parts
                    stylename = stylename.strip()

                    target_style = next(
                        (s for s in self.styles if s.name == stylename), None
                    )

                    if target_style:
                        angle = float(target_style.fields.get("ChromaAngle", 45))
                        is_3d = target_style.fields.get("Chroma3D", "False") == "True"
                        steps = int(target_style.fields.get("ChromaSteps", 10))
                        shadow_dist = float(target_style.fields.get("Shadow", 0))
                        outline_wipe_on = target_style.fields.get("ChromaOutlineWipe", "False") == "True"
                        spacing = style_get_float(target_style, "Spacing", 0.0)
                        manage_fsp = spacing < -1e-6 or target_style.fields.get("ChromaManageFsp") == "True"
                        fsp_tag = f"\\fsp{_format_ass_spacing(spacing)}" if spacing < -1e-6 else ""

                        clean_text = re.sub(r"\\[xy]?shad[0-9.-]+", "", text)
                        if manage_fsp:
                            clean_text = re.sub(r"\\fsp-?[0-9.]+", "", clean_text)
                        clean_text = clean_text.replace("{}", "")

                        clips = None
                        if outline_wipe_on and not stylename.endswith("_fixed"):
                            try:
                                ev_ml = float(ml or 0)
                            except ValueError:
                                ev_ml = 0.0
                            try:
                                ev_mr = float(mr or 0)
                            except ValueError:
                                ev_mr = 0.0
                            clips = compute_dialogue_clip_tags(
                                clean_text,
                                fontname=target_style.fields.get("Fontname", "Arial"),
                                fontsize=style_get_float(target_style, "Fontsize", 48.0),
                                bold=style_get_int(target_style, "Bold", 0) != 0,
                                italic=style_get_int(target_style, "Italic", 0) != 0,
                                scale_x=style_get_float(target_style, "ScaleX", 100.0),
                                spacing=style_get_float(target_style, "Spacing", 0.0),
                                outline_w=style_get_float(target_style, "Outline", 0.0),
                                style_alignment=style_get_int(target_style, "Alignment", 2),
                                style_margin_l=style_get_float(target_style, "MarginL", 0.0),
                                style_margin_r=style_get_float(target_style, "MarginR", 0.0),
                                event_margin_l=ev_ml,
                                event_margin_r=ev_mr,
                                play_res_x=float(self.play_res_x or 1920),
                                play_res_y=float(self.play_res_y or 1080),
                            )

                        if shadow_dist > 0:
                            angle_rad = math.radians(angle)
                            base_layer = int(layer)

                            if clips is not None:
                                iclip_tags, clip_tags = clips
                                if is_3d:
                                    for i in range(steps, 0, -1):
                                        frac = i / steps
                                        dx = shadow_dist * frac * math.cos(angle_rad)
                                        dy = shadow_dist * frac * math.sin(angle_rad)
                                        override = f"{{{fsp_tag}\\xshad{dx:.2f}\\yshad{dy:.2f}}}"
                                        shadow_effect = (
                                            f"ChromaShadow;{effect}"
                                            if effect
                                            else "ChromaShadow"
                                        )
                                        layer_payload = f"{base_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{shadow_effect},{override}{clean_text}"
                                        final_lines.append(f"{prefix}:{layer_payload}")
                                else:
                                    dx = shadow_dist * math.cos(angle_rad)
                                    dy = shadow_dist * math.sin(angle_rad)
                                    override = f"{{{fsp_tag}\\xshad{dx:.2f}\\yshad{dy:.2f}}}"
                                    shadow_effect = (
                                        f"ChromaShadow2D;{effect}"
                                        if effect
                                        else "ChromaShadow2D"
                                    )
                                    layer_payload = f"{base_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{shadow_effect},{override}{clean_text}"
                                    final_lines.append(f"{prefix}:{layer_payload}")

                                sec_rgba = style_get_color(target_style, "SecondaryColour") or (255, 255, 255, 0)
                                wo_rgba = (
                                    style_get_color(target_style, "ChromaOutlineWipeColor")
                                    or style_get_color(target_style, "OutlineColour")
                                    or (0, 0, 0, 0)
                                )
                                base_fill_tag = format_fill_override(sec_rgba)
                                wipe_out_tag = format_outline_override(wo_rgba)
                                wipe_effect = f"ChromaOutlineWipe;{effect}" if effect else "ChromaOutlineWipe"

                                base_payload = f"{base_layer + 1},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{{\\xshad0\\yshad0{fsp_tag}{base_fill_tag}{iclip_tags}}}{clean_text}"
                                wipe_payload = f"{base_layer + 2},{start},{end},{stylename},{name},{ml},{mr},{mv},{wipe_effect},{{\\xshad0\\yshad0{fsp_tag}{wipe_out_tag}{clip_tags}}}{strip_karaoke_tags(clean_text)}"
                                final_lines.append(f"{prefix}:{base_payload}")
                                final_lines.append(f"{prefix}:{wipe_payload}")
                                continue

                            if is_3d:
                                for i in range(steps, 0, -1):
                                    frac = i / steps
                                    dx = shadow_dist * frac * math.cos(angle_rad)
                                    dy = shadow_dist * frac * math.sin(angle_rad)
                                    override = f"{{{fsp_tag}\\xshad{dx:.2f}\\yshad{dy:.2f}}}"
                                    shadow_effect = (
                                        f"ChromaShadow;{effect}"
                                        if effect
                                        else "ChromaShadow"
                                    )
                                    layer_payload = f"{base_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{shadow_effect},{override}{clean_text}"
                                    final_lines.append(f"{prefix}:{layer_payload}")

                                override = f"{{{fsp_tag}\\xshad0\\yshad0}}"
                                top_payload = f"{base_layer + 1},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{override}{clean_text}"
                                final_lines.append(f"{prefix}:{top_payload}")
                                continue
                            else:
                                dx = shadow_dist * math.cos(angle_rad)
                                dy = shadow_dist * math.sin(angle_rad)
                                override = f"{{{fsp_tag}\\xshad{dx:.2f}\\yshad{dy:.2f}}}"
                                single_payload = f"{base_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{override}{clean_text}"
                                final_lines.append(f"{prefix}:{single_payload}")
                                continue
                        else:
                            # If it was a 3D top layer (indicated by having xshad0/yshad0 and layer > 0), decrement layer back to original
                            new_layer = layer
                            if ("\\xshad0" in text or "\\xshad0.00" in text) and ("\\yshad0" in text or "\\yshad0.00" in text):
                                try:
                                    layer_int = int(layer)
                                    if layer_int > 0:
                                        new_layer = str(layer_int - 1)
                                except ValueError:
                                    pass

                            if clips is not None:
                                iclip_tags, clip_tags = clips
                                base_layer = int(new_layer)
                                sec_rgba = style_get_color(target_style, "SecondaryColour") or (255, 255, 255, 0)
                                wo_rgba = (
                                    style_get_color(target_style, "ChromaOutlineWipeColor")
                                    or style_get_color(target_style, "OutlineColour")
                                    or (0, 0, 0, 0)
                                )
                                base_fill_tag = format_fill_override(sec_rgba)
                                wipe_out_tag = format_outline_override(wo_rgba)
                                wipe_effect = f"ChromaOutlineWipe;{effect}" if effect else "ChromaOutlineWipe"

                                base_payload = f"{base_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{{{fsp_tag}{base_fill_tag}{iclip_tags}}}{clean_text}"
                                wipe_payload = f"{base_layer + 1},{start},{end},{stylename},{name},{ml},{mr},{mv},{wipe_effect},{{{fsp_tag}{wipe_out_tag}{clip_tags}}}{strip_karaoke_tags(clean_text)}"
                                final_lines.append(f"{prefix}:{base_payload}")
                                final_lines.append(f"{prefix}:{wipe_payload}")
                                continue

                            if fsp_tag:
                                fsp_payload = f"{new_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{{{fsp_tag}}}{clean_text}"
                                final_lines.append(f"{prefix}:{fsp_payload}")
                                continue

                            if clean_text != text or new_layer != layer:
                                clean_payload = f"{new_layer},{start},{end},{stylename},{name},{ml},{mr},{mv},{effect},{clean_text}"
                                final_lines.append(f"{prefix}:{clean_payload}")
                                continue

            final_lines.append(line)

        # Write ChromaLyric style metadata comment
        style_meta = {}
        for st in self.styles:
            meta = {}
            try:
                shadow_dist = float(st.fields.get("Shadow", 0) or 0)
            except ValueError:
                shadow_dist = 0

            if "ChromaAngle" in st.fields:
                try:
                    meta["angle"] = int(round(float(st.fields["ChromaAngle"])))
                except ValueError:
                    pass
            elif shadow_dist > 0:
                meta["angle"] = 45

            if "Chroma3D" in st.fields:
                meta["is_3d"] = st.fields["Chroma3D"] == "True"
            if "ChromaSteps" in st.fields:
                try:
                    meta["steps"] = int(round(float(st.fields["ChromaSteps"])))
                except ValueError:
                    pass
            if "ChromaOutlineWipe" in st.fields:
                meta["outline_wipe"] = st.fields["ChromaOutlineWipe"] == "True"
            if "ChromaOutlineWipeColor" in st.fields:
                meta["outline_wipe_color"] = st.fields["ChromaOutlineWipeColor"]
            st_spacing = style_get_float(st, "Spacing", 0.0)
            if st_spacing < -1e-6:
                meta["spacing"] = round(st_spacing, 4)
            if meta:
                style_meta[st.name] = meta

        if style_meta:
            final_lines.append(f"; chromalyric_style_meta: {json.dumps(style_meta, separators=(',', ':'))}")

        if bg_color_hex:
            final_lines.append(f"; kbputils_background_1.0 color: {bg_color_hex}")

        Path(out_path).write_text(
            "\n".join(final_lines) + "\n", encoding="utf-8", newline="\n"
        )
