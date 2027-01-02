from typing import List, Optional, Tuple
from PySide6.QtGui import QFont, QFontMetricsF, QPainterPath
from core.ass_parser import AssDoc, AssStyle, style_get_float, style_get_int
from core.colors import strip_ass_tags


def _make_metrics_font(
    fontname: str,
    size: int,
    bold: bool,
    italic: bool,
    spacing: float = 0.0,
) -> QFont:
    font = QFont(fontname)
    font.setPixelSize(max(1, size))
    font.setBold(bold)
    font.setItalic(italic)
    if abs(spacing) > 1e-6:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(spacing))
    return font


def check_timeline_safety(
    doc: AssDoc,
    current_st: AssStyle,
    size: int,
    fontname: str,
    bold: bool,
    italic: bool,
    sync_sz: bool = True,
    sync_tf: bool = False,
    spacing: Optional[float] = None,
    sync_sp: bool = False,
    check_all_styles: bool = False,
) -> Tuple[bool, str]:
    """Check if lyrics at the given font settings stay within script bounds without overlapping."""
    if not doc or not current_st:
        return True, ""
    if not doc.parsed_dialogues:
        return True, "Font Size (pt)"

    play_res_x = float(doc.play_res_x or 1920)
    play_res_y = float(doc.play_res_y or 1080)

    style_fonts = {}
    style_metrics = {}
    style_alignments = {}
    style_padding = {}
    style_scalex = {}
    style_scaley = {}
    style_sizes = {}
    style_spacings = {}

    for st in doc.styles:
        if check_all_styles:
            sz = style_get_int(st, "Fontsize", 48)
            fname = st.fields.get("Fontname", "Arial")
            is_b = style_get_int(st, "Bold", 0) != 0
            is_i = style_get_int(st, "Italic", 0) != 0
            sp = style_get_float(st, "Spacing", 0.0)
        else:
            sz = (
                size
                if (st.name == current_st.name or sync_sz)
                else style_get_int(st, "Fontsize", 48)
            )
            fname = (
                fontname
                if (st.name == current_st.name or sync_tf)
                else st.fields.get("Fontname", "Arial")
            )
            is_b = (
                bold
                if st.name == current_st.name
                else (style_get_int(st, "Bold", 0) != 0)
            )
            is_i = (
                italic
                if st.name == current_st.name
                else (style_get_int(st, "Italic", 0) != 0)
            )
            sp = (
                float(spacing)
                if (spacing is not None and (st.name == current_st.name or sync_sp))
                else style_get_float(st, "Spacing", 0.0)
            )

        font = _make_metrics_font(fname, sz, is_b, is_i, sp)

        style_fonts[st.name] = font
        style_metrics[st.name] = QFontMetricsF(font)
        style_alignments[st.name] = style_get_int(st, "Alignment", 2)
        style_padding[st.name] = style_get_int(st, "Outline", 0) + style_get_int(
            st, "Shadow", 0
        )
        style_scalex[st.name] = style_get_int(st, "ScaleX", 100) / 100.0
        style_scaley[st.name] = style_get_int(st, "ScaleY", 100) / 100.0
        style_sizes[st.name] = sz
        style_spacings[st.name] = sp

    current_sp = (
        float(spacing)
        if spacing is not None
        else style_get_float(current_st, "Spacing", 0.0)
    )
    current_font = _make_metrics_font(fontname, size, bold, italic, current_sp)
    current_metrics = QFontMetricsF(current_font)
    current_align = style_get_int(current_st, "Alignment", 2)
    current_padding = style_get_int(current_st, "Outline", 0) + style_get_int(
        current_st, "Shadow", 0
    )
    current_sx = style_get_int(current_st, "ScaleX", 100) / 100.0
    current_sy = style_get_int(current_st, "ScaleY", 100) / 100.0
    current_sz = size

    used_styles = {d["style"] for d in doc.parsed_dialogues}
    style_names = {st.name for st in doc.styles}
    sp_sync_active = (
        spacing is not None and sync_sp and abs(float(spacing)) > 1e-6
    )
    if check_all_styles:
        fallback_current_only = not (style_names & used_styles)
        affected_styles = style_names
    else:
        fallback_current_only = (
            not sync_sz and not sp_sync_active and current_st.name not in used_styles
        ) or ((sync_sz or sp_sync_active) and not (style_names & used_styles))
        affected_styles = (
            style_names if (sync_sz or sp_sync_active) else {current_st.name}
        )

    events = []
    for i, diag in enumerate(doc.parsed_dialogues):
        events.append((diag["start"], "start", i))
        events.append((diag["end"], "end", i))

    events.sort(key=lambda x: (x[0], x[1] == "start"))

    active_diags = set()

    for time, ev_type, idx in events:
        if ev_type == "start":
            active_diags.add(idx)
        else:
            active_diags.discard(idx)

        if ev_type == "start":
            rects = []
            align_groups = {}

            for active_idx in active_diags:
                d = doc.parsed_dialogues[active_idx]
                if fallback_current_only:
                    line_font = current_font
                    metrics = current_metrics
                    align = current_align
                    padding = current_padding
                    sx = current_sx
                    sy = current_sy
                    sz = current_sz
                    sp = current_sp
                    is_affected = True
                else:
                    metrics = style_metrics.get(d["style"])
                    if not metrics:
                        continue
                    line_font = style_fonts[d["style"]]
                    align = style_alignments.get(d["style"], 2)
                    padding = style_padding.get(d["style"], 0)
                    sx = style_scalex.get(d["style"], 1.0)
                    sy = style_scaley.get(d["style"], 1.0)
                    sz = style_sizes.get(d["style"], 48)
                    sp = style_spacings.get(d["style"], 0.0)
                    is_affected = d["style"] in affected_styles

                h = sz * sy * len(d["lines"])

                w = 0.0
                for l in d["lines"]:
                    clean_l = strip_ass_tags(l)
                    if clean_l.strip():
                        adv = metrics.horizontalAdvance(clean_l)
                        if sp < 0:
                            lp = QPainterPath()
                            lp.addText(0.0, 0.0, line_font, clean_l)
                            w = max(w, max(adv, lp.boundingRect().width()) * sx)
                        else:
                            w = max(w, adv * sx)

                if d["pos"]:
                    ax, ay = d["pos"]

                    if align in (1, 4, 7):
                        L, R = ax, ax + w
                    elif align in (3, 6, 9):
                        L, R = ax - w, ax
                    else:
                        L, R = ax - w / 2.0, ax + w / 2.0

                    if align in (7, 8, 9):
                        T, B = ay, ay + h
                    elif align in (4, 5, 6):
                        T, B = ay - h / 2.0, ay + h / 2.0
                    else:
                        T, B = ay - h, ay

                    L -= padding
                    R += padding
                    T -= padding
                    B += padding

                    if is_affected and (L < 0 or R > play_res_x or T < 0 or B > play_res_y):
                        return (
                            False,
                            f"Lyric bleeds off screen edge! (Exceeds {int(play_res_x)}x{int(play_res_y)})",
                        )

                    rect_key = (d["raw_text_clean"], ax, ay)
                    rects.append((rect_key, L, T, R, B, is_affected))
                else:
                    align_groups.setdefault(align, []).append(
                        (d["raw_text_clean"], w + padding * 2, h + padding * 2, is_affected)
                    )

            unique_rects = []
            rect_index_by_key = {}
            for r in rects:
                key, L, T, R, B, is_aff = r
                if key not in rect_index_by_key:
                    rect_index_by_key[key] = len(unique_rects)
                    unique_rects.append(r)
                elif is_aff:
                    existing_idx = rect_index_by_key[key]
                    ek, eL, eT, eR, eB, eAff = unique_rects[existing_idx]
                    if not eAff:
                        unique_rects[existing_idx] = (ek, eL, eT, eR, eB, True)

            for i in range(len(unique_rects)):
                for j in range(i + 1, len(unique_rects)):
                    _, L1, T1, R1, B1, aff1 = unique_rects[i]
                    _, L2, T2, R2, B2, aff2 = unique_rects[j]
                    if (
                        (aff1 or aff2)
                        and L1 < R2 - 1
                        and R1 > L2 + 1
                        and T1 < B2 - 1
                        and B1 > T2 + 1
                    ):
                        return (
                            False,
                            "Overlapping lyrics detected! (Crash collision)",
                        )

            all_boxes = list(unique_rects)

            for align, group in align_groups.items():
                unique_stacked = {}
                group_affected = False
                for txt, gw, gh, is_aff in group:
                    if is_aff:
                        group_affected = True
                    if txt not in unique_stacked:
                        unique_stacked[txt] = (gw, gh)

                total_w, total_h = 0.0, 0.0
                for gw, gh in unique_stacked.values():
                    total_w = max(total_w, gw)
                    total_h += gh

                if group_affected and (total_w > play_res_x or total_h > play_res_y):
                    return False, "Stacked lyrics exceed screen boundary!"

                if align in (1, 4, 7):
                    L, R = 0.0, float(total_w)
                elif align in (3, 6, 9):
                    L, R = play_res_x - total_w, play_res_x
                else:
                    L, R = play_res_x / 2.0 - total_w / 2.0, play_res_x / 2.0 + total_w / 2.0

                if align in (7, 8, 9):
                    T, B = 0.0, float(total_h)
                elif align in (4, 5, 6):
                    T, B = play_res_y / 2.0 - total_h / 2.0, play_res_y / 2.0 + total_h / 2.0
                else:
                    T, B = play_res_y - total_h, play_res_y

                all_boxes.append((("align_group", align), L, T, R, B, group_affected))

            for i in range(len(unique_rects), len(all_boxes)):
                _, L1, T1, R1, B1, aff1 = all_boxes[i]
                for j in range(i):
                    _, L2, T2, R2, B2, aff2 = all_boxes[j]
                    if (
                        (aff1 or aff2)
                        and L1 < R2 - 1
                        and R1 > L2 + 1
                        and T1 < B2 - 1
                        and B1 > T2 + 1
                    ):
                        return (
                            False,
                            "Overlapping lyrics detected! (Crash collision)",
                        )

    return True, "Font Size (pt)"


