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


async def _download(session: aiohttp.ClientSession, url: str) -> tuple[bytes, str] | None:
    try:
        async with session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True) as resp:
            if resp.status != 200:
                return None
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if not ctype.startswith("image/"):
                return None
            data = await resp.read()
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        _LOGGER.debug("Couverture %s : %s", url, err)
        return None
    if len(data) < MIN_BYTES:
        return None
    return data, _EXT.get(ctype, "jpg")


async def _google_url(session: aiohttp.ClientSession, isbn: str) -> str | None:
    try:
        async with session.get(GOOGLE_API.format(isbn=isbn), headers=HEADERS, timeout=TIMEOUT) as resp:
            if resp.status != 200:
                return None
            data = await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _LOGGER.debug("Google Books %s : %s", isbn, err)
        return None
    for item in (data or {}).get("items") or []:
        links = (item.get("volumeInfo") or {}).get("imageLinks") or {}
        url = links.get("thumbnail") or links.get("smallThumbnail")
        if url:
            url = url.replace("http://", "https://").replace("&edge=curl", "")
            return url + "&fife=w400-h600"
    return None


async def find_cover(
    session: aiohttp.ClientSession, isbn: str | None, ark: str | None
) -> dict[str, Any] | None:
    """Cherche une couverture. Renvoie {source, data, ext} ou None."""
    tries: list[tuple[str, Any]] = []
    if ark:
        tries.append(("bnf", BNF_COVER.format(ark=ark)))
    if isbn:
        tries.append(("google", None))
        tries.append(("openlibrary", OL_COVER.format(isbn=isbn)))
    for source, url in tries:
        if source == "google":
            url = await _google_url(session, isbn)
            if not url:
                continue
        found = await _download(session, url)
        if found:
            return {"source": source, "data": found[0], "ext": found[1]}
    return None
