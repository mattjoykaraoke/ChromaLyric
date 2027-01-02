import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


_KARAOKE_TAG_RE = re.compile(r"\\(kt|kf|ko|K|k)(-?\d+)")
_STRIP_KARAOKE_TAG_RE = re.compile(r"\\(?:kt|kf|ko|K|k)-?\d+")
_AN_TAG_RE = re.compile(r"\\an([1-9])(?![0-9])")
_POS_TAG_RE = re.compile(r"\\pos\(\s*([-+]?\d+(?:\.\d+)?)\s*,\s*([-+]?\d+(?:\.\d+)?)\s*\)")
_BLOCK_OR_TEXT_RE = re.compile(r"\{([^}]*)\}|([^{]+)")

_FONT_HEIGHT_RATIO_CACHE: Dict[Tuple[str, bool, bool], float] = {}


@dataclass(frozen=True)
class KaraokeSegment:
    start_cs: int
    end_cs: int
    progressive: bool
    char_end_idx: int


def parse_karaoke_text(
    text: str,
) -> Tuple[str, List[KaraokeSegment], Optional[int], Optional[Tuple[float, float]], bool]:
    """
    Parse ASS dialogue text into `(plain_text, segments, align_override, pos_override, has_line_break)`.
    """
    an_match = _AN_TAG_RE.search(text)
    align_override = int(an_match.group(1)) if an_match else None

    pos_match = _POS_TAG_RE.search(text)
    pos_override: Optional[Tuple[float, float]] = (
        (float(pos_match.group(1)), float(pos_match.group(2))) if pos_match else None
    )

    cur_cs = 0
    pending_k: Optional[Tuple[str, int]] = None
    plain_parts: List[str] = []
    plain_len = 0
    segments: List[KaraokeSegment] = []
    has_line_break = False

    for match in _BLOCK_OR_TEXT_RE.finditer(text):
        tag_body, run_text = match.groups()
        if tag_body is not None:
            for km in _KARAOKE_TAG_RE.finditer(tag_body):
                kind = km.group(1)
                val = int(km.group(2))
                if kind == "kt":
                    if pending_k is not None:
                        cur_cs += pending_k[1]
                        pending_k = None
                    cur_cs = max(0, val)
                else:
                    if pending_k is not None:
                        cur_cs += pending_k[1]
                    pending_k = (kind, max(0, val))
        elif run_text is not None:
            if "\\N" in run_text or "\\n" in run_text:
                has_line_break = True
            disp = run_text.replace("\\h", " ").replace("\u200b", "")
            plain_parts.append(disp)
            plain_len += len(disp)
            if pending_k is not None:
                kind, dur_cs = pending_k
                pending_k = None
                start_cs = cur_cs
                end_cs = cur_cs + dur_cs
                cur_cs = end_cs
                if disp:
                    segments.append(
                        KaraokeSegment(
                            start_cs=start_cs,
                            end_cs=end_cs,
                            progressive=(kind in ("kf", "K")),
                            char_end_idx=plain_len,
                        )
                    )

    return "".join(plain_parts), segments, align_override, pos_override, has_line_break


def strip_karaoke_tags(text: str) -> str:
    """Remove all ASS karaoke tags (`\\k`, `\\kf`, `\\K`, `\\ko`, `\\kt`) and empty `{}` blocks."""

    def _clean_block(m: re.Match) -> str:
        inner = _STRIP_KARAOKE_TAG_RE.sub("", m.group(1))
        return f"{{{inner}}}" if inner else ""

    return re.sub(r"\{([^}]*)\}", _clean_block, text)


