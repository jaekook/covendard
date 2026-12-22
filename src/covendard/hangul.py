"""Korean/CJK codepoint coverage and Hangul Jamo composition."""

from __future__ import annotations

import logging
from typing import Any, cast

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.otlLib.builder import buildLigatureSubstSubtable, buildLookup
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables

logger = logging.getLogger(__name__)

CHOSEONG_MAP = {
    0x1100: 0x3131,
    0x1101: 0x3132,
    0x1102: 0x3134,
    0x1103: 0x3137,
    0x1104: 0x3138,
    0x1105: 0x3139,
    0x1106: 0x3141,
    0x1107: 0x3142,
    0x1108: 0x3143,
    0x1109: 0x3145,
    0x110A: 0x3146,
    0x110B: 0x3147,
    0x110C: 0x3148,
    0x110D: 0x3149,
    0x110E: 0x314A,
    0x110F: 0x314B,
    0x1110: 0x314C,
    0x1111: 0x314D,
    0x1112: 0x314E,
}
JUNGSEONG_MAP = {code: 0x314F + (code - 0x1161) for code in range(0x1161, 0x1175 + 1)}
JONGSEONG_MAP = {
    0x11A8: 0x3131,
    0x11A9: 0x3132,
    0x11AA: 0x3133,
    0x11AB: 0x3134,
    0x11AC: 0x3135,
    0x11AD: 0x3136,
    0x11AE: 0x3137,
    0x11AF: 0x3139,
    0x11B0: 0x313A,
    0x11B1: 0x313B,
    0x11B2: 0x313C,
    0x11B3: 0x313D,
    0x11B4: 0x313E,
    0x11B5: 0x313F,
    0x11B6: 0x3140,
    0x11B7: 0x3141,
    0x11B8: 0x3142,
    0x11B9: 0x3144,
    0x11BA: 0x3145,
    0x11BB: 0x3146,
    0x11BC: 0x3147,
    0x11BD: 0x3148,
    0x11BE: 0x314A,
    0x11BF: 0x314B,
    0x11C0: 0x314C,
    0x11C1: 0x314D,
    0x11C2: 0x314E,
}
JAMO_COMPATIBILITY_MAP = CHOSEONG_MAP | JUNGSEONG_MAP | JONGSEONG_MAP


def is_cjk(code: int) -> bool:
    """Return whether a Unicode codepoint belongs to supported Korean/CJK ranges."""
    return (
        0xAC00 <= code <= 0xD7A3
        or 0x1100 <= code <= 0x11FF
        or 0x3130 <= code <= 0x318F
        or 0xA960 <= code <= 0xA97F
        or 0xD7B0 <= code <= 0xD7FF
        or 0x4E00 <= code <= 0x9FFF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
    )


def collect_cjk_codepoints(cmap: dict[int, str]) -> list[int]:
    """Collect CJK codepoints and required Hangul Jamo codepoints."""
    codepoints = {code for code in cmap if is_cjk(code)}
    codepoints.update(JAMO_COMPATIBILITY_MAP)
    return sorted(codepoints)


def source_glyph_for_codepoint(
    codepoint: int,
    cjk_cmap: dict[int, str],
) -> str | None:
    """Find the Pretendard glyph name for a target CJK/Jamo codepoint."""
    source_codepoint = JAMO_COMPATIBILITY_MAP.get(codepoint, codepoint)
    return cjk_cmap.get(source_codepoint)


def build_hangul_ccmp_mapping() -> dict[tuple[str, ...], str]:
    """Map decomposed Jamo glyph names to syllables, longest sequences first."""
    with_final: dict[tuple[str, ...], str] = {}
    without_final: dict[tuple[str, ...], str] = {}

    for c_idx, c_code in enumerate(sorted(CHOSEONG_MAP)):
        for v_idx, v_code in enumerate(sorted(JUNGSEONG_MAP)):
            syllable_code = 0xAC00 + (c_idx * 21 * 28) + (v_idx * 28)
            leading = (f"uni{c_code:04X}", f"uni{v_code:04X}")
            without_final[leading] = f"uni{syllable_code:04X}"
            for t_idx, t_code in enumerate(sorted(JONGSEONG_MAP), start=1):
                with_final[(*leading, f"uni{t_code:04X}")] = f"uni{syllable_code + t_idx:04X}"

    return with_final | without_final


def build_hangul_ccmp_features() -> str:
    """Build GSUB ccmp feature text for decomposed Hangul Jamo composition."""
    return "\n".join(
        [
            "languagesystem DFLT dflt;",
            "languagesystem latn dflt;",
            "languagesystem hang dflt;",
            "",
            "feature ccmp {",
            *[
                f"    sub {' '.join(sequence)} by {syllable};"
                for sequence, syllable in build_hangul_ccmp_mapping().items()
            ],
            "} ccmp;",
        ]
    )


def new_ot_table(class_name: str) -> Any:
    """Create a fontTools OpenType table class generated at import time."""
    table_class = getattr(cast("Any", otTables), class_name)
    return table_class()


def add_hangul_ccmp_features(font: TTFont) -> None:
    """Compile Hangul ccmp substitutions into the merged font."""
    logger.info("Adding GSUB ccmp lookups for Hangul Jamo support")
    if "GSUB" not in font:
        addOpenTypeFeaturesFromString(font, build_hangul_ccmp_features(), tables=["GSUB"])
        return

    gsub = font["GSUB"].table
    if getattr(gsub, "LookupList", None) is None or getattr(gsub, "FeatureList", None) is None:
        addOpenTypeFeaturesFromString(font, build_hangul_ccmp_features(), tables=["GSUB"])
        return

    subtable = buildLigatureSubstSubtable(build_hangul_ccmp_mapping())
    lookup = buildLookup([subtable], table="GSUB")
    if lookup is None:
        return

    lookup_index = gsub.LookupList.LookupCount
    gsub.LookupList.Lookup.append(lookup)
    gsub.LookupList.LookupCount = len(gsub.LookupList.Lookup)

    ccmp_records = [
        record for record in gsub.FeatureList.FeatureRecord if record.FeatureTag == "ccmp"
    ]
    if not ccmp_records:
        feature = new_ot_table("Feature")
        feature.FeatureParams = None
        feature.LookupListIndex = []
        feature.LookupCount = 0

        record = new_ot_table("FeatureRecord")
        record.FeatureTag = "ccmp"
        record.Feature = feature
        gsub.FeatureList.FeatureRecord.append(record)
        gsub.FeatureList.FeatureRecord.sort(key=lambda item: item.FeatureTag)
        gsub.FeatureList.FeatureCount = len(gsub.FeatureList.FeatureRecord)
        ccmp_records = [record]

    for record in ccmp_records:
        record.Feature.LookupListIndex.append(lookup_index)
        record.Feature.LookupCount = len(record.Feature.LookupListIndex)

    logger.info("Appended Hangul ccmp lookup at GSUB lookup index %d", lookup_index)
