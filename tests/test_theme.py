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

"""Tests for the display theme and its design tokens."""

from __future__ import annotations

import re
from typing import Any, ClassVar

import pytest

from custom_components.eink_dashboard.svg_render import render_widget_svg
from custom_components.eink_dashboard.theme import (
    THEME_PRESETS,
    resolve_theme,
)
from tests.helpers import make_config

_STATES: dict[str, Any] = {
    "calendar.home": {
        "state": "off",
        "attributes": {
            "events": [
                {
                    "start": "2099-06-12T09:00:00",
                    "end": "2099-06-12T10:00:00",
                    "summary": "Dentist",
                },
                {
                    "start": "2099-06-13T16:00:00",
                    "end": "2099-06-13T18:00:00",
                    "summary": "Becki",
                },
            ]
        },
    },
}


class TestResolveTheme:
    """Option values resolve to a complete token set."""

    def test_default_is_classic(self) -> None:
        # No theme options: the classic theme changes nothing.
        theme = resolve_theme({})
        assert theme == THEME_PRESETS["classic"]
        assert theme["card_style"] is None
        assert theme["radius"] is None
        assert theme["border"] is None

    def test_preset_tokens(self) -> None:
        # A preset fills every token.
        theme = resolve_theme({"theme_preset": "cards"})
        assert theme["card_style"] == "border"
        assert theme["radius"] == 14
        assert theme["border"] == 2

    def test_unknown_preset_falls_back(self) -> None:
        # An unknown preset name resolves to classic.
        assert resolve_theme({"theme_preset": "nope"}) == resolve_theme({})

    def test_overrides_win(self) -> None:
        # Individual tokens override the preset; "preset" keeps it.
        theme = resolve_theme(
            {
                "theme_preset": "cards",
                "theme_radius": "4",
                "theme_border": "preset",
                "theme_title_style": "bar",
                "theme_card_style": "shadow",
                "theme_contrast": "high",
            }
        )
        assert theme["radius"] == 4
        assert theme["border"] == 2
        assert theme["title_style"] == "bar"
        assert theme["card_style"] == "shadow"
        assert theme["contrast"] == "high"

    def test_invalid_override_ignored(self) -> None:
        # Values outside the allowed set keep the preset token.
        theme = resolve_theme(
            {
                "theme_preset": "cards",
                "theme_radius": "huge",
                "theme_card_style": "sparkles",
            }
        )
        assert theme["radius"] == 14
        assert theme["card_style"] == "border"


class TestRenderWithTheme:
    """The theme changes the rendered widgets."""

    _DEFAULTS: ClassVar[dict[str, object]] = {
        "width": 400,
        "height": 300,
        "display_levels": 16,
        "time_format": "24",
        "language": "en",
        "states": _STATES,
    }

    def _svg(
        self, widget: dict[str, object] | None = None, **theme: object
    ) -> str:
        """Render a calendar widget with the given theme options."""
        w: dict[str, object] = {
            "type": "calendar",
            "entity": "calendar.home",
            "title": "Agenda",
            "x": 0,
            "y": 0,
            "w": 400,
            "h": 200,
        }
        w.update(widget or {})
        cfg = make_config(self._DEFAULTS, theme=resolve_theme(theme))
        return render_widget_svg(w, cfg)  # type: ignore[arg-type]

    def test_classic_matches_no_theme(self) -> None:
        # The classic theme renders byte-identical to no theme at all.
        w: dict[str, object] = {
            "type": "calendar",
            "entity": "calendar.home",
            "title": "Agenda",
            "x": 0,
            "y": 0,
            "w": 400,
            "h": 200,
        }
        plain = render_widget_svg(
            w,  # type: ignore[arg-type]
            make_config(self._DEFAULTS),
        )
        assert self._svg() == plain

    def test_preset_frames_unstyled_widgets(self) -> None:
        # The cards preset draws a rounded border around widgets that
        # have no card style of their own.
        svg = self._svg(theme_preset="cards")
        assert re.search(r'rx="14"[^>]*fill="none"', svg)
        assert 'stroke-width="2"' in svg

    def test_explicit_card_style_kept(self) -> None:
        # A widget's own card style beats the theme's.
        svg = self._svg({"card_style": "left_bar"}, theme_preset="cards")
        assert 'class="eink-divider"' in svg
        assert not re.search(r'rx="14"[^>]*fill="none"', svg)

    def test_radius_applies_to_explicit_border(self) -> None:
        # Radius and border tokens also restyle explicit borders.
        svg = self._svg(
            {"card_style": "border"},
            theme_radius="20",
            theme_border="3",
        )
        assert re.search(r'rx="20"[^>]*fill="none"', svg)
        assert 'stroke-width="3"' in svg

    def test_heading_not_framed(self) -> None:
        # Layout widgets such as headings stay unframed.
        cfg = make_config(
            self._DEFAULTS, theme=resolve_theme({"theme_preset": "cards"})
        )
        heading = {
            "type": "heading",
            "heading": "Hello",
            "x": 0,
            "y": 0,
            "w": 400,
            "h": 40,
        }
        plain = render_widget_svg(
            heading,  # type: ignore[arg-type]
            make_config(self._DEFAULTS),
        )
        assert render_widget_svg(heading, cfg) == plain  # type: ignore[arg-type]

    def test_filled_card(self) -> None:
        # The filled style draws a light gray card without a stroke.
        svg = self._svg(theme_card_style="filled")
        assert re.search(
            r'class="eink-card-fill"[^>]*fill="#[0-9a-f]{6}"', svg
        )

    def test_shadow_card(self) -> None:
        # The shadow style draws an offset black block behind the card.
        svg = self._svg(theme_card_style="shadow")
        assert 'class="eink-card-shadow"' in svg
        assert re.search(r'fill="#ffffff"[^>]*stroke="#000000"', svg)

    @pytest.mark.parametrize(
        ("style", "marker"),
        [
            ("underline", 'class="eink-title-rule"'),
            ("bar", 'class="eink-title-bar"'),
        ],
    )
    def test_title_styles(self, style: str, marker: str) -> None:
        # Title styles add a rule below or a bar behind the title.
        svg = self._svg(theme_title_style=style)
        assert marker in svg
        assert "Agenda" in svg

    def test_title_bar_text_is_white(self) -> None:
        # On the title bar the title text is white.
        svg = self._svg(theme_title_style="bar")
        assert re.search(r'fill="#ffffff">Agenda<', svg)

    def test_widget_title_style_override(self) -> None:
        # A widget's own title style beats the theme's.
        svg = self._svg({"title_style": "plain"}, theme_title_style="bar")
        assert 'class="eink-title-bar"' not in svg

    def test_high_contrast_blackens_text(self) -> None:
        # High contrast renders gray text in black.
        gray = self._svg()
        high = self._svg(theme_contrast="high")
        assert 'fill="#787878"' in gray
        assert 'fill="#787878"' not in high


