from typing import Tuple
from PySide6.QtGui import QFont, QFontMetrics
from core.ass_parser import AssDoc, AssStyle, style_get_int
from core.colors import strip_ass_tags


def check_timeline_safety(
    doc: AssDoc,
    current_st: AssStyle,
    size: int,
    fontname: str,
    bold: bool,
    italic: bool,
    sync_sz: bool = True,
    sync_tf: bool = False,
) -> Tuple[bool, str]:
    """Check if lyrics at the given font settings stay within 1080p bounds without overlapping."""
    if not doc or not current_st:
        return True, ""

    style_metrics = {}
    style_alignments = {}
    style_padding = {}
    style_scalex = {}
    style_scaley = {}
    style_sizes = {}

    for st in doc.styles:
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

        font = QFont(fname)
        font.setPixelSize(max(1, sz))
        font.setBold(is_b)
        font.setItalic(is_i)

        style_metrics[st.name] = QFontMetrics(font)
        style_alignments[st.name] = style_get_int(st, "Alignment", 2)
        style_padding[st.name] = style_get_int(st, "Outline", 0) + style_get_int(
            st, "Shadow", 0
        )
        style_scalex[st.name] = style_get_int(st, "ScaleX", 100) / 100.0
        style_scaley[st.name] = style_get_int(st, "ScaleY", 100) / 100.0
        style_sizes[st.name] = sz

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
                metrics = style_metrics.get(d["style"])
                if not metrics:
                    continue

                align = style_alignments.get(d["style"], 2)
                padding = style_padding.get(d["style"], 0)
                sx = style_scalex.get(d["style"], 1.0)
                sy = style_scaley.get(d["style"], 1.0)
                sz = style_sizes.get(d["style"], 48)

                h = sz * sy * len(d["lines"])

                w = 0
                for l in d["lines"]:
                    clean_l = strip_ass_tags(l)
                    if clean_l.strip():
                        w = max(w, metrics.horizontalAdvance(clean_l) * sx)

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

                    if L < 0 or R > 1920 or T < 0 or B > 1080:
                        return (
                            False,
                            "Lyric bleeds off screen edge! (Exceeds 1920x1080)",
                        )

                    rect_key = (d["raw_text_clean"], ax, ay)
                    rects.append((rect_key, L, T, R, B))
                else:
                    align_groups.setdefault(align, []).append(
                        (d["raw_text_clean"], w + padding * 2, h + padding * 2)
                    )

            unique_rects = []
            seen_keys = set()
            for r in rects:
                if r[0] not in seen_keys:
                    seen_keys.add(r[0])
                    unique_rects.append(r)

            for i in range(len(unique_rects)):
                for j in range(i + 1, len(unique_rects)):
                    _, L1, T1, R1, B1 = unique_rects[i]
                    _, L2, T2, R2, B2 = unique_rects[j]
                    if L1 < R2 - 1 and R1 > L2 + 1 and T1 < B2 - 1 and B1 > T2 + 1:
                        return (
                            False,
                            "Overlapping lyrics detected! (Crash collision)",
                        )

            for align, group in align_groups.items():
                unique_stacked = {}
                for txt, gw, gh in group:
                    if txt not in unique_stacked:
                        unique_stacked[txt] = (gw, gh)

                total_w, total_h = 0, 0
                for gw, gh in unique_stacked.values():
                    total_w = max(total_w, gw)
                    total_h += gh

                if total_w > 1920 or total_h > 1080:
                    return False, "Stacked lyrics exceed screen boundary!"

    return True, "Font Size (pt)"


def compute_safe_font_size(
    doc: AssDoc,
    current_st: AssStyle,
    start_size: int,
    fontname: str,
    bold: bool,
    italic: bool,
    sync_sz: bool = True,
    sync_tf: bool = False,
) -> int:
    """Decrement font size until check_timeline_safety passes."""
    size = start_size
    while size > 1:
        is_safe, _ = check_timeline_safety(
            doc, current_st, size, fontname, bold, italic, sync_sz=sync_sz, sync_tf=sync_tf
        )
        if is_safe:
            break
        size -= 1
    return size

