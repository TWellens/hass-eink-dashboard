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

"""Tests for the selectable bundled font families."""

from __future__ import annotations

import re

import pytest

from custom_components.eink_dashboard.const import (
    SELECTABLE_FONT_FAMILIES,
    FontFamily,
)
from custom_components.eink_dashboard.fonts import font_family, font_path
from custom_components.eink_dashboard.render import _load_font
from custom_components.eink_dashboard.svg_render import render_widget_svg


@pytest.mark.parametrize(
    "family",
    [FontFamily.NUNITO, FontFamily.SPACE_GROTESK, FontFamily.SILKSCREEN],
)
def test_family_has_bundled_faces(family: FontFamily) -> None:
    # Every weight resolves to an existing file of that family.
    for kwargs in ({}, {"medium": True}, {"bold": True}):
        path = font_path(16, family=family, **kwargs)
        assert path.is_file(), path
        assert path.parent.name == family.replace(" ", "")


def test_silkscreen_medium_falls_back_to_regular() -> None:
    # Silkscreen has no Medium face, like resvg's CSS matching.
    path = font_path(16, medium=True, family=FontFamily.SILKSCREEN)
    assert path.name == "Silkscreen-Regular.ttf"


def test_font_stack_lists_family_first() -> None:
    # The chosen family comes first, quoted, with Roboto as backup.
    assert (
        font_family(16, "Space Grotesk") == "'Space Grotesk', Roboto, TRMNL16"
    )
    assert font_family(16, "Roboto") == "Roboto, TRMNL16"


def test_selectable_excludes_inter() -> None:
    assert FontFamily.INTER not in SELECTABLE_FONT_FAMILIES
    assert FontFamily.NUNITO in SELECTABLE_FONT_FAMILIES


def test_rendered_widget_uses_family() -> None:
    # A widget rendered with Nunito names it in every text element.
    svg = render_widget_svg(
        {
            "type": "heading",
            "heading": "Hallo",
            "x": 0,
            "y": 0,
            "w": 300,
            "h": 60,
        },
        {
            "width": 300,
            "height": 60,
            "display_levels": 16,
            "states": {},
            "font_family": "Nunito",
        },
    )
    families = re.findall(r'font-family="([^"]+)"', svg)
    assert families
    assert all(
        f.startswith("&#39;Nunito&#39;") or f.startswith("'Nunito'")
        for f in families
    )


def test_measurement_differs_per_family() -> None:
    # Text widths are measured with the chosen family's own file.
    nunito = _load_font(20, family=FontFamily.NUNITO)
    grotesk = _load_font(20, family=FontFamily.SPACE_GROTESK)
    assert nunito.getlength("Wochenmarkt") != grotesk.getlength("Wochenmarkt")


def test_added_family_loads_outline_fonts_first(monkeypatch) -> None:
    # Glyphs missing in an added family come from Roboto, not TRMNL:
    # resvg falls back to the first loaded font that has the glyph.
    from custom_components.eink_dashboard import svg_render

    calls: list[dict] = []

    def fake(**kwargs):
        calls.append(kwargs)
        return b"\x89PNG\r\n\x1a\n"

    monkeypatch.setattr(svg_render.resvg_py, "svg_to_bytes", fake)
    svg_render._svg_to_png(
        '<svg><text font-family="&#39;Nunito&#39;, Roboto, TRMNL16">'
        "x</text></svg>",
        10,
        10,
    )
    svg_render._svg_to_png(
        '<svg><text font-family="Roboto, TRMNL16">x</text></svg>', 10, 10
    )
    assert calls[0]["font_dirs"][0].endswith("Roboto")
    assert calls[0]["font_dirs"][-1].endswith("TRMNL")
    assert calls[1]["font_dirs"][0].endswith("TRMNL")
