"""Latin sources, weights, and output variant definitions."""

from __future__ import annotations

from dataclasses import dataclass

WEIGHT_TO_CSS = {
    "Thin": 100,
    "ExtraLight": 200,
    "Light": 300,
    "Regular": 400,
    "Medium": 500,
    "SemiBold": 600,
    "Bold": 700,
    "ExtraBold": 800,
}
SUPPORTED_STYLES = ("normal", "italic")
DEFAULT_LATIN_FAMILY = "caskaydiacove"


@dataclass(frozen=True)
class LatinSource:
    """A supported Nerd Fonts source and its matching Pretendard weights."""

    prefix: str
    archive_name: str
    weights: tuple[str, ...]
    family_name: str


LATIN_SOURCES = {
    "jetbrainsmono": LatinSource(
        "JetBrainsMonoNerdFontMono", "JetBrainsMono", tuple(WEIGHT_TO_CSS), "Covendard JB"
    ),
    "caskaydiacove": LatinSource(
        "CaskaydiaCoveNerdFontMono",
        "CascadiaCode",
        ("ExtraLight", "Light", "Regular", "SemiBold", "Bold"),
        "Covendard",
    ),
}


@dataclass(frozen=True)
class FontVariant:
    """One buildable Covendard output variant."""

    weight_name: str
    css_weight: int
    style: str
    latin_filename: str
    cjk_filename: str
    output_suffix: str
    subfamily_name: str

    @property
    def is_italic(self) -> bool:
        """Return whether this variant uses italic Latin glyphs."""
        return self.style == "italic"


def make_font_variant(
    weight_name: str, style: str, *, latin_family: str = DEFAULT_LATIN_FAMILY
) -> FontVariant:
    """Create a build variant for a supported weight/style pair."""
    source = LATIN_SOURCES[latin_family]
    if weight_name not in source.weights:
        supported = ", ".join(source.weights)
        msg = f"Unsupported weight {weight_name!r}. Supported: {supported}"
        raise ValueError(msg)
    if style not in SUPPORTED_STYLES:
        supported = ", ".join(SUPPORTED_STYLES)
        msg = f"Unsupported style {style!r}. Supported: {supported}"
        raise ValueError(msg)

    if style == "normal":
        subfamily_name = weight_name
    elif weight_name == "Regular":
        subfamily_name = "Italic"
    else:
        subfamily_name = f"{weight_name} Italic"
    output_suffix = subfamily_name.replace(" ", "")

    return FontVariant(
        weight_name=weight_name,
        css_weight=WEIGHT_TO_CSS[weight_name],
        style=style,
        latin_filename=f"{source.prefix}-{output_suffix}.ttf",
        cjk_filename=f"Pretendard-{weight_name}.ttf",
        output_suffix=output_suffix,
        subfamily_name=subfamily_name,
    )


def get_source_variants(latin_family: str) -> list[FontVariant]:
    """Return variants with same-weight Pretendard sources for a Latin family."""
    return [
        make_font_variant(weight, style, latin_family=latin_family)
        for weight in LATIN_SOURCES[latin_family].weights
        for style in SUPPORTED_STYLES
    ]
