"""API websocket utilisée par le panneau et la carte."""

from __future__ import annotations

import base64
import binascii
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import covers, lookup
from .const import DOMAIN, SIGNAL_UPDATED
from .model import BibliothequeError


def _runtime(hass: HomeAssistant):
    from . import get_runtime  # import tardif : évite la boucle d'import

    return get_runtime(hass)


def _payload(hass: HomeAssistant) -> dict[str, Any]:
    return _runtime(hass).library.snapshot()


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    for handler in (
        ws_get,
        ws_subscribe,
        ws_lookup_isbn,
        ws_search_online,
        ws_search_local,
        ws_add,
        ws_save,
        ws_delete,
        ws_set_statut,
        ws_cover,
        ws_cover_test,
        ws_cover_reject,
        ws_cover_upload,
        ws_cover_files,
        ws_cover_use_file,
        ws_tome_candidates,
        ws_tome_fill,
        ws_complete_serie,
        ws_wish_missing,
    ):
        websocket_api.async_register_command(hass, handler)


def _run_write(hass, connection, msg, action) -> None:
    """Exécute une modification, sauvegarde et répond."""
    try:
        runtime = _runtime(hass)
        result = action(runtime.library)
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    except Exception as err:  # noqa: BLE001 - renvoyé au panneau
        connection.send_error(msg["id"], "erreur", str(err))
        return
    runtime.changed()
    connection.send_result(msg["id"], result)


# ---------------------------------------------------------------- lecture


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get"})
@callback
def ws_get(hass, connection, msg) -> None:
    connection.send_result(msg["id"], _payload(hass))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass, connection, msg) -> None:
    """Envoie les données puis chaque mise à jour."""

    @callback
    def forward() -> None:
        connection.send_event(msg["id"], _payload(hass))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATED, forward)
    connection.send_result(msg["id"])
    forward()


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/lookup_isbn", vol.Required("isbn"): str}
)
@websocket_api.async_response
async def ws_lookup_isbn(hass, connection, msg) -> None:
    from . import google_key

    result = await lookup.lookup_isbn(async_get_clientsession(hass), msg["isbn"], google_key(hass))
    library = _runtime(hass).library
    existing = library.find_volume_by_isbn(result.get("isbn"))
    result["deja_present"] = library.describe_volume(existing) if existing else None
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/search_online",
        vol.Required("query"): vol.All(str, vol.Length(min=1, max=200)),
    }
)
@websocket_api.async_response
async def ws_search_online(hass, connection, msg) -> None:
    from . import google_key

    result = await lookup.search(async_get_clientsession(hass), msg["query"], google_key=google_key(hass))
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/search_local",
        vol.Required("query"): vol.All(str, vol.Length(max=200)),
    }
)
@callback
def ws_search_local(hass, connection, msg) -> None:
    connection.send_result(msg["id"], _runtime(hass).library.search(msg["query"]))


# ---------------------------------------------------------------- écriture

