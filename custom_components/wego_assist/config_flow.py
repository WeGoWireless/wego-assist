"""Connection-first model discovery for WeGo Assist."""

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api_client import APIError, connection_settings, entry_settings, model_ids, request_json
from .const import (
    CONF_AI_TIMEOUT,
    CONF_API_KEY,
    CONF_DEBUG_LOGGING,
    CONF_LM_STUDIO_URL,
    CONF_MODEL,
    CONF_REQUEST_TIMEOUT,
    DEFAULT_AI_TIMEOUT,
    DEFAULT_DEBUG_LOGGING,
    DEFAULT_LM_STUDIO_URL,
    DEFAULT_MODEL,
    DEFAULT_REQUEST_TIMEOUT,
    DOMAIN,
)


class _ConnectionFlow:
    """Shared setup/options forms. Credentials are not prefilled in the UI."""

    async def _connection(self, step_id, previous, user_input):
        errors = {}
        values = {**previous, **(user_input or {})}
        if user_input is not None:
            try:
                pending = connection_settings(previous, user_input)
            except (ValueError, TypeError):
                errors["base"] = "invalid_connection"
            else:
                pending.update({
                    CONF_REQUEST_TIMEOUT: user_input[CONF_REQUEST_TIMEOUT],
                    CONF_AI_TIMEOUT: user_input[CONF_AI_TIMEOUT],
                    CONF_DEBUG_LOGGING: user_input[CONF_DEBUG_LOGGING],
                })
                try:
                    payload = await request_json(
                        async_get_clientsession(self.hass), "GET",
                        pending[CONF_LM_STUDIO_URL] + "/models",
                        pending, pending[CONF_REQUEST_TIMEOUT],
                    )
                    models = model_ids(payload)
                    if models:
                        self._pending = pending
                        self._models = models
                        self._selected = previous.get(CONF_MODEL, DEFAULT_MODEL)
                        return await self.async_step_model()
                    errors["base"] = "no_models"
                except APIError as err:
                    errors["base"] = "invalid_auth" if err.status in (401, 403) else "cannot_connect"

        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({
                vol.Required(CONF_LM_STUDIO_URL, default=values.get(
                    CONF_LM_STUDIO_URL, DEFAULT_LM_STUDIO_URL)): str,
                vol.Optional(CONF_API_KEY, default=""): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
                vol.Optional("clear_api_key", default=False): bool,
                vol.Required(CONF_REQUEST_TIMEOUT, default=values.get(
                    CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)):
                    vol.All(vol.Coerce(int), vol.Range(min=1, max=300)),
                vol.Required(CONF_AI_TIMEOUT, default=values.get(
                    CONF_AI_TIMEOUT, DEFAULT_AI_TIMEOUT)):
                    vol.All(vol.Coerce(int), vol.Range(min=10, max=600)),
                vol.Required(CONF_DEBUG_LOGGING, default=values.get(
                    CONF_DEBUG_LOGGING, DEFAULT_DEBUG_LOGGING)): bool,
            }),
            errors=errors,
        )

    async def async_step_model(self, user_input=None):
        errors = {}
        if user_input is not None:
            selected = user_input.get(CONF_MODEL)
            if selected in self._models:
                return self._finish({**self._pending, CONF_MODEL: selected})
            errors["base"] = "invalid_model"
        selected = self._selected if self._selected in self._models else self._models[0]
        return self.async_show_form(
            step_id="model",
            data_schema=vol.Schema({
                vol.Required(CONF_MODEL, default=selected): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=self._models, mode=selector.SelectSelectorMode.DROPDOWN)),
            }),
            errors=errors,
        )


class WeGoAssistConfigFlow(_ConnectionFlow, config_entries.ConfigFlow, domain=DOMAIN):
    """Initial setup works with either server."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return await self._connection("user", {}, user_input)

    def _finish(self, settings):
        return self.async_create_entry(title="WeGo Assist", data={}, options=settings)

    @staticmethod
    def async_get_options_flow(config_entry):
        return WeGoAssistOptionsFlow()


class WeGoAssistOptionsFlow(_ConnectionFlow, config_entries.OptionsFlow):
    """Validate new server before saving the selected model."""

    async def async_step_init(self, user_input=None):
        return await self._connection("init", entry_settings(self.config_entry), user_input)

    def _finish(self, settings):
        return self.async_create_entry(title="", data=settings)
