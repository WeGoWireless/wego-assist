"""WeGo Assist integration."""

import logging
import time

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api_client import entry_settings, request_json, select_model

from .const import (
    CONF_AI_TIMEOUT,
    CONF_LM_STUDIO_URL,
    DEFAULT_AI_TIMEOUT,
    DEFAULT_LM_STUDIO_URL,
    DOMAIN,
)
from .coordinator import WeGoAssistCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.CONVERSATION,
]

SERVICE_TEST_PROMPT = "test_prompt"
ATTR_PROMPT = "prompt"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Set up WeGo Assist from a config entry."""

    coordinator = WeGoAssistCoordinator(hass, entry)

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(
        entry,
        PLATFORMS,
    )

    async def async_test_prompt(call: ServiceCall) -> None:
        """Send a test prompt to LM Studio."""

        prompt = call.data[ATTR_PROMPT]

        settings = entry_settings(entry)
        base_url = settings.get(
            CONF_LM_STUDIO_URL,
            DEFAULT_LM_STUDIO_URL,
        ).rstrip("/")

        models = (
            coordinator.data.get("models", [])
            if coordinator.data
            else []
        )

        if not models:
            _LOGGER.error(
                "WeGo Assist test prompt failed: "
                "AI server returned no models"
            )
            return

        model = select_model(settings, models)
        if not model:
            _LOGGER.error("WeGo Assist selected model is unavailable")
            return

        url = f"{base_url}/chat/completions"

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            "stream": False,
        }

        start = time.monotonic()

        try:
            ai_timeout = settings.get(
                CONF_AI_TIMEOUT,
                DEFAULT_AI_TIMEOUT,
            )
            result = await request_json(
                async_get_clientsession(hass), "POST", url, settings, ai_timeout, payload)

            elapsed_ms = round(
                (time.monotonic() - start) * 1000
            )

            answer = result["choices"][0]["message"]["content"]

            _LOGGER.warning(
                "WeGo Assist AI response "
                "(model=%s, %d ms): %s",
                model,
                elapsed_ms,
                answer,
            )

        except Exception:
            _LOGGER.warning("WeGo Assist test prompt failed")

    if not hass.services.has_service(
        DOMAIN,
        SERVICE_TEST_PROMPT,
    ):
        hass.services.async_register(
            DOMAIN,
            SERVICE_TEST_PROMPT,
            async_test_prompt,
            schema=vol.Schema(
                {
                    vol.Required(ATTR_PROMPT): str,
                }
            ),
        )

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass, entry):
    """Refresh model discovery and conversation after configuration changes."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Unload WeGo Assist config entry."""

    unload_ok = await hass.config_entries.async_unload_platforms(
        entry,
        PLATFORMS,
    )

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)

        if not hass.data[DOMAIN]:
            hass.services.async_remove(
                DOMAIN,
                SERVICE_TEST_PROMPT,
            )

    return unload_ok
