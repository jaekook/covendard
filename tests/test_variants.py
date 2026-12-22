"""Tests for output variant definitions."""

from __future__ import annotations

from covendard.variants import get_source_variants, make_font_variant


def test_default_variants_cover_full_matrix() -> None:
    suffixes = [variant.output_suffix for variant in get_source_variants("caskaydiacove")]

    assert suffixes == [
        "ExtraLight",
        "ExtraLightItalic",
        "Light",
        "LightItalic",
        "Regular",
        "Italic",
        "SemiBold",
        "SemiBoldItalic",
        "Bold",
        "BoldItalic",
    ]


def test_regular_italic_variant_uses_special_source_filename() -> None:
    variant = make_font_variant("Regular", "italic")

    assert variant.output_suffix == "Italic"
    assert variant.subfamily_name == "Italic"
    assert variant.latin_filename == "CaskaydiaCoveNerdFontMono-Italic.ttf"
    assert variant.cjk_filename == "Pretendard-Regular.ttf"
    assert variant.css_weight == 400
    assert variant.is_italic is True