def check_kerning_overlap(
    doc: AssDoc,
    current_st: AssStyle,
    size: int,
    fontname: str,
    bold: bool,
    italic: bool,
    spacing: Optional[float] = None,
    sync_sz: bool = True,
    sync_tf: bool = False,
    sync_sp: bool = False,
    check_all_styles: bool = False,
) -> Tuple[bool, str]:
    """Check if negative kerning causes adjacent letters or words to physically overlap."""
    if not doc or not current_st:
        return True, "Kerning / Letter Spacing (px)"
    if not doc.parsed_dialogues:
        return True, "Kerning / Letter Spacing (px)"

    used_styles = {d["style"] for d in doc.parsed_dialogues}
    if check_all_styles:
        styles_to_check = (
            [st for st in doc.styles if st.name in used_styles]
            if (used_styles & {st.name for st in doc.styles})
            else list(doc.styles)
        )
    elif sync_sp:
        styles_to_check = (
            [st for st in doc.styles if st.name in used_styles]
            if (used_styles & {st.name for st in doc.styles})
            else list(doc.styles)
        )
    else:
        styles_to_check = [current_st]

    for st in styles_to_check:
        if check_all_styles:
            sz = style_get_int(st, "Fontsize", 48)
            fname = st.fields.get("Fontname", "Arial")
            is_b = style_get_int(st, "Bold", 0) != 0
            is_i = style_get_int(st, "Italic", 0) != 0
            sp = style_get_float(st, "Spacing", 0.0)
        else:
            sz = (
                size
                if (st.name == current_st.name or sync_sz)
                else style_get_int(st, "Fontsize", 48)
            )
            fname = (
                fontname
                if (st.name == current_st.name or sync_tf)
                else st.fields.get("Fontname", "Arial")
            )
            is_b = (
                bold
                if st.name == current_st.name
                else (style_get_int(st, "Bold", 0) != 0)
            )
            is_i = (
                italic
                if st.name == current_st.name
                else (style_get_int(st, "Italic", 0) != 0)
            )
            sp = (
                float(spacing)
                if (spacing is not None and (st.name == current_st.name or sync_sp))
                else style_get_float(st, "Spacing", 0.0)
            )

        if sp >= -1e-6:
            continue

        style_lines = doc.dialogues_by_style.get(st.name)
        if not style_lines:
            if check_all_styles:
                continue
            style_lines = doc.all_dialogues

        adj_pairs = set()
        space_pairs = set()
        unique_chars = set()
        for raw_line in style_lines:
            for sub in raw_line.splitlines():
                n = len(sub)
                for idx in range(n - 1):
                    c1, c2 = sub[idx], sub[idx + 1]
                    if not c1.isspace() and not c2.isspace():
                        adj_pairs.add((c1, c2))
                        unique_chars.add(c1)
                        unique_chars.add(c2)
                for idx in range(n - 2):
                    c1, mid, c2 = sub[idx], sub[idx + 1], sub[idx + 2]
                    if mid == " " and not c1.isspace() and not c2.isspace():
                        space_pairs.add((c1, c2))
                        unique_chars.add(c1)
                        unique_chars.add(c2)

        if not adj_pairs and not space_pairs:
            continue

        font = _make_metrics_font(fname, sz, is_b, is_i, 0.0)
        fm = QFontMetricsF(font)
        paths = {}
        for ch in unique_chars:
            p = QPainterPath()
            p.addText(0.0, 0.0, font, ch)
            paths[ch] = p

        for c1, c2 in adj_pairs:
            p1, p2 = paths[c1], paths[c2]
            if p1.isEmpty() or p2.isEmpty():
                continue
            base_x = fm.horizontalAdvance(c1 + c2) - fm.horizontalAdvance(c2)
            spaced_x = base_x + sp
            if spaced_x <= 0.0 or (
                p1.intersects(p2.translated(spaced_x, 0.0))
                and not p1.intersects(p2.translated(base_x, 0.0))
            ):
                return (
                    False,
                    f"Kerning too tight — letters overlap (e.g. '{c1}{c2}')!",
                )

        for c1, c2 in space_pairs:
            p1, p2 = paths[c1], paths[c2]
            if p1.isEmpty() or p2.isEmpty():
                continue
            base_x = fm.horizontalAdvance(c1 + " " + c2) - fm.horizontalAdvance(c2)
            spaced_x = base_x + 2.0 * sp
            if spaced_x <= 0.0 or (
                p1.intersects(p2.translated(spaced_x, 0.0))
                and not p1.intersects(p2.translated(base_x, 0.0))
            ):
                return (
                    False,
                    f"Kerning too tight — words overlap (e.g. '{c1} {c2}')!",
                )

    return True, "Kerning / Letter Spacing (px)"


