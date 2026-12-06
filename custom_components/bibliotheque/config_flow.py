"""Configuration : une seule bibliothèque ; option : clé Google Books."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import DOMAIN, NAME

CONF_GOOGLE_KEY = "google_api_key"


class BibliothequeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title=NAME, data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BibliothequeOptionsFlow()


class BibliothequeOptionsFlow(OptionsFlow):
    """Clé d'API Google Books (facultative)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_GOOGLE_KEY: (user_input.get(CONF_GOOGLE_KEY) or "").strip()}
            )
        current = self.config_entry.options.get(CONF_GOOGLE_KEY, "")
        schema = vol.Schema(
            {
                vol.Optional(CONF_GOOGLE_KEY, description={"suggested_value": current}): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
