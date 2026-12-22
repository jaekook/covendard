"""Tests for CJK coverage and Hangul composition."""

from __future__ import annotations

from covendard.hangul import (
    build_hangul_ccmp_features,
    build_hangul_ccmp_mapping,
    collect_cjk_codepoints,
    is_cjk,
)


def test_is_cjk_supported_ranges() -> None:
    assert is_cjk(0xAC00) is True
    assert is_cjk(0xD7A3) is True
    assert is_cjk(0x1100) is True
    assert is_cjk(0x3131) is True
    assert is_cjk(0xA960) is True
    assert is_cjk(0xD7FF) is True
    assert is_cjk(0x4E00) is True
    assert is_cjk(0x3001) is True
    assert is_cjk(0xFF01) is True
    assert is_cjk(ord("A")) is False


def test_collect_cjk_codepoints_adds_required_jamo() -> None:
    codepoints = collect_cjk_codepoints({0xAC00: "uniAC00", ord("A"): "A"})
    assert 0xAC00 in codepoints
    assert 0x1100 in codepoints
    assert 0x1161 in codepoints
    assert 0x11A8 in codepoints
    assert ord("A") not in codepoints


def test_ccmp_mapping_covers_all_modern_syllables() -> None:
    mapping = build_hangul_ccmp_mapping()

    assert set(mapping.values()) == {f"uni{code:04X}" for code in range(0xAC00, 0xD7A4)}
    assert len(mapping) == 11_172
    assert mapping[("uni1112", "uni1161", "uni11AB")] == f"uni{ord('한'):04X}"
    assert mapping[("uni1100", "uni1161")] == f"uni{ord('가'):04X}"


def test_ccmp_features_list_longer_sequences_first() -> None:
    features = build_hangul_ccmp_features()

    with_final = features.index("sub uni1100 uni1161 uni11A8 by uniAC01;")
    assert with_final < features.index("sub uni1100 uni1161 by uniAC00;")
