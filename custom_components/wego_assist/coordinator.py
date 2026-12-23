"""Coordinator for WeGo Assist."""

from __future__ import annotations

from datetime import timedelta
import logging
import time


from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api_client import entry_settings, model_ids, request_json
from .const import (
    CONF_LM_STUDIO_URL,
    CONF_REQUEST_TIMEOUT,
    DEFAULT_LM_STUDIO_URL,
    DEFAULT_REQUEST_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=30)


class WeGoAssistCoordinator(DataUpdateCoordinator):
    """Coordinate local AI server status updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
    ) -> None:
        """Initialize coordinator."""
        self.entry = entry

        # Runtime diagnostics from AI conversations.
        # These contain metadata only, never prompt content.
        self.ai_diagnostics = {
            "last_request_bytes": None,
            "last_turn_bytes": None,
            "tool_data_bytes": None,
            "message_data_bytes": None,
            "system_context_bytes": None,
            "conversation_data_bytes": None,
            "response_time_ms": None,
            "message_count": None,
            "tool_count": None,
            "tool_calls": None,
            "iterations": None,
            "last_tool": None,
        }

        super().__init__(
            hass,
            _LOGGER,
            name="WeGo Assist AI Server",
            update_interval=SCAN_INTERVAL,
        )

    async def _async_update_data(self):
        """Check LM Studio."""

        settings = entry_settings(self.entry)
        base_url = settings.get(CONF_LM_STUDIO_URL, DEFAULT_LM_STUDIO_URL).rstrip("/")
        timeout = settings.get(CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)
        start = time.monotonic()
        try:
            session = async_get_clientsession(self.hass)
            payload = await request_json(session, "GET", base_url + "/models", settings, timeout)
            latency_ms = round((time.monotonic() - start) * 1000)
            models = model_ids(payload)
            # Studio only publishes the loaded model. LM Studio's native API is
            # optional; when unsupported, report loaded status as unknown.
            loaded_models = None
            if any(isinstance(m, dict) and m.get("id") == "wego-local" and m.get("owned_by") == "wego"
                   for m in payload["data"]):
                loaded_models = models
            else:
                root = base_url[:-3] if base_url.endswith("/v1") else base_url
                try:
                    native = await request_json(session, "GET", root + "/api/v1/models", settings, timeout)
                    rows = native.get("models")
                    if isinstance(rows, list):
                        loaded_models = [
                            m["key"] for m in rows
                            if isinstance(m, dict) and m.get("type") == "llm"
                            and m.get("key") and m.get("loaded_instances")
                        ]
                except Exception:
                    _LOGGER.debug("Native loaded-model diagnostics unavailable")
            return {"connected": True, "latency_ms": latency_ms,
                    "models": models, "loaded_models": loaded_models}
        except Exception:
            raise UpdateFailed("Unable to connect to AI server; check address, API key and loaded model") from None
