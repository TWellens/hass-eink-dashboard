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

"""Calendar widget context builder."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from ..const import (
    COLOR_BLACK,
    COLOR_GRAY,
    DEFAULT_CARD_STYLE,
    DEFAULT_ROW_H,
    PADDING,
    DisplayConfig,
    FontWeight,
    color_to_hex,
)
from ..svg_render import _mdi_svg_filter
from ._helpers import (
    CardRow,
    _auto_row_height,
    _card_insets,
    _color_context,
    _divider_stroke_width,
    _icon_stroke_width,
    _max_row_height,
    _metrics_context,
    _row_context,
    _title_layout,
    _widget_dim,
)

if TYPE_CHECKING:
    from ..widget_config import CalendarWidget

HEADER_RATIO = 0.6
"""Height of an agenda day header relative to an event row."""


def _build_calendar_context(
    widget: CalendarWidget,
    config: DisplayConfig,
) -> dict[str, object]:
    """Build Jinja2 template context for the calendar widget.

    Renders upcoming calendar events as a list of card rows.
    Rows never grow beyond ``row_height``; extra widget height
    is left blank below them.
    Events are sourced from
    ``states[entity_id]["attributes"]["events"]``, which is
    injected by ``_fetch_calendar_events()`` before rendering.

    Icon urgency rules:

    - Happening now: black-filled circle.
    - Today (not now): gray-filled circle.
    - Future: outlined circle (white fill, black stroke).

    The date/time value text is always black regardless of
    urgency; the event summary name is always gray. Urgency is
    conveyed by the icon fill/outline alone.

    Args:
        widget: Widget config dict.  Recognised keys:
            ``entity`` (calendar entity ID),
            ``max_events`` (int, default 5),
            ``title`` (optional header string),
            ``fonts`` (per-role font overrides — a mapping of role
            name to ``{"size": int, "weight": str}``; roles are
            ``"title"``, ``"primary"`` (event summary),
            ``"secondary"``, and ``"value"`` (date/time).  An
            omitted ``size`` keeps the widget's derived size scaled
            by the display-level ``font_scale``; an explicit
            ``size`` is absolute.  An omitted ``weight`` keeps the
            role's default: title ``"regular"``, primary
            ``"medium"``, secondary ``"regular"``, value
            ``"regular"``),
            ``row_height`` (maximum row height in px; default
            ``config["row_height"]``, scaled to the display's pixel
            density; also the per-row size when ``h`` is omitted),
            ``hide_icon`` (omit the icon circles; text starts at
            the left padding; default ``False``),
            ``group_by_day`` (agenda layout: a header such as
            "Tomorrow, Jun 12" above each day's events, whose
            value column then shows only the time or "All day";
            ``max_events`` still counts events only; default
            ``False``),
            ``show_free_today`` (agenda layout only: when nothing
            is scheduled today, add a "Today" header with a "No
            events" row, also for an empty calendar; default
            ``False``),
            ``divider_width`` (fixed divider stroke in px; ``0``
            hides dividers; default 1),
            ``card_style`` (``"border"``, ``"left_bar"``,
            or ``"none"``), ``x``, ``w``, ``h``.
        config: Display config with ``states``,
            ``display_levels``, ``time_format``, and ``language``.

    Returns:
        Template context dict consumed by
        ``calendar.svg.j2``.  Returns
        ``{"w": …, "h": …, "has_rows": False}`` when the
        entity is absent, events list is empty, or no events
        remain after capping at ``max_events``.
    """
    from ..render import (
        _agenda_phrases,
        _calendar_day_header,
        _compute_metrics,
        _font_weight_svg,
        _format_calendar_label,
        _format_hm,
        _get_today,
        _is_event_now,
        _parse_calendar_dt,
        resolve_font,
    )

    x = widget.get("x", PADDING)
    svg_w = _widget_dim(widget, "w", config["width"] - x)

    entity_id: str = widget.get("entity", "")
    max_events: int = int(widget.get("max_events", 5))
    card_style = widget.get("card_style", DEFAULT_CARD_STYLE)
    title: str = widget.get("title", "")
    hide_icon: bool = bool(widget.get("hide_icon", False))
    max_row_h = _max_row_height(widget, config)
    time_format: str = config.get("time_format", "24")
    language: str = config.get("language", "en")
    font_scale: float = config.get("font_scale", 1.0)
    states = config.get("states", {})
    display_levels = config.get("display_levels", 16)
    group_by_day = bool(widget.get("group_by_day", False))
    show_free_today = group_by_day and bool(
        widget.get("show_free_today", False)
    )

    empty_ctx: dict[str, object] = {
        "w": svg_w,
        "h": _widget_dim(widget, "h", DEFAULT_ROW_H),
        "has_rows": False,
        **_color_context(),
    }

    if not entity_id:
        return empty_ctx

    entity_state = states.get(entity_id)
    if entity_state is None:
        return empty_ctx

    attrs = entity_state.get("attributes", {})
    raw_events: list[dict[str, object]] = attrs.get("events", [])

    if not raw_events and not show_free_today:
        return empty_ctx

    # HA's calendar.get_events response is not guaranteed to be
    # chronological — some integrations return recurring instances
    # grouped separately from one-off events.  Sort by start
    # timestamp string (ISO 8601 sorts lexicographically) so the
    # earliest appointment is always shown first.
    sorted_events = sorted(raw_events, key=lambda e: str(e.get("start", "")))
    visible = list(sorted_events[:max_events])
    if not visible and not show_free_today:
        return empty_ctx

    today = _get_today()
    now = datetime.now()

    # Agenda layout: a header per day, then that day's events.  Each
    # plan entry is a day (header), an event dict, or None (the
    # "No events" placeholder); headers take HEADER_RATIO of a row.
    plan: list[date | dict[str, object] | None] = []
    if group_by_day:
        days: dict[date, list[dict[str, object]]] = {}
        for event in visible:
            day, _ = _parse_calendar_dt(str(event.get("start", "")))
            days.setdefault(day, []).append(event)
        if show_free_today and today not in days:
            plan += [today, None]
        for day, day_events in days.items():
            plan.append(day)
            plan += day_events
    else:
        plan = list(visible)

    num_headers = sum(1 for item in plan if isinstance(item, date))
    num_rows = len(plan) - num_headers
    row_units = num_rows + HEADER_RATIO * num_headers
    svg_h = _widget_dim(
        widget,
        "h",
        _auto_row_height(
            title,
            num_rows,
            max_row_h,
            content_target=round(max_row_h * row_units),
        ),
    )
    title_font_sz, content_y, content_h = _title_layout(title, svg_h)
    if title:
        title_font_sz, title_weight = resolve_font(
            widget,
            "title",
            title_font_sz,
            FontWeight.REGULAR,
            scale=font_scale,
        )
        # _title_layout reserves a band sized for the *default*
        # title size (advance = 1.4 × font size).  Re-derive it from
        # the resolved size with the same ratio, so an enlarged
        # title keeps its clearance from the card content instead of
        # overlapping the first row.
        content_y = round(title_font_sz * 1.4)
        content_h = svg_h - content_y
    else:
        title_weight = FontWeight.REGULAR
    row_h = max(1, min(max_row_h, int(content_h / row_units)))
    header_h = round(row_h * HEADER_RATIO)
    # The card frame wraps the rows only, not any unused space below.
    content_h = row_h * num_rows + header_h * num_headers

    m = _compute_metrics(row_h)
    icon_stroke_w = _icon_stroke_width(m.border, display_levels)
    divider_stroke_w = _divider_stroke_width(widget)
    # SVG strokes are centred on the path; shift odd widths by half a
    # pixel so the line covers whole pixel rows instead of blurring
    # across two.
    divider_y_off = (divider_stroke_w % 2) / 2
    x_off, r_inset, bar_width = _card_insets(m, card_style, display_levels)
    lpad = m.padding if x_off == 0 else 0
    rpad = m.padding if r_inset == 0 else 0

    # Row text roles resolve through the shared API so the widget's
    # ``fonts`` overrides and the display-level ``font_scale`` apply.
    # The value falls back to the secondary size, matching card_row's
    # own default.
    primary_font_sz, primary_weight = resolve_font(
        widget,
        "primary",
        m.font_primary,
        FontWeight.MEDIUM,
        scale=font_scale,
    )
    secondary_font_sz, secondary_weight = resolve_font(
        widget,
        "secondary",
        m.font_secondary,
        FontWeight.REGULAR,
        scale=font_scale,
    )
    value_font_sz, value_weight = resolve_font(
        widget,
        "value",
        m.font_secondary,
        FontWeight.REGULAR,
        scale=font_scale,
    )

    # Build the calendar icon once; all rows share the same glyph.
    icon_svg = _mdi_svg_filter("calendar", m.icon_inner)

    all_day_phrase, no_events_phrase = _agenda_phrases(language)
    header_font_sz = secondary_font_sz
    rows: list[dict[str, object]] = []
    y = content_y
    for event in plan:
        if isinstance(event, date):
            rows.append(
                {
                    "kind": "header",
                    "y": y,
                    "text": _calendar_day_header(event, today, language),
                }
            )
            y += header_h
            continue
        if event is None:
            rows.append({"kind": "free", "y": y, "text": no_events_phrase})
            y += row_h
            continue

        start = str(event.get("start", ""))
        end = str(event.get("end", ""))
        summary = str(event.get("summary", ""))
        all_day = bool(event.get("all_day", False))

        if group_by_day:
            _, hm = _parse_calendar_dt(start)
            label = (
                all_day_phrase
                if all_day or hm is None
                else _format_hm(hm, time_format)
            )
        else:
            label = _format_calendar_label(
                start, all_day, today, time_format, language
            )
        is_now = _is_event_now(start, end, now)
        start_date, _ = _parse_calendar_dt(start)
        is_today = start_date == today

        if is_now:
            icon_fill = color_to_hex(COLOR_BLACK)
            use_outline = False
        else:
            icon_fill = color_to_hex(COLOR_GRAY)
            use_outline = not is_today
        value_fill = color_to_hex(COLOR_BLACK)

        rows.append(
            {
                "kind": "event",
                **_row_context(
                    CardRow(
                        y=y,
                        primary=summary,
                        value=label,
                        icon_svg=icon_svg,
                        icon_outline=use_outline,
                        icon_fill=icon_fill,
                        secondary_fill=color_to_hex(COLOR_GRAY),
                        value_fill=value_fill,
                    )
                ),
            }
        )
        y += row_h

    return {
        "w": svg_w,
        "h": svg_h,
        "has_rows": True,
        "title": title,
        "title_font_sz": title_font_sz,
        "title_weight": _font_weight_svg(title_weight),
        "content_y": content_y,
        "content_h": content_h,
        "card_style": card_style,
        "bar_width": bar_width,
        **_metrics_context(m),
        **_color_context(),
        "row_h": row_h,
        "rows": rows,
        "primary_font_sz": primary_font_sz,
        "primary_weight": _font_weight_svg(primary_weight),
        "secondary_font_sz": secondary_font_sz,
        "secondary_weight": _font_weight_svg(secondary_weight),
        "value_font_sz": value_font_sz,
        "value_weight": _font_weight_svg(value_weight),
        "x_off": x_off,
        "r_inset": r_inset,
        "lpad": lpad,
        "rpad": rpad,
        "icon_stroke_w": icon_stroke_w,
        "divider_stroke_w": divider_stroke_w,
        "divider_y_off": divider_y_off,
        "hide_icon": hide_icon,
        "group_by_day": group_by_day,
        "header_h": header_h,
        "header_font_sz": header_font_sz,
        "header_weight": _font_weight_svg(FontWeight.BOLD),
    }
