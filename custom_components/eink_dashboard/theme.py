# Copyright 2026 Andreas Schneider
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Display theme: a named preset of design tokens.

A theme restyles every widget on a display at once.  Its tokens are:

- ``card_style``: card frame for widgets without their own (``None``
  keeps each widget's setting).
- ``radius`` / ``border``: corner radius and stroke width of card
  frames in pixels (``None`` keeps the size derived from the row).
- ``title_style``: ``"plain"``, ``"underline"`` or ``"bar"``.
- ``contrast``: ``"standard"`` or ``"high"`` (all text and dividers
  black).

The ``classic`` preset sets nothing, so a display without theme
options renders exactly as before themes existed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypedDict

if TYPE_CHECKING:
    from collections.abc import Mapping


class Theme(TypedDict):
    """Resolved design tokens of a display theme."""

    card_style: str | None
    """Default card style, or ``None`` to keep each widget's own."""
    radius: int | None
    """Card corner radius in px, or ``None`` for the derived radius."""
    border: int | None
    """Card stroke width in px, or ``None`` for the derived width."""
    title_style: str
    """``"plain"``, ``"underline"`` or ``"bar"``."""
    contrast: str
    """``"standard"`` or ``"high"``."""


CARD_STYLES = ("none", "border", "left_bar", "filled", "shadow")
"""Card styles a theme or widget may select."""

FRAMED_CARD_STYLES = frozenset({"border", "filled", "shadow"})
"""Card styles that enclose the content and so inset it on both sides."""

SHADOW_OFFSET = 4
"""Offset of the ``"shadow"`` card style's block, in px; content is
inset by it on the right so it stays on the white card."""

TITLE_STYLES = ("plain", "underline", "bar")
"""Title decorations."""

CONTRASTS = ("standard", "high")
"""Contrast levels."""

RADIUS_OPTIONS = ("0", "4", "8", "14", "20", "28")
"""Corner radii offered in the options form, in px."""

BORDER_OPTIONS = ("0", "1", "2", "3", "4")
"""Border widths offered in the options form, in px."""

PRESET = "preset"
"""Override value meaning "use the preset's token"."""

THEME_PRESETS: dict[str, Theme] = {
    "classic": {
        "card_style": None,
        "radius": None,
        "border": None,
        "title_style": "plain",
        "contrast": "standard",
    },
    "minimal": {
        "card_style": None,
        "radius": 0,
        "border": None,
        "title_style": "underline",
        "contrast": "standard",
    },
    "cards": {
        "card_style": "border",
        "radius": 14,
        "border": 2,
        "title_style": "plain",
        "contrast": "standard",
    },
    "contrast": {
        "card_style": "shadow",
        "radius": 6,
        "border": 3,
        "title_style": "bar",
        "contrast": "high",
    },
    "soft": {
        "card_style": "filled",
        "radius": 20,
        "border": 0,
        "title_style": "plain",
        "contrast": "standard",
    },
}
"""Named token sets; ``classic`` is the default."""

DEFAULT_THEME_PRESET = "classic"

THEMED_WIDGET_TYPES = frozenset(
    {
        "calendar",
        "device_battery",
        "entities",
        "entity",
        "gauge",
        "graph",
        "meteogram",
        "sensor",
        "tile",
        "waste_schedule",
        "weather",
        "weather_today",
    }
)
"""Widget types that take the theme's card style when they have none.

Layout widgets (heading, separator, frame) and the full-bleed views
are left out so a theme never boxes them in.
"""


def _choice(raw: object, allowed: tuple[str, ...]) -> str | None:
    """Return *raw* as an override when it is an allowed value.

    Args:
        raw: Option value; ``"preset"``, missing or invalid values
            mean "no override".
        allowed: Accepted string values.

    Returns:
        The value, or ``None`` when it does not override.
    """
    value = str(raw) if raw is not None else ""
    return value if value in allowed else None


def resolve_theme(options: Mapping[str, Any]) -> Theme:
    """Resolve config entry options into a complete token set.

    Starts from the preset named by ``theme_preset`` (default
    ``classic``) and applies the individual overrides
    ``theme_card_style``, ``theme_radius``, ``theme_border``,
    ``theme_title_style`` and ``theme_contrast``.  The value
    ``"preset"`` and invalid values keep the preset's token.

    Args:
        options: Config entry options (or any mapping holding the
            ``theme_*`` keys).

    Returns:
        A new ``Theme`` dict.
    """
    name = str(options.get("theme_preset", DEFAULT_THEME_PRESET))
    theme = Theme(
        **THEME_PRESETS.get(name, THEME_PRESETS[DEFAULT_THEME_PRESET])
    )
    card_style = _choice(options.get("theme_card_style"), CARD_STYLES)
    if card_style is not None:
        theme["card_style"] = card_style
    radius = _choice(options.get("theme_radius"), RADIUS_OPTIONS)
    if radius is not None:
        theme["radius"] = int(radius)
    border = _choice(options.get("theme_border"), BORDER_OPTIONS)
    if border is not None:
        theme["border"] = int(border)
    title_style = _choice(options.get("theme_title_style"), TITLE_STYLES)
    if title_style is not None:
        theme["title_style"] = title_style
    contrast = _choice(options.get("theme_contrast"), CONTRASTS)
    if contrast is not None:
        theme["contrast"] = contrast
    return theme


def apply_theme_to_widget(
    widget: Mapping[str, Any], theme: Theme | None
) -> dict[str, Any] | None:
    """Return a copy of *widget* with the theme's card style filled in.

    Only widgets of a ``THEMED_WIDGET_TYPES`` type whose card style
    is missing or ``"none"`` (the editor's default) take the theme's
    style; any other explicit style is kept.

    Args:
        widget: Widget config.
        theme: Resolved theme, or ``None``.

    Returns:
        The updated copy, or ``None`` when the widget is unchanged.
    """
    if not theme or not theme.get("card_style"):
        return None
    if widget.get("type") not in THEMED_WIDGET_TYPES:
        return None
    if widget.get("card_style", "none") != "none":
        return None
    return {**widget, "card_style": theme["card_style"]}


def template_theme(
    widget: Mapping[str, Any], theme: Theme | None
) -> dict[str, Any]:
    """Return the theme tokens the shared SVG macros read.

    Args:
        widget: Widget config; its ``title_style`` overrides the
            theme's.
        theme: Resolved theme, or ``None`` for the classic look.

    Returns:
        Dict with ``radius``, ``border`` (``None`` = keep derived),
        ``title_style`` and ``shadow_offset``.
    """
    base = theme or THEME_PRESETS[DEFAULT_THEME_PRESET]
    title_style = _choice(widget.get("title_style"), TITLE_STYLES)
    return {
        "radius": base.get("radius"),
        "border": base.get("border"),
        "title_style": title_style or base.get("title_style", "plain"),
        "shadow_offset": SHADOW_OFFSET,
    }
