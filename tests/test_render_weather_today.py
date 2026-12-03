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

"""Tests for the weather today widget renderer."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, ClassVar
from unittest.mock import patch

from custom_components.eink_dashboard.svg_render import render_widget_svg
from tests.helpers import assert_all_white, make_config, render_to_image

_NOW = dt.datetime(2026, 12, 3, 8, 42)
_PATCH_NOW = "custom_components.eink_dashboard.widgets.weather_today._now"


def _hourly(hour: int, condition: str, temp: float) -> dict[str, Any]:
    """Build one hourly forecast entry for 3 Dec 2026."""
    return {
        "datetime": f"2026-12-03T{hour:02d}:00:00+01:00",
        "condition": condition,
        "temperature": temp,
    }


_STATES: dict[str, Any] = {
    "weather.home": {
        "state": "cloudy",
        "attributes": {
            "temperature": -1.3,
            "temperature_unit": "°C",
            "humidity": 92,
            "pressure": 1039.4,
            "pressure_unit": "hPa",
            "wind_speed": 3.2,
            "wind_speed_unit": "km/h",
            "cloud_coverage": 100,
            "precipitation_unit": "mm",
            "forecast": [
                {
                    "datetime": "2026-12-03T11:00:00+00:00",
                    "condition": "cloudy",
                    "temperature": 0.2,
                    "templow": -2.2,
                    "precipitation": 0.0,
                },
            ],
            "forecast_hourly": [
                _hourly(7, "fog", -2.0),  # past: skipped
                _hourly(8, "cloudy", -1.3),
                _hourly(9, "cloudy", -1.0),
                _hourly(10, "partlycloudy", -0.4),
                _hourly(11, "sunny", 0.1),
                _hourly(12, "sunny", 0.2),
                _hourly(13, "cloudy", 0.0),
            ],
        },
    },
}


class TestRenderWeatherToday:
    """Verify rendering of the weather today widget."""

    _DEFAULTS: ClassVar[dict[str, object]] = {
        "width": 480,
        "height": 360,
        "display_levels": 16,
        "time_format": "24",
        "language": "en",
        "number_format": "language",
        "time_zone": "Europe/Berlin",
        "states": _STATES,
    }

    def _widget(self, **overrides: object) -> dict[str, object]:
        """Build a weather today widget config."""
        base: dict[str, object] = {
            "type": "weather_today",
            "entity": "weather.home",
            "x": 0,
            "y": 0,
            "w": 480,
            "h": 360,
        }
        base.update(overrides)
        return base

    def _svg(self, widget: dict[str, object], **cfg: object) -> str:
        """Render *widget* with the clock patched to ``_NOW``."""
        config = make_config(self._DEFAULTS, **cfg)
        with patch(_PATCH_NOW, return_value=_NOW):
            return render_widget_svg(widget, config)  # type: ignore[arg-type]

    def test_hero_temperature(self) -> None:
        # The current temperature is the large hero value.
        svg = self._svg(self._widget())
        assert re.search(r'class="wt-temp"[^>]*>-1\.3°C<', svg)

    def test_auto_title_with_date(self) -> None:
        # Without a title the header reads "Today · <date>".
        assert "Today · Thu, Dec 3" in self._svg(self._widget())

    def test_auto_title_german(self) -> None:
        # The header is localized.
        svg = self._svg(self._widget(), language="de")
        assert "Heute · Do., 3. Dez." in svg

    def test_custom_and_empty_title(self) -> None:
        # A title replaces the header; an empty title hides it.
        assert "Outside" in self._svg(self._widget(title="Outside"))
        assert "Today" not in self._svg(self._widget(title=""))

    def test_high_low_and_precipitation(self) -> None:
        # Today's high, low and precipitation sit beside the hero.
        svg = self._svg(self._widget())
        assert "↑ 0.2°" in svg
        assert "↓ -2.2°" in svg
        assert re.search(r">0(\.0)?mm<", svg)

    def test_stats_row(self) -> None:
        # Humidity, pressure, wind and clouds with labels.
        svg = self._svg(self._widget())
        for text in ("Humidity", "92%", "1,039hPa", "3km/h", "Clouds", "100%"):
            assert text in svg, text

    def test_stats_german_labels(self) -> None:
        # Stat labels follow the language.
        svg = self._svg(self._widget(), language="de")
        assert "Feuchte" in svg
        assert "Wolken" in svg

    def test_hourly_strip(self) -> None:
        # Upcoming hours start with "Now"; past hours are skipped.
        svg = self._svg(self._widget())
        hours = re.findall(r'class="wt-hour"[^>]*>([^<]+)<', svg)
        assert hours[0] == "Now"
        assert "07" not in hours
        assert hours[1:3] == ["09", "10"]
        assert len(re.findall(r'class="wt-hicon"', svg)) == len(hours)

    def test_hourly_hidden_when_short(self) -> None:
        # A short widget drops the hourly strip, keeping the hero.
        svg = self._svg(self._widget(h=110))
        assert 'class="wt-hour"' not in svg
        assert 'class="wt-temp"' in svg

    def test_hourly_off(self) -> None:
        # show_hourly: false hides the strip.
        svg = self._svg(self._widget(show_hourly=False))
        assert 'class="wt-hour"' not in svg

    def test_card_style_frames(self) -> None:
        # Card styles apply like on other widgets.
        svg = self._svg(self._widget(card_style="border"))
        assert re.search(r'<rect[^>]*fill="none"[^>]*stroke="#000000"', svg)

    def test_missing_entity_blank(self) -> None:
        # Unknown entities render a blank widget.
        w = self._widget(entity="weather.nope")
        with patch(_PATCH_NOW, return_value=_NOW):
            img = render_to_image([w], make_config(self._DEFAULTS))
        assert_all_white(img, 0, 0, 480, 360)

    def test_without_forecasts(self) -> None:
        # Missing forecasts drop high/low and the hourly strip.
        states = {
            "weather.home": {
                "state": "sunny",
                "attributes": {"temperature": 21, "temperature_unit": "°C"},
            }
        }
        svg = self._svg(self._widget(), states=states)
        assert re.search(r'class="wt-temp"[^>]*>21°C<', svg)
        assert "↑" not in svg
        assert 'class="wt-hour"' not in svg