KINDS = {
    "serie": ("save_series", "delete_series"),
    "edition": ("save_edition", "delete_edition"),
    "tome": ("save_volume", "delete_volume"),
    "emplacement": ("save_location", "delete_location"),
    "personne": ("save_personne", "delete_personne"),
    "univers": ("save_univers", "delete_univers"),
}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/add", vol.Required("livre"): dict}
)
@websocket_api.require_admin
@callback
def ws_add(hass, connection, msg) -> None:
    _run_write(hass, connection, msg, lambda lib: lib.add_book(msg["livre"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save",
        vol.Required("kind"): vol.In(list(KINDS)),
        vol.Required("item"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_save(hass, connection, msg) -> None:
    method = KINDS[msg["kind"]][0]
    _run_write(hass, connection, msg, lambda lib: getattr(lib, method)(msg["item"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete",
        vol.Required("kind"): vol.In(list(KINDS)),
        vol.Required("item_id"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_delete(hass, connection, msg) -> None:
    method = KINDS[msg["kind"]][1]

    def action(lib):
        getattr(lib, method)(msg["item_id"])
        return {"ok": True}

    _run_write(hass, connection, msg, action)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_statut",
        vol.Required("item_id"): str,
        vol.Required("statut"): vol.In(["possede", "envie"]),
    }
)
@websocket_api.require_admin
@callback
def ws_set_statut(hass, connection, msg) -> None:
    _run_write(hass, connection, msg, lambda lib: lib.set_statut(msg["item_id"], msg["statut"]))


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/cover", vol.Required("item_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cover(hass, connection, msg) -> None:
    """Recherche immédiate de la couverture d'un tome ; dit si elle a été trouvée."""
    try:
        source = await _runtime(hass).search_cover_now(msg["item_id"])
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], {"trouve": source})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/cover_files"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cover_files(hass, connection, msg) -> None:
    """Images déjà présentes dans /config/www/bibliotheque/couvertures."""
    connection.send_result(msg["id"], await _runtime(hass).list_cover_files())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/cover_use_file",
        vol.Required("item_id"): str,
        vol.Required("nom"): vol.All(str, vol.Length(min=1, max=200)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cover_use_file(hass, connection, msg) -> None:
    try:
        url = await _runtime(hass).use_cover_file(msg["item_id"], msg["nom"])
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], {"couverture": url})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/cover_test", vol.Required("isbn"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cover_test(hass, connection, msg) -> None:
    """Diagnostic : essaie les sources de couverture sans rien enregistrer."""
    trace: list = []
    found = await covers.find_cover(async_get_clientsession(hass), msg["isbn"], None, trace)
    connection.send_result(
        msg["id"], {"trouve": found["source"] if found else None, "essais": trace}
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/cover_reject", vol.Required("item_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cover_reject(hass, connection, msg) -> None:
    """« Mauvaise image » : l'image est refusée pour tous les livres, recherche ailleurs."""
    try:
        await _runtime(hass).reject_cover(msg["item_id"])
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], {"ok": True})


MAX_UPLOAD = 3 * 1024 * 1024


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/cover_upload",
        vol.Required("item_id"): str,
        vol.Required("data"): vol.All(str, vol.Length(max=MAX_UPLOAD * 2)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cover_upload(hass, connection, msg) -> None:
    """Photo de couverture (base64, éventuellement « data:image/...;base64,… »)."""
    raw = msg["data"].split(",", 1)[1] if msg["data"].startswith("data:") else msg["data"]
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        connection.send_error(msg["id"], "invalide", "Image illisible")
        return
    if len(data) > MAX_UPLOAD:
        connection.send_error(msg["id"], "invalide", "Image trop lourde (3 Mo maximum)")
        return
    try:
        url = await _runtime(hass).upload_cover(msg["item_id"], data)
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], {"couverture": url})


# ---------------------------------------------------------------- compléter


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/tome_candidates", vol.Required("item_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_tome_candidates(hass, connection, msg) -> None:
    """Tirages trouvés en ligne pour un tome (série + numéro)."""
    try:
        result = await _runtime(hass).tome_candidates(msg["item_id"])
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/tome_fill",
        vol.Required("item_id"): str,
        vol.Required("candidat"): {
            vol.Optional("titre"): vol.Any(str, None),
            vol.Optional("annee"): vol.Any(str, None),
            vol.Optional("auteurs"): vol.Any(str, None),
            vol.Optional("editeur"): vol.Any(str, None),
            vol.Optional("isbn"): vol.Any(str, None),
        },
        vol.Optional("avec_isbn", default=True): bool,
    }
)
@websocket_api.require_admin
@callback
def ws_tome_fill(hass, connection, msg) -> None:
    """Remplit les champs vides d'un tome avec le tirage choisi."""
    _run_write(
        hass, connection, msg,
        lambda lib: lib.fill_volume(msg["item_id"], msg["candidat"], msg["avec_isbn"]),
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/complete_serie", vol.Required("item_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_complete_serie(hass, connection, msg) -> None:
    """Complète tous les tomes vides d'une série (sans poser d'ISBN)."""
    try:
        result = await _runtime(hass).complete_series(msg["item_id"])
    except BibliothequeError as err:
        connection.send_error(msg["id"], err.code, err.message)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/wish_missing", vol.Required("item_id"): str}
)
@websocket_api.require_admin
@callback
def ws_wish_missing(hass, connection, msg) -> None:
    """Ajoute aux envies tous les tomes manquants d'une édition."""
    _run_write(hass, connection, msg, lambda lib: {"ajoutes": len(lib.wish_missing(msg["item_id"]))})
