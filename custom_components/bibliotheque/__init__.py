"""Intégration Bibliothèque : collection de livres, BD et mangas."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from pathlib import Path
import time
from typing import Any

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

from . import covers, lookup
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


COVERS_DIR = "www/bibliotheque/couvertures"


def _needs_cover(volume: dict) -> bool:
    if volume.get("couverture_cherchee"):
        return False
    url = volume.get("couverture") or ""
    if not url:
        return bool(volume.get("isbn") or volume.get("isbn_ref"))
    return covers.is_auto_url(url)


@dataclass
class BibliothequeRuntime:
    """Données de l'intégration en cours d'exécution."""

    hass: HomeAssistant
    library: Library
    store: Store
    _cover_task: asyncio.Task | None = field(default=None, repr=False)

    def changed(self) -> None:
        """Sauvegarde (différée), prévient les entités et le panneau, cherche les couvertures."""
        self.store.async_delay_save(lambda: self.library.data, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        self.schedule_covers()

    def schedule_covers(self) -> None:
        if self._cover_task and not self._cover_task.done():
            return
        if not any(_needs_cover(v) for v in self.library.data["volumes"]):
            return
        self._cover_task = self.hass.async_create_background_task(
            self._fetch_covers(), f"{DOMAIN}_couvertures"
        )

    async def _fetch_covers(self) -> None:
        for _ in range(500):  # garde-fou
            volume = next((v for v in self.library.data["volumes"] if _needs_cover(v)), None)
            if volume is None:
                return
            await self._cover_one(volume)

    async def _cover_one(self, volume: dict, keep_existing: bool = False) -> str | None:
        """Cherche et enregistre la couverture d'un tome. Renvoie la source ou None."""
        session = async_get_clientsession(self.hass)
        folder = Path(self.hass.config.path(COVERS_DIR))
        for _ in range(3):  # une image générique refusée relance une fois les sources
            found = await covers.find_cover(
                session,
                volume.get("isbn") or volume.get("isbn_ref"),
                covers.ark_from_url(volume.get("couverture")),
                rejected=set(self.library.data["couvertures_rejetees"]),
            )
            current = self.library._find("volumes", volume["id"])
            if current is None:
                return None
            if found:
                # Même image que pour un AUTRE livre : c'est une couverture générique.
                twins = [
                    v for v in self.library.data["volumes"]
                    if v.get("couverture_sha1") == found["sha1"]
                    and (v.get("isbn") or v.get("isbn_ref")) != (current.get("isbn") or current.get("isbn_ref"))
                ]
                if twins:
                    self._reject_hash(found["sha1"])
                    continue
                name = f"{current.get('isbn') or current['id']}.{found['ext']}"
                await self.hass.async_add_executor_job(_write_file, folder, name, found["data"])
                current["couverture"] = f"{covers.LOCAL_PREFIX}{name}?v={int(time.time())}"
                current["couverture_sha1"] = found["sha1"]
                _LOGGER.debug("Couverture %s trouvée (%s)", name, found["source"])
            elif covers.is_auto_url(current.get("couverture")) and not keep_existing:
                current["couverture"] = ""
            current["couverture_cherchee"] = True
            self.store.async_delay_save(lambda: self.library.data, 1)
            async_dispatcher_send(self.hass, SIGNAL_UPDATED)
            return found["source"] if found else None
        return None

    async def search_cover_now(self, volume_id: str) -> str | None:
        """« Rechercher la couverture » : recherche immédiate, la source trouvée ou None.

        Si rien n'est trouvé, l'image actuelle (photo, fichier choisi) est conservée.
        """
        volume = self.library.volume(volume_id)
        if not (volume.get("isbn") or volume.get("isbn_ref")):
            raise BibliothequeError("invalide", "Ce tome n'a pas d'ISBN : utilise « Compléter depuis internet »")
        return await self._cover_one(volume, keep_existing=True)

    async def list_cover_files(self) -> list[dict]:
        folder = Path(self.hass.config.path(COVERS_DIR))
        hidden = set(self.library.data["couvertures_rejetees"]) | covers.KNOWN_GENERIC
        return await self.hass.async_add_executor_job(_list_images, folder, hidden)

    async def use_cover_file(self, volume_id: str, name: str) -> str:
        """Utilise une image déjà présente dans le dossier des couvertures."""
        volume = self.library.volume(volume_id)
        folder = Path(self.hass.config.path(COVERS_DIR))
        path = (folder / name).resolve()
        if path.parent != folder.resolve() or not _image_name(name):
            raise BibliothequeError("invalide", "Fichier refusé")
        data = await self.hass.async_add_executor_job(_read_file, path)
        if not data:
            raise BibliothequeError("introuvable", "Fichier introuvable")
        volume["couverture"] = f"{covers.LOCAL_PREFIX}{name}?v={int(time.time())}"
        volume["couverture_sha1"] = covers.digest(data)
        volume["couverture_cherchee"] = True
        self.changed()
        return volume["couverture"]

    def _reject_hash(self, sha1: str) -> None:
        """Image refusée : plus jamais utilisée, les tomes concernés sont recherchés à nouveau."""
        if sha1 not in self.library.data["couvertures_rejetees"]:
            self.library.data["couvertures_rejetees"].append(sha1)
        for vol in self.library.data["volumes"]:
            if vol.get("couverture_sha1") == sha1:
                vol["couverture"] = ""
                vol["couverture_sha1"] = None
                vol["couverture_cherchee"] = False

    async def reject_cover(self, volume_id: str) -> None:
        """« Mauvaise image » : refuse l'image de ce tome et cherche ailleurs."""
        volume = self.library.volume(volume_id)
        sha1 = volume.get("couverture_sha1")
        url = volume.get("couverture") or ""
        if not sha1 and url.startswith(covers.LOCAL_PREFIX):
            name = url[len(covers.LOCAL_PREFIX):].split("?")[0]
            path = Path(self.hass.config.path(COVERS_DIR)) / name
            data = await self.hass.async_add_executor_job(_read_file, path)
            sha1 = covers.digest(data) if data else None
        if sha1:
            self._reject_hash(sha1)
        volume["couverture"] = ""
        volume["couverture_sha1"] = None
        volume["couverture_cherchee"] = False
        self.changed()

    async def upload_cover(self, volume_id: str, data: bytes) -> str:
        """Photo envoyée depuis le panneau : devient la couverture du tome."""
        volume = self.library.volume(volume_id)
        ext = _image_ext(data)
        if not ext:
            raise BibliothequeError("invalide", "Ce fichier n'est pas une image JPEG, PNG ou WebP")
        name = f"{volume.get('isbn') or volume['id']}.{ext}"
        folder = Path(self.hass.config.path(COVERS_DIR))
        await self.hass.async_add_executor_job(_write_file, folder, name, data)
        volume["couverture"] = f"{covers.LOCAL_PREFIX}{name}?v={int(time.time())}"
        volume["couverture_sha1"] = covers.digest(data)
        volume["couverture_cherchee"] = True
        self.changed()
        return volume["couverture"]

    async def tome_candidates(self, volume_id: str) -> dict:
        """Tirages trouvés en ligne pour un tome (série + numéro)."""
        from .textutil import numero_int

        volume = self.library.volume(volume_id)
        num = numero_int(volume.get("numero"))
        if num is None:
            raise BibliothequeError("invalide", "Ce tome n'a pas de numéro : impossible de le chercher")
        edition = self.library.edition(volume["edition_id"])
        serie = self.library.series(edition["serie_id"])
        return await lookup.tome_candidates(
            async_get_clientsession(self.hass), serie["nom"], num, edition.get("editeur"), google_key(self.hass)
        )

    async def complete_series(self, serie_id: str) -> dict:
        """Complète tous les tomes vides d'une série avec le 1er tirage trouvé (sans ISBN)."""
        from .textutil import numero_int

        done, missing, errors = [], [], []
        for volume in list(self.library.empty_volumes_of_series(serie_id)):
            if done or missing:
                await asyncio.sleep(1)  # ménage la BnF
            edition = self.library.edition(volume["edition_id"])
            serie = self.library.series(edition["serie_id"])
            num = numero_int(volume.get("numero"))
            found = await lookup.tome_candidates(
                async_get_clientsession(self.hass), serie["nom"], num, edition.get("editeur"), google_key(self.hass)
            )
            errors.extend(e for e in found["erreurs"] if e not in errors)
            if self.library._find("volumes", volume["id"]) is None:
                continue
            if found["resultats"]:
                self.library.fill_volume(volume["id"], found["resultats"][0], with_isbn=False)
                done.append(volume.get("numero"))
            else:
                missing.append(volume.get("numero"))
        if done:
            self.changed()
        return {"completes": done, "introuvables": missing, "erreurs": errors}

    def retry_cover(self, volume_id: str) -> None:
        volume = self.library.volume(volume_id)
        if not volume.get("couverture") or covers.is_auto_url(volume["couverture"]) or volume[
            "couverture"
        ].startswith(covers.LOCAL_PREFIX):
            volume["couverture"] = ""
        volume["couverture_cherchee"] = False
        self.changed()