def strip_baked_outline_wipe_prefix(text: str) -> Tuple[str, bool, bool]:
    """
    Strip a leading ChromaLyric outline-wipe override block (`\\iclip`, `\\1c`, `\\1a`,
    `\\xshad0`, `\\yshad0`) from `text`.
    Returns `(cleaned_text, had_outline_wipe_iclip, had_zero_shad)`.
    """
    had_iclip = False
    had_zero_shad = False
    m = re.match(r"^\{([^}]*)\}(.*)$", text, re.DOTALL)
    if not m:
        return text, False, False

    inner, rest = m.group(1), m.group(2)
    if "\\iclip(" not in inner:
        return text, False, False

    had_iclip = True
    if ("\\xshad0" in inner or "\\xshad0.00" in inner) and ("\\yshad0" in inner or "\\yshad0.00" in inner):
        had_zero_shad = True

    cleaned_inner = inner
    cleaned_inner = re.sub(r"\\xshad0(?:\.00)?", "", cleaned_inner)
    cleaned_inner = re.sub(r"\\yshad0(?:\.00)?", "", cleaned_inner)
    cleaned_inner = re.sub(r"\\fsp-?[0-9.]+", "", cleaned_inner)
    cleaned_inner = re.sub(r"\\1c&H[0-9A-Fa-f]+&?", "", cleaned_inner)
    cleaned_inner = re.sub(r"\\1a&H[0-9A-Fa-f]+&?", "", cleaned_inner)
    cleaned_inner = re.sub(r"\\t\([^)]*\\iclip\([^)]*\)\)", "", cleaned_inner)
    cleaned_inner = re.sub(r"\\iclip\([^)]*\)", "", cleaned_inner)

    if cleaned_inner:
        return f"{{{cleaned_inner}}}{rest}", had_iclip, had_zero_shad
    return rest, had_iclip, had_zero_shad


def _measure_font_advances(
    fontname: str,
    fontsize: float,
    bold: bool,
    italic: bool,
    scale_x: float,
    spacing: float,
    plain_text: str,
    char_end_indices: List[int],
) -> Tuple[float, List[float]]:
    sx_factor = max(0.01, float(scale_x) / 100.0)
    sp = float(spacing)

    use_qt = False
    try:
        from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication

        use_qt = QGuiApplication.instance() is not None
    except Exception:
        use_qt = False

    if use_qt:
        from PySide6.QtGui import QFont, QFontMetricsF

        fname = fontname or "Arial"
        cache_key = (fname, bool(bold), bool(italic))
        ratio = _FONT_HEIGHT_RATIO_CACHE.get(cache_key)
        if ratio is None:
            ref = QFont(fname)
            ref.setPixelSize(100)
            ref.setBold(bool(bold))
            ref.setItalic(bool(italic))
            h = QFontMetricsF(ref).height()
            ratio = max(0.8, min(2.0, h / 100.0 if h > 0 else 1.117))
            _FONT_HEIGHT_RATIO_CACHE[cache_key] = ratio

        em_px = max(1.0, float(fontsize) / ratio)
        f = QFont(fname)
        f.setPixelSize(max(10, int(round(em_px * 10.0))))
        f.setBold(bool(bold))
        f.setItalic(bool(italic))
        fm = QFontMetricsF(f)

        def _adv(s: str) -> float:
            if not s:
                return 0.0
            return max(0.0, (fm.horizontalAdvance(s) / 10.0 + sp * len(s)) * sx_factor)

        total_w = _adv(plain_text)
        end_rels = [_adv(plain_text[:idx]) for idx in char_end_indices]
        return total_w, end_rels

    em_px = max(1.0, float(fontsize) / 1.117)

    def _est_adv(s: str) -> float:
        w = 0.0
        for ch in s:
            if ch == " ":
                w += em_px * 0.28
            elif ch in "ilIjtf!.,;:|'":
                w += em_px * 0.30
            elif ch in "mwMW@#":
                w += em_px * 0.80
            else:
                w += em_px * 0.55
            w += sp
        return max(0.0, w * sx_factor)

    total_w = _est_adv(plain_text)
    end_rels = [_est_adv(plain_text[:idx]) for idx in char_end_indices]
    return total_w, end_rels


def _compute_x_start(
    alignment: int,
    pos_override: Optional[Tuple[float, float]],
    total_w: float,
    play_res_x: float,
    eff_margin_l: float,
    eff_margin_r: float,
) -> float:
    if pos_override is not None:
        px = pos_override[0]
        if alignment in (1, 4, 7):
            return px
        if alignment in (3, 6, 9):
            return px - total_w
        return px - total_w * 0.5

    if alignment in (1, 4, 7):
        return eff_margin_l
    if alignment in (3, 6, 9):
        return play_res_x - eff_margin_r - total_w
    return eff_margin_l + (play_res_x - eff_margin_l - eff_margin_r - total_w) * 0.5