def collect_document_typography_issues(doc: AssDoc) -> List[str]:
    """Return a list of human-readable typography/collision issues across the document."""
    if not doc or not doc.styles or not doc.parsed_dialogues:
        return []

    issues: List[str] = []
    first_st = doc.styles[0]
    bounds_ok, bounds_msg = check_timeline_safety(
        doc,
        first_st,
        style_get_int(first_st, "Fontsize", 48),
        first_st.fields.get("Fontname", "Arial"),
        style_get_int(first_st, "Bold", 0) != 0,
        style_get_int(first_st, "Italic", 0) != 0,
        check_all_styles=True,
    )
    if not bounds_ok:
        used_styles = {d["style"] for d in doc.parsed_dialogues}
        has_pos_spacing = any(
            st.name in used_styles and style_get_float(st, "Spacing", 0.0) > 1e-6
            for st in doc.styles
        )
        if has_pos_spacing:
            issues.append(
                f"Layout collision: {bounds_msg} (check Font Size / Kerning)"
            )
        else:
            issues.append(f"Layout collision: {bounds_msg}")

    used_styles = {d["style"] for d in doc.parsed_dialogues}
    styles_to_check = (
        [st for st in doc.styles if st.name in used_styles]
        if (used_styles & {st.name for st in doc.styles})
        else list(doc.styles)
    )
    for st in styles_to_check:
        sp = style_get_float(st, "Spacing", 0.0)
        if sp >= -1e-6:
            continue
        kern_ok, kern_msg = check_kerning_overlap(
            doc,
            st,
            style_get_int(st, "Fontsize", 48),
            st.fields.get("Fontname", "Arial"),
            style_get_int(st, "Bold", 0) != 0,
            style_get_int(st, "Italic", 0) != 0,
            spacing=sp,
            sync_sz=False,
            sync_tf=False,
            sync_sp=False,
            check_all_styles=False,
        )
        if not kern_ok:
            issues.append(f"Style '{st.name}' (Kerning {sp:g} px): {kern_msg}")

    return issues


