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

"""Authenticated layout API and public image HTTP views."""

from __future__ import annotations

import json
import logging
from typing import Any, cast

import yaml
from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .battery import build_entity_state, resolve_battery_level
from .const import (
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    MAX_WIDGETS,
    WidgetType,
    default_list_row_height,
    resolve_device_preset,
)
from .data import get_loaded_entry
from .theme import style_from_options, validate_style

_LOGGER = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 256 * 1024
"""Largest YAML text accepted by the import endpoint."""

# Field values may be any JSON type, including nested objects
# (e.g. the entity widget's per-role "fonts" overrides).
_ALLOWED_FIELD_TYPES = (str, int, float, bool, list, dict, type(None))


def validate_widgets(body: object) -> list[dict[str, Any]]:
    """Check a widget list before it is stored.

    Args:
        body: Decoded JSON or YAML.

    Returns:
        The widget list, unchanged.

    Raises:
        ValueError: When the list, a widget or a field is invalid.
    """
    if not isinstance(body, list):
        raise ValueError("Body must be a list")
    if len(body) > MAX_WIDGETS:
        raise ValueError("Too many widgets")
    valid_types = {t.value for t in WidgetType}
    for item in cast("list[object]", body):
        if not isinstance(item, dict):
            raise ValueError("Each widget must be an object")
        widget = cast("dict[str, object]", item)
        if widget.get("type") not in valid_types:
            raise ValueError(f"Invalid widget type: {widget.get('type')}")
        for key, val in widget.items():
            if key != "type" and not isinstance(val, _ALLOWED_FIELD_TYPES):
                raise ValueError(f"Invalid value type for field '{key}'")
    return cast("list[dict[str, Any]]", body)