def build_clip_tag_sequence(
    *,
    cmd: str,
    x_start: float,
    outline_w: float,
    play_res_x: float,
    play_res_y: float,
    segments: List[KaraokeSegment],
    seg_x_ends_rel: List[float],
) -> str:
    W = max(1, int(round(play_res_x)))
    H = max(1, int(round(play_res_y)))
    x_left = max(0, min(W, int(math.floor(x_start - outline_w - 2.0))))
    first_t0 = max(0, int(round(segments[0].start_cs * 10)))

    parts: List[str] = []
    if first_t0 > 0:
        parts.append(f"\\{cmd}(0,0,0,{H})")
        t_prev = max(0, first_t0 - 1)
        parts.append(f"\\t({t_prev},{first_t0},\\{cmd}(0,0,{x_left},{H}))")
    else:
        parts.append(f"\\{cmd}(0,0,{x_left},{H})")

    last_idx = len(segments) - 1
    for idx, (seg, x_end_rel) in enumerate(zip(segments, seg_x_ends_rel)):
        pad = (outline_w + 2.0) if idx == last_idx else 0.0
        x_int = max(0, min(W, int(round(x_start + x_end_rel + pad))))
        t0 = max(0, int(round(seg.start_cs * 10)))
        t1 = max(t0, int(round(seg.end_cs * 10)))
        if seg.progressive and t1 > t0:
            parts.append(f"\\t({t0},{t1},\\{cmd}(0,0,{x_int},{H}))")
        else:
            t_prev = max(0, t0 - 1)
            parts.append(f"\\t({t_prev},{t0},\\{cmd}(0,0,{x_int},{H}))")

    last_end_ms = max(0, int(round(segments[-1].end_cs * 10)))
    parts.append(f"\\t({last_end_ms},{last_end_ms + 1},\\{cmd}(0,0,{W},{H}))")
    return "".join(parts)


def format_fill_override(sec_rgba: Tuple[int, int, int, int]) -> str:
    r, g, b, a = (max(0, min(255, int(c))) for c in sec_rgba)
    tag = f"\\1c&H{b:02X}{g:02X}{r:02X}&"
    if a != 0:
        tag += f"\\1a&H{a:02X}&"
    return tag


def format_outline_override(wo_rgba: Tuple[int, int, int, int]) -> str:
    r, g, b, a = (max(0, min(255, int(c))) for c in wo_rgba)
    tag = f"\\3c&H{b:02X}{g:02X}{r:02X}&"
    if a != 0:
        tag += f"\\3a&H{a:02X}&"
    return tag


def compute_dialogue_clip_tags(
    text: str,
    *,
    fontname: str,
    fontsize: float,
    bold: bool,
    italic: bool,
    scale_x: float,
    spacing: float,
    outline_w: float,
    style_alignment: int,
    style_margin_l: float,
    style_margin_r: float,
    event_margin_l: float,
    event_margin_r: float,
    play_res_x: float,
    play_res_y: float,
) -> Optional[Tuple[str, str]]:
    """
    Compute `(iclip_tags, clip_tags)` for `text`, or `None` if `outline_w <= 0`,
    hard line breaks are present, or there are no karaoke segments.
    """
    if outline_w <= 0.0:
        return None
    plain_text, segments, align_override, pos_override, has_line_break = parse_karaoke_text(text)
    if has_line_break or not segments:
        return None

    alignment = align_override if align_override is not None else int(style_alignment or 2)
    total_w, seg_x_ends_rel = _measure_font_advances(
        fontname=fontname,
        fontsize=float(fontsize or 48),
        bold=bool(bold),
        italic=bool(italic),
        scale_x=float(scale_x or 100),
        spacing=float(spacing or 0),
        plain_text=plain_text,
        char_end_indices=[seg.char_end_idx for seg in segments],
    )

    eff_ml = event_margin_l if event_margin_l > 0 else style_margin_l
    eff_mr = event_margin_r if event_margin_r > 0 else style_margin_r

    x_start = _compute_x_start(
        alignment=alignment,
        pos_override=pos_override,
        total_w=total_w,
        play_res_x=float(play_res_x or 1920),
        eff_margin_l=eff_ml,
        eff_margin_r=eff_mr,
    )

    iclip_tags = build_clip_tag_sequence(
        cmd="iclip",
        x_start=x_start,
        outline_w=outline_w,
        play_res_x=float(play_res_x or 1920),
        play_res_y=float(play_res_y or 1080),
        segments=segments,
        seg_x_ends_rel=seg_x_ends_rel,
    )
    clip_tags = build_clip_tag_sequence(
        cmd="clip",
        x_start=x_start,
        outline_w=outline_w,
        play_res_x=float(play_res_x or 1920),
        play_res_y=float(play_res_y or 1080),
        segments=segments,
        seg_x_ends_rel=seg_x_ends_rel,
    )
    return iclip_tags, clip_tags
