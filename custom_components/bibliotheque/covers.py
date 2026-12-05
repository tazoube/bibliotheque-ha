"""Couvertures : BnF, puis Google Books, puis Open Library.

L'image trouvée est vérifiée (vraie image, pas une vignette vide) puis
enregistrée dans /config/www/bibliotheque/couvertures pour être servie
localement par Home Assistant (/local/...).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from typing import Any

import aiohttp

from .const import USER_AGENT

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=20)
HEADERS = {"User-Agent": USER_AGENT}
MIN_BYTES = 3000  # en dessous : vignette « pas d'image » ou pixel vide

# Format exact utilisé par le catalogue de la BnF (le « ?& » est nécessaire).
BNF_COVER = "https://catalogue.bnf.fr/couverture?&appName=NE&idArk={ark}&couverture=1"
# Sans clé d'API (l'API JSON répond 429 sans clé) : image de couverture par ISBN.
GOOGLE_COVER = "https://books.google.com/books/content?vid=ISBN{isbn}&printsec=frontcover&img=1&zoom=1"
OL_COVER = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"

# Images « pas de couverture » renvoyées par la BnF (livre blanc) et Google :
# on télécharge une fois une référence connue pour la reconnaître.
_BLANK_REFS = {
    "bnf": BNF_COVER.format(ark="ark:/12148/cb41456601s"),
    "google": GOOGLE_COVER.format(isbn="9780000000002"),
}
_blank_hashes: dict[str, str | None] = {}

# Couvertures génériques connues (Google : rectangle blanc, titre hachuré).
KNOWN_GENERIC = {"ba8cd5043eedf32e39a4f328a4ec22f8a7dbbaba"}

AUTO_PREFIXES = (
    "https://catalogue.bnf.fr/couverture",
    "http://catalogue.bnf.fr/couverture",
    "https://covers.openlibrary.org/",
    "https://books.google.com/books/content",
)
LOCAL_PREFIX = "/local/bibliotheque/couvertures/"


def is_auto_url(url: str | None) -> bool:
    """Adresse proposée automatiquement (à remplacer par une copie locale)."""
    return bool(url) and str(url).startswith(AUTO_PREFIXES)


def ark_from_url(url: str | None) -> str | None:
    match = re.search(r"ark:/12148/[a-z0-9]+", str(url or ""))
    return match.group(0) if match else None


_EXT = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}


def digest(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def _digest(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


async def _fetch(session: aiohttp.ClientSession, url: str) -> tuple[int, str, bytes, str]:
    """(statut, type, contenu, erreur)"""
    try:
        async with session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True) as resp:
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            data = await resp.read() if resp.status == 200 else b""
            return resp.status, ctype, data, ""
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        return 0, "", b"", str(err) or type(err).__name__


async def _blank_hash(session: aiohttp.ClientSession, source: str) -> str | None:
    if source not in _BLANK_REFS:
        return None
    if source not in _blank_hashes:
        status, ctype, data, _ = await _fetch(session, _BLANK_REFS[source])
        _blank_hashes[source] = _digest(data) if status == 200 and ctype.startswith("image/") and data else None
    return _blank_hashes[source]


async def _download(
    session: aiohttp.ClientSession,
    url: str,
    trace: list | None = None,
    source: str = "",
    rejected: set[str] | None = None,
) -> tuple[bytes, str] | None:
    status, ctype, data, error = await _fetch(session, url)
    note: dict[str, Any] = {"url": url, "status": status, "type": ctype, "octets": len(data)}
    if error:
        note["erreur"] = error
    ok = bool(data) and ctype.startswith("image/") and len(data) >= MIN_BYTES
    if data:
        note["sha1"] = _digest(data)
    if ok and (note["sha1"] in KNOWN_GENERIC or (rejected and note["sha1"] in rejected)):
        ok = False
        note["rejetee"] = True
    if ok and source:
        blank = await _blank_hash(session, source)
        if blank and _digest(data) == blank:
            ok = False
            note["vide"] = True
    note["ok"] = ok
    _LOGGER.debug("Couverture : %s", note)
    if trace is not None:
        trace.append(note)
    return (data, _EXT.get(ctype, "jpg")) if ok else None


async def find_cover(
    session: aiohttp.ClientSession,
    isbn: str | None,
    ark: str | None,
    trace: list | None = None,
    rejected: set[str] | None = None,
) -> dict[str, Any] | None:
    """Cherche une couverture : BnF, Google Books, Open Library.

    Renvoie {source, data, ext} ou None. `trace` reçoit le détail des essais.
    """
    if not ark and isbn:
        ark = await _bnf_ark(session, isbn, trace)
    if ark:
        found = await _download(session, BNF_COVER.format(ark=ark), trace, "bnf", rejected)
        if found:
            return {"source": "bnf", "data": found[0], "ext": found[1], "sha1": _digest(found[0])}
    if isbn:
        found = await _download(session, GOOGLE_COVER.format(isbn=isbn), trace, "google", rejected)
        if found:
            return {"source": "google", "data": found[0], "ext": found[1], "sha1": _digest(found[0])}
        found = await _download(session, OL_COVER.format(isbn=isbn), trace, "", rejected)
        if found:
            return {"source": "openlibrary", "data": found[0], "ext": found[1], "sha1": _digest(found[0])}
    return None


async def _bnf_ark(session: aiohttp.ClientSession, isbn: str, trace: list | None) -> str | None:
    from .lookup import bnf_by_isbn  # import tardif

    try:
        results = await bnf_by_isbn(session, isbn)
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        if trace is not None:
            trace.append({"bnf_notice": str(err)})
        return None
    ark = next((r.get("ref") for r in results if r.get("ref")), None)
    if trace is not None:
        trace.append({"bnf_notice": ark})
    return ark
