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

"""Tests for parsing layouts exported as YAML."""

from __future__ import annotations

import pytest

from custom_components.eink_dashboard.http import parse_layout_yaml

_LAYOUT = """\
widgets:
  - type: heading
    heading: Hello
    x: 8
    y: 8
    fonts:
      heading:
        size: 40
  - type: separator
    y: 100
style:
  theme_preset: soft
  theme_radius: "8"
  layout_grid:
    enabled: true
    columns: 12
    rows: 8
    gap: 24
    margin: 24
"""


class TestParseLayoutYaml:
    """parse_layout_yaml accepts exports and rejects bad input."""

    def test_parses_export(self) -> None:
        # Widgets and style come back ready to store.
        result = parse_layout_yaml(_LAYOUT)
        assert [w["type"] for w in result["widgets"]] == [
            "heading",
            "separator",
        ]
        assert result["widgets"][0]["fonts"]["heading"]["size"] == 40
        assert result["style"]["theme_preset"] == "soft"
        assert result["style"]["theme_radius"] == "8"
        assert result["style"]["layout_grid"]["gap"] == 24

    def test_widgets_only(self) -> None:
        # Either section may be given alone.
        result = parse_layout_yaml("widgets:\n  - type: separator\n")
        assert "style" not in result
        assert result["widgets"] == [{"type": "separator"}]

    def test_style_only(self) -> None:
        result = parse_layout_yaml("style:\n  theme_preset: cards\n")
        assert "widgets" not in result
        assert result["style"] == {"theme_preset": "cards"}

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("", "No YAML"),
            ("widgets: [", "Invalid YAML"),
            ("- a\n- b\n", "must contain"),
            ("foo: 1\n", "must contain"),
            ("widgets: []\nfoo: 1\n", "Unknown top-level"),
            ("widgets: 3\n", "must be a list"),
            ("widgets:\n  - type: nope\n", "Invalid widget type"),
            ("widgets:\n  - 5\n", "must be an object"),
            ("style:\n  theme_preset: neon\n", "Invalid theme preset"),
            (
                "widgets:\n  - type: heading\n    d: 2026-12-03\n",
                "quote dates",
            ),
        ],
    )
    def test_rejects_invalid(self, text: str, message: str) -> None:
        with pytest.raises(ValueError, match=message):
            parse_layout_yaml(text)

    def test_rejects_huge_text(self) -> None:
        with pytest.raises(ValueError, match="too large"):
            parse_layout_yaml("widgets: []\n" + "#" * 300_000)
