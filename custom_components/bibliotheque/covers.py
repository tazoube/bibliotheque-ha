"""Couvertures : BnF, puis Google Books, puis Open Library.

L'image trouvée est vérifiée (vraie image, pas une vignette vide) puis
enregistrée dans /config/www/bibliotheque/couvertures pour être servie
localement par Home Assistant (/local/...).
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import aiohttp

from .const import USER_AGENT

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=20)
HEADERS = {"User-Agent": USER_AGENT}
MIN_BYTES = 3000  # en dessous : vignette « pas d'image » ou pixel vide

BNF_COVER = "https://catalogue.bnf.fr/couverture?appName=NE&idArk={ark}&couverture=1"
GOOGLE_API = "https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn}&maxResults=1"
OL_COVER = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"

AUTO_PREFIXES = (
    "https://catalogue.bnf.fr/couverture",
    "http://catalogue.bnf.fr/couverture",
    "https://covers.openlibrary.org/",
)
LOCAL_PREFIX = "/local/bibliotheque/couvertures/"


def is_auto_url(url: str | None) -> bool:
    """Adresse proposée automatiquement (à remplacer par une copie locale)."""
    return bool(url) and str(url).startswith(AUTO_PREFIXES)


def ark_from_url(url: str | None) -> str | None:
    match = re.search(r"ark:/12148/[a-z0-9]+", str(url or ""))
    return match.group(0) if match else None


_EXT = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}


async def _download(
    session: aiohttp.ClientSession, url: str, trace: list | None = None
) -> tuple[bytes, str] | None:
    note = {"url": url}
    try:
        async with session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True) as resp:
            note["status"] = resp.status
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            note["type"] = ctype
            data = await resp.read() if resp.status == 200 else b""
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        note["erreur"] = str(err) or type(err).__name__
        data, ctype = b"", ""
    note["octets"] = len(data)
    ok = bool(data) and ctype.startswith("image/") and len(data) >= MIN_BYTES
    note["ok"] = ok
    _LOGGER.debug("Couverture : %s", note)
    if trace is not None:
        trace.append(note)
    return (data, _EXT.get(ctype, "jpg")) if ok else None


async def _google_url(
    session: aiohttp.ClientSession, isbn: str, trace: list | None = None
) -> str | None:
    note: dict[str, Any] = {"url": GOOGLE_API.format(isbn=isbn)}
    url = None
    try:
        async with session.get(note["url"], headers=HEADERS, timeout=TIMEOUT) as resp:
            note["status"] = resp.status
            data = await resp.json(content_type=None) if resp.status == 200 else {}
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        note["erreur"] = str(err) or type(err).__name__
        data = {}
    items = (data or {}).get("items") or []
    note["resultats"] = len(items)
    for item in items:
        links = (item.get("volumeInfo") or {}).get("imageLinks") or {}
        found = links.get("thumbnail") or links.get("smallThumbnail")
        if found:
            url = found.replace("http://", "https://").replace("&edge=curl", "") + "&fife=w400-h600"
            break
    note["image"] = bool(url)
    _LOGGER.debug("Google Books : %s", note)
    if trace is not None:
        trace.append(note)
    return url


async def find_cover(
    session: aiohttp.ClientSession,
    isbn: str | None,
    ark: str | None,
    trace: list | None = None,
) -> dict[str, Any] | None:
    """Cherche une couverture : BnF, Google Books, Open Library.

    Renvoie {source, data, ext} ou None. `trace` reçoit le détail des essais.
    """
    if not ark and isbn:
        ark = await _bnf_ark(session, isbn, trace)
    if ark:
        found = await _download(session, BNF_COVER.format(ark=ark), trace)
        if found:
            return {"source": "bnf", "data": found[0], "ext": found[1]}
    if isbn:
        url = await _google_url(session, isbn, trace)
        if url:
            found = await _download(session, url, trace)
            if found:
                return {"source": "google", "data": found[0], "ext": found[1]}
        found = await _download(session, OL_COVER.format(isbn=isbn), trace)
        if found:
            return {"source": "openlibrary", "data": found[0], "ext": found[1]}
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
