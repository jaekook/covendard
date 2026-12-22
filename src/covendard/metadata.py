"""Font name, style, and coverage metadata updates."""

from __future__ import annotations

import logging
from typing import Any, cast

from fontTools.ttLib import TTFont

logger = logging.getLogger(__name__)


def update_font_names(
    font: TTFont,
    family_name: str,
    subfamily_name: str,
) -> None:
    """Update family, subfamily, full, PostScript, and typographic names."""
    logger.info("Updating font names to %s %s", family_name, subfamily_name)
    name_table = font["name"]

    ps_family = "".join(family_name.split())
    ps_subfamily = "".join(subfamily_name.split())
    ps_name = f"{ps_family}-{ps_subfamily}"
    full_name = f"{family_name} {subfamily_name}"
    head_table = cast("Any", font["head"])
    unique_id = f"{ps_name};{head_table.fontRevision:.3f}"

    values = {
        1: family_name,
        2: subfamily_name,
        3: unique_id,
        4: full_name,
        6: ps_name,
        16: family_name,
        17: subfamily_name,
    }

    for name_id, value in values.items():
        name_table.setName(value, name_id, 3, 1, 0x409)
        name_table.setName(value, name_id, 1, 0, 0)

    for record in name_table.names:
        value = values.get(record.nameID)
        if value is None:
            continue
        try:
            record.string = value.encode(record.getEncoding())
        except Exception as exc:
            logger.warning("Failed to update name record %d: %s", record.nameID, exc)


def update_style_metadata(
    font: TTFont,
    *,
    is_italic: bool,
    css_weight: int | None = None,
    is_regular: bool = False,
) -> None:
    """Set style bits and weight metadata that identify upright and italic variants."""
    head_table = cast("Any", font["head"])
    os2_table = cast("Any", font["OS/2"])

    mac_bold = 1 << 0
    mac_italic = 1 << 1
    fs_italic = 1 << 0
    fs_bold = 1 << 5
    fs_regular = 1 << 6

    if is_italic:
        head_table.macStyle |= mac_italic
        os2_table.fsSelection |= fs_italic
    else:
        head_table.macStyle &= ~mac_italic
        os2_table.fsSelection &= ~fs_italic

    if css_weight is not None:
        os2_table.usWeightClass = css_weight
        if css_weight >= 700:
            head_table.macStyle |= mac_bold
            os2_table.fsSelection |= fs_bold
        else:
            head_table.macStyle &= ~mac_bold
            os2_table.fsSelection &= ~fs_bold

    if is_regular and not is_italic:
        os2_table.fsSelection |= fs_regular
    else:
        os2_table.fsSelection &= ~fs_regular


def enforce_monospace_flags(font: TTFont) -> None:
    """Set common fixed-pitch indicators."""
    post_table = cast("Any", font["post"])
    post_table.isFixedPitch = 1
    os2_table = cast("Any", font["OS/2"])
    os2_table.panose.bProportion = 9


def merge_os2_ranges(target_font: TTFont, source_font: TTFont) -> None:
    """OR CJK Unicode/codepage range bits into the base font."""
    target_os2 = target_font["OS/2"]
    source_os2 = source_font["OS/2"]
    for field in (
        "ulUnicodeRange1",
        "ulUnicodeRange2",
        "ulUnicodeRange3",
        "ulUnicodeRange4",
        "ulCodePageRange1",
        "ulCodePageRange2",
    ):
        target_value = int(getattr(target_os2, field, 0))
        source_value = int(getattr(source_os2, field, 0))
        setattr(target_os2, field, target_value | source_value)