def parse_layout_yaml(text: object) -> dict[str, Any]:
    """Parse an exported layout (``widgets`` and/or ``style``).

    Args:
        text: YAML text as produced by the card's export.

    Returns:
        A dict with the validated ``widgets`` list and/or the
        ``style`` option update, for the keys present in the text.

    Raises:
        ValueError: When the text is not valid YAML or holds invalid
            widgets or style values.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("No YAML given")
    if len(text.encode()) > MAX_IMPORT_BYTES:
        raise ValueError("YAML too large")
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as err:
        raise ValueError(f"Invalid YAML: {err}") from None
    if not isinstance(doc, dict) or not ({"widgets", "style"} & doc.keys()):
        raise ValueError("YAML must contain 'widgets' and/or 'style'")
    unknown = set(doc) - {"widgets", "style"}
    if unknown:
        raise ValueError(
            f"Unknown top-level keys: {', '.join(sorted(unknown))}"
        )
    try:
        # Dates and other YAML-only types cannot be stored as JSON.
        doc = json.loads(json.dumps(doc))
    except (TypeError, ValueError):
        raise ValueError(
            "YAML contains values that are not plain text, numbers,"
            " lists or objects (quote dates and times)"
        ) from None
    result: dict[str, Any] = {}
    if "widgets" in doc:
        result["widgets"] = validate_widgets(doc["widgets"])
    if "style" in doc:
        result["style"] = validate_style(doc["style"])
    return result


class EinkLayoutView(HomeAssistantView):
    """Authenticated API view to read and write the widget layout."""

    url = "/api/eink_dashboard/{entry_id}/layout"
    name = "api:eink_dashboard:layout"
    requires_auth = True

    async def get(self, request: web.Request, entry_id: str) -> web.Response:
        """Return the current widget list and display config as JSON."""
        hass = request.app["hass"]
        entry = get_loaded_entry(hass, entry_id)
        if entry is None:
            raise web.HTTPNotFound()

        widgets = entry.runtime_data.widgets
        width = entry.options.get("width", DEFAULT_WIDTH)
        height = entry.options.get("height", DEFAULT_HEIGHT)

        device_model = entry.options.get("device_model", "custom")
        preset = resolve_device_preset(entry.options)

        battery_entity_id = entry.options.get("battery_entity_id")
        states: dict = {}
        if battery_entity_id:
            entity_state = build_entity_state(hass, battery_entity_id)
            if entity_state is not None:
                states[battery_entity_id] = entity_state
        device_battery_level, _ = resolve_battery_level(
            battery_entity_id,
            states,
            entry.runtime_data.battery_sensor,
        )

        return web.json_response(
            {
                "widgets": widgets,
                "display": {
                    "width": width,
                    "height": height,
                    "display_levels": preset.display_levels,
                    "row_height": default_list_row_height(entry.options),
                    "style": style_from_options(entry.options),
                },
                "device": {
                    "name": entry.title,
                    "model": device_model,
                    "model_label": preset.label,
                    "orientation": entry.options.get(
                        "orientation", "portrait"
                    ),
                    "area_id": entry.options.get("area_id"),
                    "has_webhooks": bool(
                        entry.options.get("webhook_urls", [])
                    ),
                    "device_battery_level": device_battery_level,
                },
            }
        )

    async def post(self, request: web.Request, entry_id: str) -> web.Response:
        """Validate and persist a new widget list, then trigger a refresh."""
        hass = request.app["hass"]
        entry = get_loaded_entry(hass, entry_id)
        if entry is None:
            raise web.HTTPNotFound()

        try:
            body = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="Invalid JSON") from None

        try:
            validate_widgets(body)
        except ValueError as err:
            raise web.HTTPBadRequest(text=str(err)) from None

        data = entry.runtime_data
        await data.store.async_save(body)
        data.widgets = body
        if data.entity is None:
            raise web.HTTPServiceUnavailable()
        await data.entity.async_request_refresh(body)

        return web.json_response({"status": "ok"})


class EinkStyleView(HomeAssistantView):
    """Authenticated API view to update the display theme and grid."""

    url = "/api/eink_dashboard/{entry_id}/style"
    name = "api:eink_dashboard:style"
    requires_auth = True

    async def post(self, request: web.Request, entry_id: str) -> web.Response:
        """Merge a validated style update into the entry options.

        The body may hold ``theme_preset``, the ``theme_*`` token
        overrides and ``layout_grid``; see ``theme.validate_style``.
        The image is re-rendered with the new theme.
        """
        hass = request.app["hass"]
        entry = get_loaded_entry(hass, entry_id)
        if entry is None:
            raise web.HTTPNotFound()

        try:
            body = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="Invalid JSON") from None
        try:
            update = validate_style(body)
        except ValueError as err:
            raise web.HTTPBadRequest(text=str(err)) from None

        hass.config_entries.async_update_entry(
            entry, options={**entry.options, **update}
        )
        data = entry.runtime_data
        if data.entity is not None:
            await data.entity.async_request_refresh(data.widgets)
        return web.json_response(
            {"status": "ok", "style": style_from_options(entry.options)}
        )


class EinkImportView(HomeAssistantView):
    """Authenticated API view to import a layout exported as YAML."""

    url = "/api/eink_dashboard/{entry_id}/import"
    name = "api:eink_dashboard:import"
    requires_auth = True

    async def post(self, request: web.Request, entry_id: str) -> web.Response:
        """Replace widgets and/or style from ``{"yaml": "..."}``.

        Everything is validated before anything is stored; the image
        is re-rendered once afterwards.
        """
        hass = request.app["hass"]
        entry = get_loaded_entry(hass, entry_id)
        if entry is None:
            raise web.HTTPNotFound()

        try:
            body = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="Invalid JSON") from None
        if not isinstance(body, dict):
            raise web.HTTPBadRequest(text="Body must be an object")
        try:
            parsed = parse_layout_yaml(body.get("yaml"))
        except ValueError as err:
            raise web.HTTPBadRequest(text=str(err)) from None

        data = entry.runtime_data
        if "widgets" in parsed:
            await data.store.async_save(parsed["widgets"])
            data.widgets = parsed["widgets"]
        if "style" in parsed:
            hass.config_entries.async_update_entry(
                entry, options={**entry.options, **parsed["style"]}
            )
        if data.entity is not None:
            await data.entity.async_request_refresh(data.widgets)
        return web.json_response(
            {
                "status": "ok",
                "widgets": data.widgets,
                "style": style_from_options(entry.options),
            }
        )


class EinkPublicImageView(HomeAssistantView):
    """Unauthenticated view serving the rendered PNG with ETag/304 support."""

    url = "/api/eink_dashboard/{entry_id}/image.png"
    name = "api:eink_dashboard:image"
    requires_auth = False

    async def get(self, request: web.Request, entry_id: str) -> web.Response:
        """Serve the latest rendered PNG, honouring If-None-Match."""
        hass = request.app["hass"]
        entry = get_loaded_entry(hass, entry_id)
        if entry is None:
            raise web.HTTPNotFound()

        entity = entry.runtime_data.entity
        if entity is None:
            raise web.HTTPServiceUnavailable()
        image_bytes = await entity.async_image()
        if image_bytes is None:
            raise web.HTTPServiceUnavailable()

        # Battery arrives on every poll, even when returning 304.
        battery_str = request.query.get("batteryLevel")
        if battery_str is not None:
            try:
                level = max(0, min(100, int(float(battery_str))))
            except (ValueError, TypeError):
                level = None
            if level is not None:
                sensor = entry.runtime_data.battery_sensor
                if sensor is not None:
                    is_charging = request.query.get("isCharging") == "1"
                    sensor.update_battery(level, is_charging)
                    _LOGGER.info(
                        "E-Ink device request: battery=%d%%, charging=%s",
                        level,
                        is_charging,
                    )

        etag = entity.etag

        if_none_match = request.headers.get("If-None-Match")
        if (
            etag is not None
            and if_none_match is not None
            and if_none_match in ("*", etag)
        ):
            _LOGGER.info("ETag hit (%s), returning 304", etag)
            resp = web.Response(status=304)
            resp.headers["ETag"] = etag
            resp.headers["Cache-Control"] = "no-cache"
            return resp

        _LOGGER.info(
            "Serving image: %d bytes, etag=%s", len(image_bytes), etag
        )
        response = web.Response(
            body=image_bytes,
            content_type="image/png",
        )
        response.headers["Cache-Control"] = "no-cache"
        if etag is not None:
            response.headers["ETag"] = etag
        return response