def compute_safe_font_size(
    doc: AssDoc,
    current_st: AssStyle,
    start_size: int,
    fontname: str,
    bold: bool,
    italic: bool,
    sync_sz: bool = True,
    sync_tf: bool = False,
    min_size: int = 1,
    max_size: int = 400,
    allow_grow: bool = True,
    spacing: Optional[float] = None,
    sync_sp: bool = False,
) -> int:
    """Scale font size up or down to the largest size passing check_timeline_safety."""
    if not doc or not current_st or not doc.parsed_dialogues:
        return start_size

    min_size = max(1, int(min_size))
    max_size = max(min_size, int(max_size))

    def _is_safe(sz: int) -> bool:
        is_safe, _ = check_timeline_safety(
            doc,
            current_st,
            sz,
            fontname,
            bold,
            italic,
            sync_sz=sync_sz,
            sync_tf=sync_tf,
            spacing=spacing,
            sync_sp=sync_sp,
        )
        return is_safe

    if not _is_safe(start_size):
        if start_size > max_size and _is_safe(max_size):
            return max_size
        hi = min(start_size, max_size)
        if hi <= min_size or not _is_safe(min_size):
            return min_size
        lo = min_size
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if _is_safe(mid):
                lo = mid
            else:
                hi = mid
        return lo

    if not allow_grow or start_size >= max_size:
        return start_size
    if not _is_safe(start_size + 1):
        return start_size
    if _is_safe(max_size):
        return max_size

    lo = start_size + 1
    hi = max_size
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if _is_safe(mid):
            lo = mid
        else:
            hi = mid
    return lo

