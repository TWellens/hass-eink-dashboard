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

"""Week strip widget context builder.

A compact row of day columns starting today: weekday and day number
(today inverted), an optional weather icon with the day's high, and
the day's events as stacked blocks.  Unlike the week calendar it has
no time axis, so it stays readable in a short widget.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from ..const import (
    COLOR_LIGHT_GRAY,
    DEFAULT_CARD_STYLE,
    DisplayConfig,
    FontWeight,
)
from ..svg_render import _fit_width_filter, _weather_svg_filter
from ..theme import FRAMED_CARD_STYLES, SHADOW_OFFSET
from ._helpers import _color_context, _resolve_tz, _widget_dim
from .week_calendar import _snap_gray, _title_band, week_calendar_entity_ids

if TYPE_CHECKING:
    import markupsafe

    from ..widget_config import WeekCalendarWidget, WeekStripWidget

_LOGGER = logging.getLogger(__name__)

MAX_DAYS = 7
"""The event fetch window covers today plus six days."""

DEFAULT_H = 220
"""Widget height in pixels when ``h`` is omitted."""

MARKERS = ("dot", "ring", "square", "diamond")
"""Marker shape per calendar, by position in ``entity``; repeats."""


@dataclass
class _Event:
    """One event as shown in a day column."""

    sort_key: tuple[int, int]
    summary: str
    all_day: bool
    time_label: str
    marker: str


@dataclass
class _Day:
    """The events collected for one day."""

    day: date
    events: list[_Event] = field(default_factory=list)


def _now(config: DisplayConfig) -> datetime:
    """Return the current local wall-clock time as a naive datetime.

    Isolated so tests can patch the clock.

    Args:
        config: Display config; ``time_zone`` selects the zone.

    Returns:
        Naive ``datetime`` in HA's configured time zone.
    """
    return datetime.now(_resolve_tz(config)).replace(tzinfo=None)


def _parse(raw: object) -> datetime | None:
    """Parse an event boundary into a naive local datetime.

    Args:
        raw: ``"YYYY-MM-DD"`` or an ISO 8601 datetime string; any
            offset is dropped so the wall-clock value is kept.

    Returns:
        The parsed datetime, or ``None`` when *raw* is not a date.
    """
    text = str(raw or "")
    try:
        if len(text) == 10:
            return datetime.combine(
                date.fromisoformat(text), datetime.min.time()
            )
        return datetime.fromisoformat(text).replace(tzinfo=None)
    except ValueError:
        return None


def _collect(
    widget: WeekStripWidget,
    states: dict[str, Any],
    days: list[date],
    time_format: str,
) -> list[_Day]:
    """Sort the calendars' ``week_events`` into the displayed days.

    All-day events appear on every day they cover (the end date is
    exclusive); timed events on every day they touch.  Each event
    carries the marker of its calendar.

    Args:
        widget: Widget config with ``entity`` (ID or list of IDs).
        states: Display states with injected ``week_events``.
        days: The displayed dates, starting today.
        time_format: ``"24"`` or ``"12"``.

    Returns:
        One ``_Day`` per displayed date with its events sorted:
        all-day first, then by start time.
    """
    from ..render import _format_hm

    out = [_Day(d) for d in days]
    index = {d: i for i, d in enumerate(days)}
    for pos, entity_id in enumerate(week_calendar_entity_ids(widget)):
        attrs = (states.get(entity_id) or {}).get("attributes") or {}
        events = attrs.get("week_events")
        if not isinstance(events, list):
            continue
        marker = MARKERS[pos % len(MARKERS)]
        for ev in events:
            if not isinstance(ev, dict):
                continue
            start, end = _parse(ev.get("start")), _parse(ev.get("end"))
            if start is None:
                continue
            end = end if end and end > start else start
            summary = str(ev.get("summary", ""))
            all_day = (
                bool(ev.get("all_day")) or len(str(ev.get("start"))) == 10
            )
            if all_day:
                last = max(start.date(), end.date() - timedelta(days=1))
            else:
                last = (end - timedelta(minutes=1)).date()
                last = max(last, start.date())
            d = start.date()
            while d <= last:
                if d in index:
                    first_day = d == start.date()
                    out[index[d]].events.append(
                        _Event(
                            sort_key=(
                                (0, 0)
                                if all_day
                                else (1, start.hour * 60 + start.minute)
                            ),
                            summary=summary,
                            all_day=all_day,
                            time_label=(
                                ""
                                if all_day
                                else _format_hm(
                                    (start.hour, start.minute)
                                    if first_day
                                    else (0, 0),
                                    time_format,
                                )
                            ),
                            marker=marker,
                        )
                    )
                d += timedelta(days=1)
    for day in out:
        day.events.sort(key=lambda e: e.sort_key)
    return out


def _forecast_by_day(
    states: dict[str, Any], entity_id: str
) -> dict[date, dict[str, Any]]:
    """Index a weather entity's daily forecast by date.

    Args:
        states: Display states; ``attributes["forecast"]`` is
            injected by ``_fetch_forecasts()``.
        entity_id: Weather entity ID, or ``""``.

    Returns:
        Mapping of forecast date to its forecast entry.
    """
    if not entity_id:
        return {}
    attrs = (states.get(entity_id) or {}).get("attributes") or {}
    result: dict[date, dict[str, Any]] = {}
    for entry in attrs.get("forecast") or []:
        if not isinstance(entry, dict):
            continue
        try:
            d = date.fromisoformat(str(entry.get("datetime", ""))[:10])
        except ValueError:
            continue
        result.setdefault(d, entry)
    return result


def _build_week_strip_context(
    widget: WeekStripWidget,
    config: DisplayConfig,
) -> dict[str, object]:
    """Build the Jinja2 context for the week strip widget.

    Shows ``days`` columns starting today.  Each column has a header
    with the localized weekday and the day number (today inverted),
    an optional weather row with the condition icon and the rounded
    daily high, and the day's events: all-day events as filled
    pills, timed events as a marker, the start time and the
    truncated summary.  Events that do not fit are summarised as
    ``"+n"`` at the bottom of the column.

    Events come from ``states[entity]["attributes"]["week_events"]``
    (injected by ``_fetch_week_calendar_events()``), the forecast
    from ``states[weather_entity]["attributes"]["forecast"]``
    (injected by ``_fetch_forecasts()``).

    Args:
        widget: Widget config.  Recognised keys: ``entity``
            (calendar entity ID or list of IDs; their position picks
            the marker shape: dot, ring, square, diamond),
            ``weather_entity`` (optional weather entity),
            ``days`` (1-7, default 7), ``title``, ``card_style``,
            ``x``, ``y``, ``w``, ``h``.
        config: Display config with ``states``, ``language``,
            ``time_format``, ``display_levels``, ``font_scale`` and
            ``time_zone``.

    Returns:
        Template context consumed by ``week_strip.svg.j2``; contains
        ``has_days: False`` when no calendar entity is configured.
    """
    from ..render import _babel_format_date, _font_weight_svg

    x = widget.get("x", 0)
    svg_w = _widget_dim(widget, "w", config["width"] - x)
    svg_h = _widget_dim(widget, "h", DEFAULT_H)
    base: dict[str, object] = {
        "w": svg_w,
        "h": svg_h,
        "has_days": False,
        **_color_context(),
    }
    if not week_calendar_entity_ids(widget):
        return base

    title: str = widget.get("title", "")
    language: str = config.get("language", "en")
    time_format: str = config.get("time_format", "24")
    display_levels: int = config.get("display_levels", 16)
    font_scale: float = config.get("font_scale", 1.0)
    states = config.get("states", {})

    try:
        n_days = int(widget.get("days", MAX_DAYS))
    except (TypeError, ValueError):
        n_days = MAX_DAYS
    n_days = max(1, min(MAX_DAYS, n_days))
    today = _now(config).date()
    days = [today + timedelta(days=i) for i in range(n_days)]

    title_font_sz, title_weight, content_y, content_h = _title_band(
        cast("WeekCalendarWidget", widget), title, svg_h, font_scale
    )

    # Card frame: the day columns sit inside the frame's insets.
    card_style = str(widget.get("card_style", DEFAULT_CARD_STYLE))
    framed = card_style in FRAMED_CARD_STYLES
    card_pad = max(4, round(min(svg_w / n_days, content_h) * 0.06))
    bar_w = max(3, round(card_pad * 0.5)) if card_style == "left_bar" else 0
    ix0 = (card_pad if framed else 0) + (bar_w + card_pad if bar_w else 0)
    ix1 = svg_w - (card_pad if framed else 0)
    iy0 = content_y + (card_pad if framed else 0)
    iy1 = svg_h - (card_pad if framed else 0)
    if card_style == "shadow":
        ix1 -= SHADOW_OFFSET
        iy1 -= SHADOW_OFFSET
    inner_w = max(1, ix1 - ix0)
    body_h = max(1, iy1 - iy0)

    col_w = inner_w / n_days
    pad = max(3, round(col_w * 0.06))

    # Sizes follow the column width and the available height, so the
    # strip works both as a wide banner and as a tall block.
    header_h = max(24, round(min(col_w * 0.5, body_h * 0.28)))
    weekday_font = max(9, round(header_h * 0.3 * font_scale))
    num_font = max(11, round(header_h * 0.44 * font_scale))
    forecast = _forecast_by_day(states, str(widget.get("weather_entity", "")))
    wx_h = round(header_h * 0.6) if forecast else 0
    temp_font = max(9, round(wx_h * 0.5 * font_scale)) if wx_h else 0
    ev_font = max(9, round(header_h * 0.26 * font_scale))
    gap = max(2, round(ev_font * 0.35))
    timed_h = round(ev_font * 2.45)
    pill_h = round(ev_font * 1.6)
    marker_r = max(2, round(ev_font * 0.24))
    text_w = col_w - 2 * pad
    bottom = iy1

    regular = _font_weight_svg(FontWeight.REGULAR)
    bold = _font_weight_svg(FontWeight.BOLD)

    columns: list[dict[str, object]] = []
    for i, day in enumerate(_collect(widget, states, days, time_format)):
        cx0 = round(ix0 + i * col_w)
        cx1 = round(ix0 + (i + 1) * col_w)
        col: dict[str, object] = {
            "x": cx0,
            "w": cx1 - cx0,
            "cx": round((cx0 + cx1) / 2, 1),
            "is_today": day.day == today,
            "weekday": _babel_format_date(day.day, "EEE", language),
            "num": day.day.day,
            "wx": None,
            "blocks": [],
            "more": 0,
        }
        y = iy0 + header_h + gap
        entry = forecast.get(day.day)
        if wx_h:
            if entry is not None:
                icon_svg: markupsafe.Markup | str
                try:
                    icon_svg = _weather_svg_filter(
                        str(entry.get("condition", "")), wx_h
                    )
                except (KeyError, FileNotFoundError):
                    icon_svg = ""
                temp = entry.get("temperature")
                temp_label = (
                    f"{round(float(temp))}°"
                    if isinstance(temp, int | float)
                    else ""
                )
                col["wx"] = {
                    "icon_svg": icon_svg,
                    "icon_x": round(col["cx"] - wx_h * 0.95),
                    "icon_y": y,
                    "temp": temp_label,
                    "temp_x": round(col["cx"] + wx_h * 0.1),
                    "temp_y": round(y + wx_h * 0.5 + temp_font * 0.35),
                }
            y += wx_h + gap

        blocks: list[dict[str, object]] = []
        for n, ev in enumerate(day.events):
            h = pill_h if ev.all_day else timed_h
            remaining = len(day.events) - n - 1
            # Keep a line free for "+n" when more events follow.
            reserve = round(ev_font * 1.3) if remaining else 0
            if y + h + reserve > bottom:
                col["more"] = len(day.events) - n
                break
            if ev.all_day:
                blocks.append(
                    {
                        "kind": "pill",
                        "x": cx0 + pad,
                        "y": y,
                        "w": cx1 - cx0 - 2 * pad,
                        "h": pill_h,
                        "text": _fit_width_filter(
                            ev.summary, text_w - pad, ev_font, "bold"
                        ),
                        "text_y": round(y + pill_h * 0.5 + ev_font * 0.36),
                    }
                )
            else:
                line1 = round(y + ev_font * 0.95)
                blocks.append(
                    {
                        "kind": "timed",
                        "marker": ev.marker,
                        "mx": cx0 + pad + marker_r,
                        "my": round(line1 - ev_font * 0.33),
                        "time": ev.time_label,
                        "time_x": cx0 + pad + 2 * marker_r + gap,
                        "time_y": line1,
                        "text": _fit_width_filter(
                            ev.summary, text_w, ev_font, "normal"
                        ),
                        "text_x": cx0 + pad,
                        "text_y": round(line1 + ev_font * 1.2),
                    }
                )
            y += h + gap
        col["blocks"] = blocks
        col["more_y"] = bottom - max(2, round(ev_font * 0.25))
        columns.append(col)

    return {
        **base,
        "has_days": True,
        "title": title,
        "title_font_sz": title_font_sz,
        "title_weight": title_weight,
        "content_y": content_y,
        "body_y": iy0,
        "header_h": header_h,
        "bottom": bottom,
        "columns": columns,
        "weekday_font": weekday_font,
        "num_font": num_font,
        "temp_font": temp_font,
        "ev_font": ev_font,
        "marker_r": marker_r,
        "today_radius": max(2, round(header_h * 0.12)),
        "card_style": card_style,
        "card_h": svg_h - content_y,
        "radius": max(4, round(header_h * 0.3)),
        "border": max(1, round(header_h / 24)),
        "bar_w": bar_w,
        "regular": regular,
        "bold": bold,
        "line_color": _snap_gray(COLOR_LIGHT_GRAY, display_levels),
    }
