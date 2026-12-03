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

"""Tests for the week strip widget renderer."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, ClassVar
from unittest.mock import patch

from custom_components.eink_dashboard.svg_render import render_widget_svg
from custom_components.eink_dashboard.theme import resolve_theme
from tests.helpers import (
    assert_all_white,
    assert_has_dark_pixels,
    make_config,
    pixel,
    render_to_image,
)

# Thursday, like the prototype board.
_NOW = dt.datetime(2026, 12, 3, 8, 42)
_PATCH_NOW = "custom_components.eink_dashboard.widgets.week_strip._now"


def _ev(start: str, end: str, summary: str, all_day: bool = False) -> dict:
    """Build one ``calendar.get_events`` style event."""
    return {"start": start, "end": end, "summary": summary, "all_day": all_day}


_STATES: dict[str, Any] = {
    "calendar.family": {
        "state": "off",
        "attributes": {
            "week_events": [
                _ev("2026-12-05T16:00:00", "2026-12-05T18:00:00", "Becki"),
                _ev("2026-12-05T09:45:00", "2026-12-05T11:00:00", "Tour"),
                # Before the strip: must not show.
                _ev("2026-12-01T10:00:00", "2026-12-01T11:00:00", "Past"),
            ]
        },
    },
    "calendar.tobi": {
        "state": "off",
        "attributes": {
            "week_events": [
                _ev("2026-12-08T08:50:00", "2026-12-08T09:30:00", "Dentist"),
            ]
        },
    },
    "calendar.waste": {
        "state": "off",
        "attributes": {
            "week_events": [
                _ev("2026-12-04", "2026-12-05", "Paper bin", all_day=True),
            ]
        },
    },
    "weather.home": {
        "state": "cloudy",
        "attributes": {
            "forecast": [
                {
                    "datetime": "2026-12-03T11:00:00+00:00",
                    "condition": "cloudy",
                    "temperature": 0.2,
                    "templow": -2.2,
                },
                {
                    "datetime": "2026-12-05T11:00:00+00:00",
                    "condition": "sunny",
                    "temperature": 3.9,
                    "templow": -3.8,
                },
            ]
        },
    },
}


class TestRenderWeekStrip:
    """Verify rendering of the week strip widget."""

    _DEFAULTS: ClassVar[dict[str, object]] = {
        "width": 840,
        "height": 300,
        "display_levels": 16,
        "time_format": "24",
        "language": "en",
        "states": _STATES,
    }

    def _config(self, **overrides: object) -> dict[str, object]:
        """Build a display config with optional overrides."""
        return make_config(self._DEFAULTS, **overrides)

    def _widget(self, **overrides: object) -> dict[str, object]:
        """Build a week strip widget config."""
        base: dict[str, object] = {
            "type": "week_strip",
            "entity": ["calendar.family", "calendar.tobi", "calendar.waste"],
            "x": 0,
            "y": 0,
            "w": 840,
            "h": 300,
        }
        base.update(overrides)
        return base

    def _svg(self, widget: dict[str, object], **cfg: object) -> str:
        """Render *widget* to SVG with the clock patched to ``_NOW``."""
        with patch(_PATCH_NOW, return_value=_NOW):
            return render_widget_svg(widget, self._config(**cfg))

    # ── Days ─────────────────────────────────────────────

    def test_seven_days_from_today(self) -> None:
        # The strip starts today and shows seven day numbers.
        svg = self._svg(self._widget())
        nums = [int(n) for n in re.findall(r'class="ws-num"[^>]*>(\d+)<', svg)]
        assert nums == [3, 4, 5, 6, 7, 8, 9]

    def test_days_option(self) -> None:
        # ``days`` shortens the strip; it is capped at seven.
        short = self._svg(self._widget(days=3))
        assert len(re.findall(r'class="ws-num"', short)) == 3
        capped = self._svg(self._widget(days=12))
        assert len(re.findall(r'class="ws-num"', capped)) == 7

    def test_weekday_labels_follow_language(self) -> None:
        # Weekday abbreviations are localized.
        assert ">Thu<" in self._svg(self._widget())
        assert ">Do.<" in self._svg(self._widget(), language="de")

    def test_today_is_inverted(self) -> None:
        # Today's header has a black background with white text.
        with patch(_PATCH_NOW, return_value=_NOW):
            img = render_to_image([self._widget()], self._config())
        # Corner region of the first header is black; the second
        # column's header corner stays white.
        assert pixel(img, 8, 6) < 64
        assert pixel(img, 120 + 8, 6) > 200

    # ── Events ───────────────────────────────────────────

    def test_events_in_their_columns(self) -> None:
        # Events appear, sorted by time within a day; events before
        # today are left out.
        svg = self._svg(self._widget())
        assert "Tour" in svg
        assert "Becki" in svg
        assert "Dentist" in svg
        assert "Past" not in svg
        assert svg.index("Tour") < svg.index("Becki")
        assert ">9:45<" in svg
        assert ">16:00<" in svg

    def test_all_day_event_is_pill(self) -> None:
        # All-day events render as a filled pill with white text.
        svg = self._svg(self._widget())
        assert re.search(r'class="ws-pill"', svg)
        m = re.search(r'<text[^>]*fill="#ffffff"[^>]*>Paper bin<', svg)
        assert m is not None

    def test_calendar_markers_by_position(self) -> None:
        # Each calendar gets its own marker shape, in entity order.
        svg = self._svg(self._widget())
        assert 'class="ws-marker ws-dot"' in svg  # calendar.family
        assert 'class="ws-marker ws-ring"' in svg  # calendar.tobi

    def test_overflow_shows_count(self) -> None:
        # Events that do not fit are summarised as "+n".
        many = [
            _ev(
                f"2026-12-05T{h:02d}:00:00",
                f"2026-12-05T{h:02d}:30:00",
                f"E{h}",
            )
            for h in range(8, 20)
        ]
        states = {
            **_STATES,
            "calendar.busy": {
                "state": "off",
                "attributes": {"week_events": many},
            },
        }
        svg = self._svg(
            self._widget(entity="calendar.busy", h=200),
            states=states,
        )
        assert re.search(r">\+\d+<", svg)

    def test_long_title_truncated(self) -> None:
        # Event titles are cut with an ellipsis to the column width.
        states = {
            "calendar.long": {
                "state": "off",
                "attributes": {
                    "week_events": [
                        _ev(
                            "2026-12-04T10:00:00",
                            "2026-12-04T11:00:00",
                            "A very long event title that cannot fit",
                        )
                    ]
                },
            }
        }
        svg = self._svg(self._widget(entity="calendar.long"), states=states)
        assert "…" in svg
        assert "cannot fit" not in svg

    # ── Weather ──────────────────────────────────────────

    def test_weather_per_day(self) -> None:
        # With a weather entity, days with a forecast show the high.
        svg = self._svg(self._widget(weather_entity="weather.home"))
        assert ">4°<" in svg  # Saturday 3.9 rounded
        assert ">0°<" in svg  # Thursday 0.2 rounded
        assert svg.count('class="ws-wx"') == 2

    def test_no_weather_without_entity(self) -> None:
        # Without weather_entity there is no weather row.
        svg = self._svg(self._widget())
        assert 'class="ws-wx"' not in svg

    # ── Robustness ───────────────────────────────────────

    def test_missing_calendar_still_draws_days(self) -> None:
        # Unknown entities are skipped; the day grid still renders.
        w = self._widget(entity="calendar.nope")
        with patch(_PATCH_NOW, return_value=_NOW):
            img = render_to_image([w], self._config())
        assert_has_dark_pixels(img, 0, 0, 840, 60)

    def test_no_entity_blank(self) -> None:
        # Without any entity the widget stays blank.
        w = self._widget(entity="")
        with patch(_PATCH_NOW, return_value=_NOW):
            img = render_to_image([w], self._config())
        assert_all_white(img, 0, 0, 840, 300)

    def test_title_shown(self) -> None:
        # An optional title is drawn above the strip.
        svg = self._svg(self._widget(title="This week"))
        assert "This week" in svg

    # ── Card frame ───────────────────────────────────────

    def test_no_frame_by_default(self) -> None:
        # Without a card style the columns span the full width.
        svg = self._svg(self._widget())
        assert '<rect x="1" y="1"' not in svg
        assert re.search(r'<rect x="2" y="0"', svg)

    def test_border_frame_insets_columns(self) -> None:
        # A border frame is drawn and the columns move inside it.
        svg = self._svg(self._widget(card_style="border"))
        assert 'stroke="#000000"' in svg or 'stroke="#000"' in svg
        assert not re.search(r'<rect x="2" y="0"', svg)
        first_num_x = float(re.findall(r'class="ws-num" x="([\d.]+)"', svg)[0])
        assert first_num_x > 840 / 7 / 2

    def test_theme_frames_strip(self) -> None:
        # The theme's card style and radius reach the strip.
        svg = self._svg(
            self._widget(), theme=resolve_theme({"theme_preset": "cards"})
        )
        assert 'rx="14"' in svg

    def test_shadow_frame(self) -> None:
        # The shadow style draws the offset block.
        svg = self._svg(self._widget(card_style="shadow"))
        assert 'class="eink-card-shadow"' in svg

    def test_left_bar_frame(self) -> None:
        # The left bar style draws the bar and shifts the columns.
        plain = self._svg(self._widget())
        bar = self._svg(self._widget(card_style="left_bar"))
        x_plain = float(re.findall(r'class="ws-num" x="([\d.]+)"', plain)[0])
        x_bar = float(re.findall(r'class="ws-num" x="([\d.]+)"', bar)[0])
        assert 'class="eink-divider"' in bar
        assert x_bar > x_plain