class TestStyleOptions:
    """Style updates from the card editor."""

    def test_style_from_empty_options(self) -> None:
        # Unset options read as the classic preset and default grid.
        from custom_components.eink_dashboard.theme import (
            DEFAULT_GRID,
            style_from_options,
        )

        style = style_from_options({})
        assert style["theme_preset"] == "classic"
        assert style["theme_radius"] == "preset"
        assert style["layout_grid"] == DEFAULT_GRID

    def test_validate_accepts_known_values(self) -> None:
        # Valid presets, tokens and grid values pass through.
        from custom_components.eink_dashboard.theme import validate_style

        update = validate_style(
            {
                "theme_preset": "soft",
                "theme_radius": "8",
                "theme_contrast": "preset",
                "layout_grid": {"enabled": True, "columns": 6, "rows": 4},
            }
        )
        assert update["theme_preset"] == "soft"
        assert update["theme_radius"] == "8"
        assert update["layout_grid"]["columns"] == 6
        assert update["layout_grid"]["gap"] == 8
        assert update["layout_grid"]["enabled"] is True

    def test_validate_accepts_font_family(self) -> None:
        # Selectable families pass; the style reports the resolved one.
        from custom_components.eink_dashboard.theme import (
            style_from_options,
            validate_style,
        )

        assert validate_style({"font_family": "Nunito"}) == {
            "font_family": "Nunito"
        }
        assert style_from_options({})["font_family"] == "Roboto"
        assert (
            style_from_options({"font_family": "Space Grotesk"})["font_family"]
            == "Space Grotesk"
        )

    @pytest.mark.parametrize(
        "body",
        [
            [],
            {"theme_preset": "neon"},
            {"theme_radius": "99"},
            {"layout_grid": {"columns": 0}},
            {"layout_grid": {"columns": True}},
            {"layout_grid": {"depth": 3}},
            {"font_family": "Comic Sans"},
            {"font_family": "Inter"},
        ],
    )
    def test_validate_rejects_invalid(self, body: object) -> None:
        # Unknown keys and out-of-range values are rejected.
        from custom_components.eink_dashboard.theme import validate_style

        with pytest.raises(ValueError):
            validate_style(body)

    def test_resolve_grid_clamps(self) -> None:
        # Stored grid values are clamped to their limits.
        from custom_components.eink_dashboard.theme import resolve_grid

        grid = resolve_grid({"layout_grid": {"columns": 99, "gap": -5}})
        assert grid["columns"] == 24
        assert grid["gap"] == 0
