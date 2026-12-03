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

"""Weather today widget context builder.

A hero view of today's weather: a large condition icon with the
current temperature, today's high, low and precipitation beside it,
a row of labelled readings (humidity, pressure, wind, clouds) and,
when there is room, a strip of the coming hours.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

from ..const import DEFAULT_CARD_STYLE, DisplayConfig, FontWeight
from ..svg_render import _text_width_filter, _weather_svg_filter
from ..theme import FRAMED_CARD_STYLES, SHADOW_OFFSET
from ._helpers import _color_context, _fmt, _resolve_tz, _widget_dim
from .weather import _precip_text
from .week_calendar import _title_band

if TYPE_CHECKING:
    from ..widget_config import WeatherTodayWidget, WeekCalendarWidget

DEFAULT_H = 300
"""Widget height in pixels when ``h`` is omitted."""

MAX_HOURS = 12
"""Most hours shown in the hourly strip."""

# (today, now, humidity, pressure, wind, clouds) per language.
_PHRASES: dict[str, tuple[str, str, str, str, str, str]] = {
    "en": ("Today", "Now", "Humidity", "Pressure", "Wind", "Clouds"),
    "de": ("Heute", "Jetzt", "Feuchte", "Druck", "Wind", "Wolken"),
    "fr": ("Aujourd'hui", "Maint.", "Humidité", "Pression", "Vent", "Nuages"),
    "es": ("Hoy", "Ahora", "Humedad", "Presión", "Viento", "Nubes"),
    "it": ("Oggi", "Ora", "Umidità", "Pressione", "Vento", "Nuvole"),
    "nl": ("Vandaag", "Nu", "Vocht", "Druk", "Wind", "Wolken"),
    "pt": ("Hoje", "Agora", "Humidade", "Pressão", "Vento", "Nuvens"),
    "da": ("I dag", "Nu", "Fugt", "Tryk", "Vind", "Skyer"),
    "sv": ("Idag", "Nu", "Fukt", "Tryck", "Vind", "Moln"),
    "nb": ("I dag", "Nå", "Fukt", "Trykk", "Vind", "Skyer"),
}


def _phrases(language: str) -> tuple[str, str, str, str, str, str]:
    """Return the localized labels for *language*, English fallback.

    Args:
        language: BCP 47 language code such as ``"de"`` or ``"en-GB"``.

    Returns:
        ``(today, now, humidity, pressure, wind, clouds)``.
    """
    base = (language or "en").split("-")[0].split("_")[0].lower()
    return _PHRASES.get(base, _PHRASES["en"])


def _now(config: DisplayConfig) -> datetime:
    """Return the current local wall-clock time as a naive datetime.

    Isolated so tests can patch the clock.

    Args:
        config: Display config; ``time_zone`` selects the zone.

    Returns:
        Naive ``datetime`` in HA's configured time zone.
    """
    return datetime.now(_resolve_tz(config)).replace(tzinfo=None)


def _local(raw: object, config: DisplayConfig) -> datetime | None:
    """Parse a forecast timestamp into naive local time.

    Args:
        raw: ISO 8601 timestamp, usually with an offset.
        config: Display config; ``time_zone`` selects the zone.

    Returns:
        The local wall-clock time, or ``None`` when unparsable.
    """
    try:
        parsed = datetime.fromisoformat(str(raw))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(_resolve_tz(config))
    return parsed.replace(tzinfo=None)


def _icon(condition: object, size: int) -> str:
    """Return the inline weather icon, or ``""`` for unknown states.

    Args:
        condition: HA weather condition string.
        size: Icon edge in px.

    Returns:
        SVG markup for the icon.
    """
    try:
        return _weather_svg_filter(str(condition or ""), size)
    except (KeyError, FileNotFoundError):
        return ""


def _stat_items(
    attrs: dict[str, Any],
    labels: tuple[str, str, str, str],
    config: DisplayConfig,
) -> list[tuple[str, str]]:
    """Return the available ``(label, value)`` readings.

    Args:
        attrs: Weather entity attributes.
        labels: Localized humidity, pressure, wind and clouds labels.
        config: Display config, for locale number formatting.

    Returns:
        Readings in display order; missing ones are left out.
    """
    items: list[tuple[str, str]] = []
    specs = (
        ("humidity", "%", labels[0]),
        ("pressure", attrs.get("pressure_unit", "hPa"), labels[1]),
        ("wind_speed", attrs.get("wind_speed_unit", "km/h"), labels[2]),
        ("cloud_coverage", "%", labels[3]),
    )
    for key, unit, label in specs:
        value = attrs.get(key)
        if not isinstance(value, int | float):
            continue
        items.append((label, f"{_fmt(str(round(value)), config)}{unit}"))
    return items


def _build_weather_today_context(
    widget: WeatherTodayWidget,
    config: DisplayConfig,
) -> dict[str, object]:
    """Build the Jinja2 context for the weather today widget.

    Reads the weather entity's current attributes, today's entry of
    the daily forecast (``attributes["forecast"]``) and the hourly
    forecast (``attributes["forecast_hourly"]``), both injected by
    ``_fetch_forecasts()``.  Sizes derive from the widget box, so the
    same widget works as a compact card or a large hero.

    Args:
        widget: Widget config.  Recognised keys: ``entity`` (weather
            entity), ``title`` (header; omitted = "Today · <date>",
            ``""`` hides it), ``show_hourly`` (default ``True``),
            ``card_style``, ``x``, ``y``, ``w``, ``h``.
        config: Display config with ``states``, ``language``,
            ``number_format``, ``font_scale`` and ``time_zone``.

    Returns:
        Template context consumed by ``weather_today.svg.j2``;
        ``has_state: False`` when the entity is unknown.
    """
    from ..render import _babel_format_skeleton, _fmt_temp, _font_weight_svg

    x = widget.get("x", 0)
    svg_w = _widget_dim(widget, "w", config["width"] - x)
    svg_h = _widget_dim(widget, "h", DEFAULT_H)
    states = config.get("states", {})
    state = states.get(widget.get("entity", ""))
    if state is None:
        return {"w": svg_w, "h": svg_h, "has_state": False, **_color_context()}

    attrs: dict[str, Any] = state.get("attributes") or {}
    language: str = config.get("language", "en")
    number_format: str = config.get("number_format", "language")
    font_scale: float = config.get("font_scale", 1.0)
    card_style = str(widget.get("card_style", DEFAULT_CARD_STYLE))
    today_w, now_w, *stat_labels = _phrases(language)
    now = _now(config)

    raw_title = widget.get("title")
    title = (
        f"{today_w} · "
        f"{_babel_format_skeleton(now.date(), 'MMMEd', 'MMMEd', language)}"
        if raw_title is None
        else str(raw_title)
    )
    title_font_sz, title_weight, content_y, content_h = _title_band(
        cast("WeekCalendarWidget", widget), title, svg_h, font_scale
    )
    # The shared title band grows with the widget height; a hero
    # widget is tall, so cap the title to the body text scale.
    if title and "title" not in (widget.get("fonts") or {}):
        cap = max(10, round(min(svg_w / 20, svg_h / 12) * font_scale))
        if title_font_sz > cap:
            title_font_sz = cap
            content_y = round(cap * 1.4)
            content_h = svg_h - content_y

    fs = max(10, round(min(svg_w / 22, content_h / 14) * font_scale))
    pad = round(fs * 0.6)
    framed = card_style in FRAMED_CARD_STYLES
    bar_w = max(3, round(fs * 0.25)) if card_style == "left_bar" else 0
    ix0 = (pad if framed else 0) + (bar_w + pad if bar_w else 0)
    ix1 = svg_w - (pad if framed else 0)
    if card_style == "shadow":
        ix1 -= SHADOW_OFFSET
    iy0 = content_y + (pad if framed else 0)
    iy1 = svg_h - (pad if framed else 0)
    if card_style == "shadow":
        iy1 -= SHADOW_OFFSET
    inner_w = max(1, ix1 - ix0)
    inner_h = max(1, iy1 - iy0)

    bold = _font_weight_svg(FontWeight.BOLD)
    regular = _font_weight_svg(FontWeight.REGULAR)

    # ── Hero: icon, temperature, today's high/low/precipitation ──
    today_fc: dict[str, Any] | None = None
    for entry in attrs.get("forecast") or []:
        if not isinstance(entry, dict):
            continue
        when = _local(entry.get("datetime"), config)
        if when is not None and when.date() == now.date():
            today_fc = entry
            break

    icon_sz = round(min(inner_h * 0.32, fs * 3.4, inner_w * 0.24))
    side_font = max(9, round(min(icon_sz * 0.3, fs)))
    side: list[dict[str, object]] = []
    if today_fc is not None:
        hi, lo = today_fc.get("temperature"), today_fc.get("templow")
        if hi is not None:
            side.append(
                {
                    "text": f"↑ {_fmt_temp(hi, number_format, language)}°",
                    "fill": "ink",
                }
            )
        if lo is not None:
            side.append(
                {
                    "text": f"↓ {_fmt_temp(lo, number_format, language)}°",
                    "fill": "sec",
                }
            )
        precip = _precip_text(
            today_fc,
            str(attrs.get("precipitation_unit", "mm")),
            config,
            show_zero_amount=True,
        )
        if precip:
            side.append({"text": precip, "fill": "sec"})
    side_w = max(
        (_text_width_filter(str(s["text"]), side_font, "bold") for s in side),
        default=0,
    )
    for i, s in enumerate(side):
        s["y"] = round(iy0 + side_font * (1 + 1.3 * i))

    temp_text = (
        f"{_fmt_temp(attrs.get('temperature', '--'), number_format, language)}"
        f"{attrs.get('temperature_unit', '°C')}"
    )
    temp_room = (
        inner_w - icon_sz - fs * 0.4 - (side_w + fs * 0.5 if side else 0)
    )
    temp_font = max(
        10,
        round(
            min(
                icon_sz * 0.85,
                fs * 2.8,
                temp_room / max(1, len(temp_text) * 0.58),
            )
        ),
    )
    hero_h = max(icon_sz, round(side_font * (1 + 1.3 * len(side))))
    hero = {
        "icon_svg": _icon(state.get("state"), icon_sz),
        "icon_x": ix0,
        "icon_y": iy0,
        "temp": temp_text,
        "temp_x": round(ix0 + icon_sz + fs * 0.4),
        "temp_y": round(iy0 + icon_sz / 2 + temp_font * 0.36),
        "side_x": ix1,
    }

    # ── Readings row ─────────────────────────────────────────────
    y = iy0 + hero_h + round(fs * 0.5)
    items = _stat_items(
        attrs, cast("tuple[str, str, str, str]", tuple(stat_labels)), config
    )
    stats: list[dict[str, object]] = []
    stat_label_font = max(9, round(fs * 0.55))
    stat_value_font = 0
    if items:
        col_w = inner_w / len(items)
        longest = max(len(v) for _, v in items)
        stat_value_font = max(
            9, round(min(fs * 0.8, col_w / max(1, longest * 0.62)))
        )
        if y + stat_label_font + stat_value_font * 1.3 <= iy1:
            for i, (label, value) in enumerate(items):
                stats.append(
                    {
                        "x": round(ix0 + col_w * i),
                        "label": label,
                        "label_y": round(y + stat_label_font),
                        "value": value,
                        "value_y": round(
                            y + stat_label_font + stat_value_font * 1.2
                        ),
                    }
                )
            y += round(stat_label_font + stat_value_font * 1.2 + fs * 0.5)

    # ── Hourly strip ─────────────────────────────────────────────
    hours: list[dict[str, object]] = []
    rule_y = 0
    temp_base_y = 0
    hour_font = max(9, round(fs * 0.55))
    htemp_font = max(9, round(fs * 0.65))
    remaining = iy1 - y
    # Fixed parts of an hour column: gap, label, icon gap, temperature.
    fixed_h = fs * 0.3 + hour_font * 1.35 + htemp_font * 1.05 + fs * 0.35
    ics = round(min(fs * 2.4, remaining - fixed_h))
    if widget.get("show_hourly", True) and ics >= fs * 0.7:
        start = now.replace(minute=0, second=0, microsecond=0)
        upcoming: list[tuple[datetime, dict[str, Any]]] = []
        for entry in attrs.get("forecast_hourly") or []:
            if not isinstance(entry, dict):
                continue
            when = _local(entry.get("datetime"), config)
            if when is not None and when >= start:
                upcoming.append((when, entry))
        upcoming.sort(key=lambda pair: pair[0])
        n = min(len(upcoming), MAX_HOURS, max(2, int(inner_w // (fs * 2.6))))
        if n >= 2:
            rule_y = y
            cw = inner_w / n
            ry = y + round(fs * 0.3)
            temp_base_y = round(
                ry + hour_font * 1.35 + ics + htemp_font * 1.05
            )
            for i, (when, entry) in enumerate(upcoming[:n]):
                cx = ix0 + cw * i + cw / 2
                is_now = when == start
                temp = entry.get("temperature")
                hours.append(
                    {
                        "cx": round(cx, 1),
                        "box_x": round(cx - cw / 2 + fs * 0.12),
                        "box_w": round(cw - fs * 0.24),
                        "is_now": is_now,
                        "label": now_w if is_now else f"{when.hour:02d}",
                        "label_y": round(ry + hour_font),
                        "icon_svg": _icon(entry.get("condition"), ics),
                        "icon_x": round(cx - ics / 2),
                        "icon_y": round(ry + hour_font * 1.35),
                        "temp": (
                            f"{_fmt_temp(temp, number_format, language)}°"
                            if temp is not None
                            else ""
                        ),
                        "temp_y": temp_base_y,
                    }
                )
    box_y = rule_y + round(fs * 0.15)
    box_h = (
        max(0, min(iy1, temp_base_y + round(fs * 0.35)) - box_y)
        if hours
        else 0
    )

    return {
        "w": svg_w,
        "h": svg_h,
        "has_state": True,
        **_color_context(),
        "title": title,
        "title_font_sz": title_font_sz,
        "title_weight": title_weight,
        "content_y": content_y,
        "card_style": card_style,
        "card_h": svg_h - content_y,
        "radius": round(fs * 0.5),
        "border": max(1, round(fs / 10)),
        "bar_w": bar_w,
        "hero": hero,
        "side": side,
        "side_font": side_font,
        "temp_font": temp_font,
        "stats": stats,
        "stat_label_font": stat_label_font,
        "stat_value_font": stat_value_font,
        "rule_y": rule_y,
        "ix0": ix0,
        "ix1": ix1,
        "hours": hours,
        "hour_font": hour_font,
        "htemp_font": htemp_font,
        "box_y": box_y,
        "box_h": box_h,
        "bold": bold,
        "regular": regular,
    }
