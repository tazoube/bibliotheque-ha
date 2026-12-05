"""Intégration Bibliothèque : collection de livres, BD et mangas."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any, Callable

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from . import lookup
from .const import (
    DOMAIN,
    NAME,
    PANEL_COMPONENT,
    PANEL_ICON,
    PANEL_URL_PATH,
    SIGNAL_UPDATED,
    STATUT_POSSEDE,
    STATUTS,
    STORAGE_KEY,
    STORAGE_VERSION,
    TYPES,
    URL_BASE,
    VERSION,
)
from .model import BibliothequeError, Library
from .websocket_api import async_register_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_AJOUTER_ISBN = "ajouter_isbn"
SERVICE_SCHEMA_AJOUTER_ISBN = vol.Schema(
    {
        vol.Required("isbn"): cv.string,
        vol.Optional("statut", default=STATUT_POSSEDE): vol.In(STATUTS),
        vol.Optional("type"): vol.In(TYPES),
    }
)


@dataclass
class BibliothequeRuntime:
    """Données de l'intégration en cours d'exécution."""

    hass: HomeAssistant
    library: Library
    store: Store
    listeners: list[Callable[[], None]] = field(default_factory=list)

    def changed(self) -> None:
        """Sauvegarde (différée) et prévient les entités et le panneau."""
        self.store.async_delay_save(lambda: self.library.data, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)


type BibliothequeConfigEntry = ConfigEntry[BibliothequeRuntime]


def get_runtime(hass: HomeAssistant) -> BibliothequeRuntime:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise HomeAssistantError("La bibliothèque n'est pas chargée")
    return entries[0].runtime_data


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Enregistre ce qui ne dépend pas de l'entrée : fichiers, API, service."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL_BASE, str(Path(__file__).parent / "frontend"), False)]
    )
    frontend.add_extra_js_url(hass, f"{URL_BASE}/bibliotheque-card.js?v={VERSION}")
    async_register_websocket(hass)

    async def ajouter_isbn(call: ServiceCall) -> ServiceResponse:
        runtime = get_runtime(hass)
        found = await lookup.lookup_isbn(async_get_clientsession(hass), call.data["isbn"])
        if not found["isbn"]:
            raise ServiceValidationError(f"ISBN invalide : {call.data['isbn']}")
        if not found["resultats"]:
            raise ServiceValidationError(
                f"Aucun livre trouvé pour l'ISBN {found['isbn']} (BnF et Open Library)"
            )
        cand = found["resultats"][0]
        try:
            added = runtime.library.add_book(
                {
                    "serie_nom": cand["serie"] or cand["titre"],
                    "type": call.data.get("type") or "autre",
                    "auteurs": cand["auteurs"],
                    "editeur": cand["editeur"],
                    "numero": cand["numero"],
                    "titre": cand["titre"],
                    "isbn": found["isbn"],
                    "couverture": cand["couverture"],
                    "annee": cand["annee"],
                    "statut": call.data["statut"],
                }
            )
        except BibliothequeError as err:
            raise ServiceValidationError(err.message) from err
        runtime.changed()
        return {"livre": runtime.library.describe_volume(added["volume"]), **added}

    hass.services.async_register(
        DOMAIN,
        SERVICE_AJOUTER_ISBN,
        ajouter_isbn,
        schema=SERVICE_SCHEMA_AJOUTER_ISBN,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BibliothequeConfigEntry) -> bool:
    store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
    data = await store.async_load()
    entry.runtime_data = BibliothequeRuntime(hass, Library(data), store)

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title=NAME,
        sidebar_icon=PANEL_ICON,
        module_url=f"{URL_BASE}/bibliotheque-panel.js?v={VERSION}",
        require_admin=False,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BibliothequeConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.store.async_save(entry.runtime_data.library.data)
        frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
    return unloaded
