"""Tests for font metadata updates."""

from __future__ import annotations

from fontTools.ttLib import TTFont, newTable

from covendard.metadata import (
    enforce_monospace_flags,
    update_font_names,
    update_style_metadata,
)


class DummyPanose:
    """Minimal Panose object for fixed-pitch flag tests."""

    bProportion = 0


def make_name_font() -> TTFont:
    """Create a minimal font with name and head tables."""
    font = TTFont()
    name = newTable("name")
    name.names = []
    font["name"] = name
    head = newTable("head")
    head.fontRevision = 1.0
    font["head"] = head
    return font


def make_style_font() -> TTFont:
    """Create a minimal font with head and OS/2 tables."""
    font = TTFont()
    head = newTable("head")
    head.macStyle = 0
    font["head"] = head
    os2 = newTable("OS/2")
    os2.fsSelection = 1 << 6
    os2.usWeightClass = 400
    font["OS/2"] = os2
    return font


def test_update_font_names_sets_required_records() -> None:
    font = make_name_font()
    update_font_names(font, "Covendard", "Regular")

    name_table = font["name"]
    assert name_table.getName(1, 3, 1, 0x409).toUnicode() == "Covendard"
    assert name_table.getName(2, 3, 1, 0x409).toUnicode() == "Regular"
    assert name_table.getName(4, 3, 1, 0x409).toUnicode() == "Covendard Regular"
    assert name_table.getName(6, 3, 1, 0x409).toUnicode() == "Covendard-Regular"
    assert name_table.getName(16, 3, 1, 0x409).toUnicode() == "Covendard"
    assert name_table.getName(17, 3, 1, 0x409).toUnicode() == "Regular"


def test_update_font_names_supports_italic_postscript_names() -> None:
    font = make_name_font()
    update_font_names(font, "Covendard", "Bold Italic")

    name_table = font["name"]
    assert name_table.getName(2, 3, 1, 0x409).toUnicode() == "Bold Italic"
    assert name_table.getName(4, 3, 1, 0x409).toUnicode() == "Covendard Bold Italic"
    assert name_table.getName(6, 3, 1, 0x409).toUnicode() == "Covendard-BoldItalic"
    assert name_table.getName(17, 3, 1, 0x409).toUnicode() == "Bold Italic"


def test_update_style_metadata_sets_italic_and_bold_bits() -> None:
    font = make_style_font()
    update_style_metadata(font, is_italic=True, css_weight=700)

    assert font["head"].macStyle & (1 << 0)
    assert font["head"].macStyle & (1 << 1)
    assert font["OS/2"].fsSelection & (1 << 0)
    assert font["OS/2"].fsSelection & (1 << 5)
    assert not font["OS/2"].fsSelection & (1 << 6)
    assert font["OS/2"].usWeightClass == 700


def test_update_style_metadata_sets_regular_upright_bits() -> None:
    font = make_style_font()
    update_style_metadata(font, is_italic=False, css_weight=400, is_regular=True)

    assert not font["head"].macStyle & (1 << 0)
    assert not font["head"].macStyle & (1 << 1)
    assert not font["OS/2"].fsSelection & (1 << 0)
    assert not font["OS/2"].fsSelection & (1 << 5)
    assert font["OS/2"].fsSelection & (1 << 6)
    assert font["OS/2"].usWeightClass == 400


def test_enforce_monospace_flags() -> None:
    font = TTFont()
    post = newTable("post")
    post.isFixedPitch = 0
    font["post"] = post
    os2 = newTable("OS/2")
    os2.panose = DummyPanose()
    font["OS/2"] = os2

    enforce_monospace_flags(font)

    assert font["post"].isFixedPitch == 1
    assert font["OS/2"].panose.bProportion == 9