def _image_ext(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


_IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def _image_name(name: str) -> bool:
    return "/" not in name and "\\" not in name and name.lower().endswith(_IMAGE_SUFFIXES)


def _list_images(folder: Path, hidden: set[str]) -> list[dict]:
    """Images du dossier, sans les couvertures génériques refusées."""
    if not folder.is_dir():
        return []
    files = []
    for path in folder.iterdir():
        if path.is_file() and _image_name(path.name):
            stat = path.stat()
            if stat.st_size < 50000 and covers.digest(path.read_bytes()) in hidden:
                continue
            files.append({
                "nom": path.name,
                "url": f"{covers.LOCAL_PREFIX}{path.name}?v={int(stat.st_mtime)}",
                "octets": stat.st_size,
                "modifie": int(stat.st_mtime),
            })
    files.sort(key=lambda f: f["modifie"], reverse=True)
    return files


def _read_file(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _write_file(folder: Path, name: str, data: bytes) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)


type BibliothequeConfigEntry = ConfigEntry[BibliothequeRuntime]


CONF_GOOGLE_KEY = "google_api_key"


def google_key(hass: HomeAssistant) -> str | None:
    """Clé Google Books saisie dans les options de l'intégration (ou None)."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    key = (entries[0].options.get(CONF_GOOGLE_KEY) or "").strip() if entries else ""
    return key or None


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
        found = await lookup.lookup_isbn(
            async_get_clientsession(hass), call.data["isbn"], google_key(hass)
        )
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
    entry.runtime_data.schedule_covers()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BibliothequeConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    task = entry.runtime_data._cover_task
    if task and not task.done():
        task.cancel()
    if unloaded:
        await entry.runtime_data.store.async_save(entry.runtime_data.library.data)
        frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
    return unloaded
