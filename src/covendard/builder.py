"""Font merging and fitting logic for Covendard."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from covendard.hangul import (
    add_hangul_ccmp_features,
    collect_cjk_codepoints,
    source_glyph_for_codepoint,
)
from covendard.metadata import (
    enforce_monospace_flags,
    merge_os2_ranges,
    update_font_names,
    update_style_metadata,
)

logger = logging.getLogger(__name__)

Bounds = tuple[float, float, float, float]

DEFAULT_KOREAN_SCALE = 1.15
ASCII_WIDTH_SAMPLE = tuple(ord(char) for char in " A0Hinmw")


@dataclass(frozen=True)
class FittedGlyphTransform:
    """A safe transform for one copied Korean/CJK glyph."""

    scale: float
    shift_x: float
    left_side_bearing: int
    capped: bool
    transformed_bounds: Bounds | None
    scale_y: float


@dataclass(frozen=True)
class MergeStats:
    """Summary of a font merge."""

    copied_count: int
    capped_count: int
    latin_advance: int
    korean_advance: int
    requested_total_scale: float


def calculate_korean_target_width(latin_advance: int) -> int:
    """Calculate the exact two-cell Korean/CJK advance width."""
    if latin_advance <= 0:
        msg = f"Latin advance must be positive, got {latin_advance}"
        raise ValueError(msg)
    return latin_advance * 2


def derive_latin_advance(
    font: TTFont,
    sample_codepoints: tuple[int, ...] = ASCII_WIDTH_SAMPLE,
) -> int:
    """Derive the Latin monospace advance from representative ASCII glyphs."""
    cmap = font.getBestCmap()
    if not cmap:
        msg = "Base font has no usable cmap table"
        raise ValueError(msg)
    hmtx = font["hmtx"]

    widths: dict[str, int] = {}
    for codepoint in sample_codepoints:
        glyph_name = cmap.get(codepoint)
        if glyph_name is None or glyph_name not in hmtx.metrics:
            continue
        widths[chr(codepoint)] = hmtx.metrics[glyph_name][0]

    if not widths:
        msg = "Could not derive a Latin advance from the base font"
        raise ValueError(msg)

    unique_widths = set(widths.values())
    if len(unique_widths) != 1:
        details = ", ".join(f"{char}={width}" for char, width in sorted(widths.items()))
        msg = f"Base font is not monospaced across the ASCII sample: {details}"
        raise ValueError(msg)

    return unique_widths.pop()


def default_side_bearing_guard(latin_advance: int) -> int:
    """Return a modest guard that keeps fitted glyphs off cell edges."""
    return max(8, round(latin_advance * 0.02))


def get_vertical_safe_bounds(font: TTFont) -> tuple[int, int]:
    """Return conservative vertical bounds from the base font metrics."""
    hhea = cast("Any", font["hhea"])
    os2 = cast("Any", font["OS/2"])
    safe_ymax = min(int(hhea.ascent), int(os2.sTypoAscender))
    safe_ymin = max(int(hhea.descent), int(os2.sTypoDescender))
    if safe_ymin >= safe_ymax:
        safe_ymin = int(hhea.descent)
        safe_ymax = int(hhea.ascent)
    return safe_ymin, safe_ymax


def get_glyph_bounds(glyph_set: Any, glyph_name: str) -> Bounds | None:
    """Measure glyph bounds with fontTools pens."""
    bounds_pen = BoundsPen(glyph_set)
    glyph_set[glyph_name].draw(bounds_pen)
    return bounds_pen.bounds


def calculate_fitted_transform(
    bounds: Bounds | None,
    *,
    target_width: int,
    requested_scale: float,
    safe_ymin: int,
    safe_ymax: int,
    side_bearing_guard: int,
    vertical_guard: int = 0,
    requested_scale_y: float | None = None,
) -> FittedGlyphTransform:
    """Fit uniformly unless an independent vertical scale is supplied."""
    independent_axes = requested_scale_y is not None
    requested_y = requested_scale if requested_scale_y is None else requested_scale_y
    if any(not math.isfinite(value) or value <= 0 for value in (requested_scale, requested_y)):
        msg = f"Scales must be finite and positive, got {requested_scale}, {requested_y}"
        raise ValueError(msg)
    if bounds is None:
        return FittedGlyphTransform(
            scale=requested_scale,
            shift_x=0,
            left_side_bearing=0,
            capped=False,
            transformed_bounds=None,
            scale_y=requested_y,
        )

    xmin, ymin, xmax, ymax = bounds
    scale = requested_scale

    source_width = xmax - xmin
    horizontal_limit = target_width - (side_bearing_guard * 2)
    if source_width > 0 and horizontal_limit > 0:
        scale = min(scale, horizontal_limit / source_width)

    scale_y = requested_y
    if ymax > 0:
        scale_y = min(scale_y, (safe_ymax - vertical_guard) / ymax)
    if ymin < 0 and safe_ymin + vertical_guard < 0:
        scale_y = min(scale_y, (safe_ymin + vertical_guard) / ymin)

    if not independent_axes:
        scale = scale_y = min(scale, scale_y)

    if scale <= 0 or scale_y <= 0:
        msg = f"Could not fit glyph bounds {bounds} into target width {target_width}"
        raise ValueError(msg)

    scaled_xmin = xmin * scale
    scaled_xmax = xmax * scale
    current_center = (scaled_xmin + scaled_xmax) / 2
    shift_x = (target_width / 2) - current_center
    transformed_bounds = (
        scaled_xmin + shift_x,
        ymin * scale_y,
        scaled_xmax + shift_x,
        ymax * scale_y,
    )
    capped = scale < requested_scale - 0.000001 or scale_y < requested_y - 0.000001

    return FittedGlyphTransform(
        scale=scale,
        shift_x=shift_x,
        left_side_bearing=round(transformed_bounds[0]),
        capped=capped,
        transformed_bounds=transformed_bounds,
        scale_y=scale_y,
    )


def update_unicode_cmaps(font: TTFont, codepoint: int, glyph_name: str) -> None:
    """Add a cmap entry to Unicode subtables that can carry normal mappings."""
    for table in font["cmap"].tables:
        if table.format == 14 or not table.isUnicode():
            continue
        table.cmap[codepoint] = glyph_name


def sync_glyph_order(font: TTFont, glyf_table: Any, preferred_order: list[str]) -> None:
    """Synchronize TTFont and glyf glyph order with duplicate names removed."""
    seen: set[str] = set()
    normalized_order: list[str] = []
    for glyph_name in preferred_order:
        if glyph_name in seen or glyph_name not in glyf_table.glyphs:
            continue
        normalized_order.append(glyph_name)
        seen.add(glyph_name)

    for glyph_name in glyf_table.glyphs:
        if glyph_name in seen:
            continue
        normalized_order.append(glyph_name)
        seen.add(glyph_name)

    font.setGlyphOrder(normalized_order)
    glyf_table.glyphOrder = normalized_order


def draw_fitted_glyph(glyph_set: Any, glyph_name: str, fitted: FittedGlyphTransform) -> Any:
    """Decompose a source glyph and redraw it with its fitted transform."""
    decomposed_pen = DecomposingRecordingPen(glyph_set)
    glyph_set[glyph_name].draw(decomposed_pen)
    glyph_pen = TTGlyphPen(None)
    decomposed_pen.replay(
        TransformPen(glyph_pen, (fitted.scale, 0, 0, fitted.scale_y, fitted.shift_x, 0))
    )
    return glyph_pen.glyph()


def copy_cjk_glyphs(
    latin_font: TTFont,
    cjk_font: TTFont,
    *,
    korean_advance: int,
    side_bearing_guard: int,
    requested_scale: float,
    requested_scale_y: float | None,
) -> tuple[int, list[int]]:
    """Copy fitted CJK glyphs and return the copied count and capped codepoints."""
    cjk_cmap = cjk_font.getBestCmap()
    if not cjk_cmap:
        msg = "Pretendard font has no usable cmap table"
        raise ValueError(msg)

    safe_ymin, safe_ymax = get_vertical_safe_bounds(latin_font)
    cjk_glyph_set = cjk_font.getGlyphSet()
    glyf_table = latin_font["glyf"]
    hmtx_table = latin_font["hmtx"]
    glyph_order = latin_font.getGlyphOrder()
    glyph_order_set = set(glyph_order)

    copied_count = 0
    capped_codepoints: list[int] = []

    for codepoint in collect_cjk_codepoints(cjk_cmap):
        cjk_glyph_name = source_glyph_for_codepoint(codepoint, cjk_cmap)
        if cjk_glyph_name is None or cjk_glyph_name not in cjk_glyph_set:
            continue

        target_glyph_name = f"uni{codepoint:04X}"
        fitted = calculate_fitted_transform(
            get_glyph_bounds(cjk_glyph_set, cjk_glyph_name),
            target_width=korean_advance,
            requested_scale=requested_scale,
            requested_scale_y=requested_scale_y,
            safe_ymin=safe_ymin,
            safe_ymax=safe_ymax,
            side_bearing_guard=side_bearing_guard,
        )
        if fitted.capped:
            capped_codepoints.append(codepoint)

        glyf_table[target_glyph_name] = draw_fitted_glyph(cjk_glyph_set, cjk_glyph_name, fitted)
        hmtx_table.metrics[target_glyph_name] = (korean_advance, fitted.left_side_bearing)
        update_unicode_cmaps(latin_font, codepoint, target_glyph_name)

        if target_glyph_name not in glyph_order_set:
            glyph_order.append(target_glyph_name)
            glyph_order_set.add(target_glyph_name)
        copied_count += 1

    sync_glyph_order(latin_font, glyf_table, glyph_order)
    return copied_count, capped_codepoints


def merge_fonts(
    latin_path: str | Path,
    cjk_path: str | Path,
    output_path: str | Path,
    family_name: str,
    subfamily_name: str,
    korean_scale: float = DEFAULT_KOREAN_SCALE,
    *,
    korean_scale_x: float | None = None,
    korean_scale_y: float | None = None,
    is_italic: bool = False,
    css_weight: int | None = None,
) -> MergeStats:
    """Merge a Latin Nerd Font Mono with Pretendard CJK glyphs."""
    logger.info("Merging %s + %s -> %s", latin_path, cjk_path, output_path)
    output = Path(output_path)

    with TTFont(str(latin_path)) as latin_font, TTFont(str(cjk_path)) as cjk_font:
        latin_upm = cast("Any", latin_font["head"]).unitsPerEm
        cjk_upm = cast("Any", cjk_font["head"]).unitsPerEm
        upm_scale = latin_upm / cjk_upm
        independent_axes = korean_scale_x is not None or korean_scale_y is not None
        total_scale_x = upm_scale * (korean_scale if korean_scale_x is None else korean_scale_x)
        total_scale_y = upm_scale * (korean_scale if korean_scale_y is None else korean_scale_y)

        latin_advance = derive_latin_advance(latin_font)
        korean_advance = calculate_korean_target_width(latin_advance)
        side_guard = default_side_bearing_guard(latin_advance)

        logger.info(
            "Metrics: latin UPM=%d, cjk UPM=%d, latin advance=%d, korean advance=%d",
            latin_upm,
            cjk_upm,
            latin_advance,
            korean_advance,
        )
        logger.info(
            "Korean fitting: total_scale_x=%.6f, total_scale_y=%.6f, independent_axes=%s, "
            "side_guard=%d",
            total_scale_x,
            total_scale_y,
            independent_axes,
            side_guard,
        )

        copied_count, capped_codepoints = copy_cjk_glyphs(
            latin_font,
            cjk_font,
            korean_advance=korean_advance,
            side_bearing_guard=side_guard,
            requested_scale=total_scale_x,
            requested_scale_y=total_scale_y if independent_axes else None,
        )
        merge_os2_ranges(latin_font, cjk_font)
        enforce_monospace_flags(latin_font)
        add_hangul_ccmp_features(latin_font)
        update_style_metadata(
            latin_font,
            is_italic=is_italic,
            css_weight=css_weight,
            is_regular=subfamily_name == "Regular",
        )
        update_font_names(latin_font, family_name, subfamily_name)

        output.parent.mkdir(parents=True, exist_ok=True)
        latin_font.save(str(output))

    if capped_codepoints:
        preview = ", ".join(f"U+{code:04X}" for code in capped_codepoints[:12])
        if len(capped_codepoints) > 12:
            preview += ", ..."
        logger.info("Capped %d glyphs to avoid clipping: %s", len(capped_codepoints), preview)
    logger.info("Copied %d CJK glyphs into %s", copied_count, output)

    return MergeStats(
        copied_count=copied_count,
        capped_count=len(capped_codepoints),
        latin_advance=latin_advance,
        korean_advance=korean_advance,
        requested_total_scale=total_scale_x,
    )
