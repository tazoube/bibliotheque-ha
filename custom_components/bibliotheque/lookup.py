"""Recherche de livres en ligne : BnF (SRU, UNIMARC) puis Open Library.

Reçoit une session aiohttp ; n'importe rien de Home Assistant.
"""

from __future__ import annotations

import asyncio
from itertools import combinations
import logging
import re
import time
from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET

import aiohttp

from .const import USER_AGENT
from .textutil import (
    clean,
    extract_number,
    numero_int,
    isbn13_to_10,
    match_score,
    normalize,
    normalize_isbn,
    parse_series_title,
    tokens,
)

_LOGGER = logging.getLogger(__name__)

BNF_SRU = "https://catalogue.bnf.fr/api/SRU"
BNF_COVER = "https://catalogue.bnf.fr/couverture?&appName=NE&idArk={ark}&couverture=1"
OL_BOOKS = "https://openlibrary.org/api/books"
OL_SEARCH = "https://openlibrary.org/search.json"
OL_COVER_ISBN = "https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg?default=false"
OL_COVER_ID = "https://covers.openlibrary.org/b/id/{cover_id}-M.jpg"

TIMEOUT = aiohttp.ClientTimeout(total=20)
HEADERS = {"User-Agent": USER_AGENT}

# Codes de fonction UNIMARC à ne pas compter comme auteurs.
_EXCLUDED_ROLES = {"730", "340", "650", "570"}  # traducteur, éditeur scientifique, éditeur, autre


def _candidate(**kwargs: Any) -> dict[str, Any]:
    base = {
        "source": "",
        "serie": "",
        "numero": None,
        "titre": "",
        "auteurs": "",
        "editeur": "",
        "annee": "",
        "isbn": None,
        "couverture": "",
        "collection": "",
        "ref": "",
    }
    base.update({k: v for k, v in kwargs.items() if v not in (None, "")})
    # Google renvoie parfois « - La cicatrice verte » : on retire la ponctuation de tête.
    base["titre"] = re.sub(r"^[\s\-–—:,.;/]+", "", base["titre"] or "")
    return base


# ---------------------------------------------------------------- BnF


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_unimarc_record(record: ET.Element) -> dict[str, list[dict[str, list[str]]]]:
    fields: dict[str, list[dict[str, list[str]]]] = {}
    for child in record:
        name = _local(child.tag)
        tag = child.get("tag")
        if not tag:
            continue
        if name == "controlfield":
            fields.setdefault(tag, []).append({"_": [child.text or ""]})
        elif name == "datafield":
            subs: dict[str, list[str]] = {}
            for sub in child:
                if _local(sub.tag) == "subfield":
                    subs.setdefault(sub.get("code", ""), []).append(sub.text or "")
            fields.setdefault(tag, []).append(subs)
    return fields


def _first(fields: dict, tag: str, code: str) -> str:
    for field in fields.get(tag, []):
        values = field.get(code)
        if values:
            return clean(values[0])
    return ""


def _all(fields: dict, tag: str, code: str) -> list[str]:
    return [clean(v) for f in fields.get(tag, []) for v in f.get(code, []) if clean(v)]


def _bnf_authors(fields: dict) -> str:
    names: list[str] = []
    for tag in ("700", "701", "702", "710", "711", "712"):
        for field in fields.get(tag, []):
            roles = set(field.get("4", []))
            if roles and roles <= _EXCLUDED_ROLES:
                continue
            surname = clean((field.get("a") or [""])[0])
            forename = clean((field.get("b") or [""])[0])
            name = f"{forename} {surname}".strip()
            if name and name not in names:
                names.append(name)
    return ", ".join(names[:6])


def _year(text: str) -> str:
    match = re.search(r"(1[5-9]|20)\d\d", text or "")
    return match.group(0) if match else ""


def bnf_record_to_candidate(fields: dict, ark: str = "") -> dict[str, Any] | None:
    """Transforme une notice UNIMARC en proposition de livre."""
    titre_a = _first(fields, "200", "a")
    if not titre_a:
        return None
    titre_e = _first(fields, "200", "e")
    num_200 = extract_number(_first(fields, "200", "h"))
    titre_i = _first(fields, "200", "i")

    serie_461 = _first(fields, "461", "t")
    num_461 = extract_number(_first(fields, "461", "v"))

    if serie_461:
        serie, numero = serie_461, num_461 or num_200
        titre = titre_i or (titre_a if normalize(titre_a) != normalize(serie_461) else "") or titre_e
    elif num_200:
        serie, numero, titre = titre_a, num_200, titre_i or titre_e
    else:
        serie, numero, rest = parse_series_title(titre_a)
        titre = rest or titre_e or (titre_a if numero is None else "")
        if numero is None:
            titre = titre_e or ""

    isbn = None
    for raw in _all(fields, "010", "a"):
        isbn = normalize_isbn(raw)
        if isbn:
            break

    editeur = _first(fields, "214", "c") or _first(fields, "210", "c")
    annee = _year(_first(fields, "214", "d") or _first(fields, "210", "d"))
    if not annee:
        annee = _year(_first(fields, "100", "a")[9:13] if _first(fields, "100", "a") else "")

    if not ark:
        for raw in _all(fields, "003", "_") + _all(fields, "033", "a"):
            match = re.search(r"ark:/12148/[a-z0-9]+", raw)
            if match:
                ark = match.group(0)
                break

    collection = _first(fields, "225", "a")
    num_225 = extract_number(_first(fields, "225", "v"))
    if not serie_461 and not num_200 and numero is None and collection and num_225:
        # Certaines BD n'ont la série qu'en collection : « Astérix ; 12 ».
        serie, numero, titre = collection, num_225, titre_a

    return _candidate(
        source="bnf",
        serie=serie,
        numero=numero,
        titre=titre,
        auteurs=_bnf_authors(fields),
        editeur=editeur,
        annee=annee,
        isbn=isbn,
        couverture=BNF_COVER.format(ark=ark) if ark else (OL_COVER_ISBN.format(isbn=isbn) if isbn else ""),
        collection=collection,
        ref=ark,
    )


def parse_bnf_response(xml_text: str) -> list[dict[str, Any]]:
    """Lit une réponse SRU de la BnF (schéma unimarcxchange)."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as err:
        _LOGGER.warning("Réponse BnF illisible : %s", err)
        return []
    candidates: list[dict[str, Any]] = []
    for rec in root.iter():
        if _local(rec.tag) != "record" or rec.find("./*") is None:
            continue
        # Enregistrement SRU (enveloppe) : on cherche la notice et l'ARK dedans.
        record_data = next((c for c in rec if _local(c.tag) == "recordData"), None)
        if record_data is None:
            continue
        ark = ""
        for child in rec:
            if _local(child.tag) == "recordIdentifier" and child.text:
                ark = child.text.strip()
        marc = next((c for c in record_data.iter() if _local(c.tag) == "record"), None)
        if marc is None:
            continue
        if marc.get("type") not in (None, "", "Bibliographic"):
            continue
        cand = bnf_record_to_candidate(_parse_unimarc_record(marc), ark)
        if cand:
            candidates.append(cand)
    return candidates


# Si la BnF refuse la connexion, on la laisse tranquille un moment
# (Open Library prend le relais) au lieu d'insister à chaque livre.
BNF_PAUSE = 15 * 60
_bnf_paused_until = 0.0


class BnfPaused(aiohttp.ClientError):
    """La BnF est mise en pause après un refus de connexion."""


def bnf_pause_remaining() -> int:
    return max(0, int(_bnf_paused_until - time.monotonic()))


async def _bnf_query(session: aiohttp.ClientSession, cql: str, maximum: int = 20) -> list[dict]:
    global _bnf_paused_until
    if bnf_pause_remaining():
        raise BnfPaused(f"BnF injoignable, nouvel essai dans {bnf_pause_remaining() // 60 + 1} min")
    url = (
        f"{BNF_SRU}?version=1.2&operation=searchRetrieve&recordSchema=unimarcxchange"
        f"&maximumRecords={maximum}&query={quote(cql)}"
    )
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            async with session.get(url, headers=HEADERS, timeout=TIMEOUT) as resp:
                if resp.status in (429, 503):
                    raise aiohttp.ClientResponseError(
                        resp.request_info, resp.history, status=resp.status, message="trop de requêtes"
                    )
                resp.raise_for_status()
                text = await resp.text()
            return parse_bnf_response(text)
        except (aiohttp.ClientConnectionError, aiohttp.ClientResponseError, asyncio.TimeoutError) as err:
            last_error = err
            if attempt == 0:
                await asyncio.sleep(1.5)
    _bnf_paused_until = time.monotonic() + BNF_PAUSE
    _LOGGER.warning("BnF injoignable (%s) : pause de %d min, Open Library prend le relais", last_error, BNF_PAUSE // 60)
    raise aiohttp.ClientError(str(last_error))


def _cql_escape(word: str) -> str:
    return word.replace('"', "").replace("\\", "")


async def bnf_by_isbn(session: aiohttp.ClientSession, isbn13: str) -> list[dict]:
    results = await _bnf_query(session, f'bib.isbn all "{isbn13}"', 5)
    if not results:
        isbn10 = isbn13_to_10(isbn13)
        if isbn10:
            results = await _bnf_query(session, f'bib.isbn all "{isbn10}"', 5)
    if not results:
        results = await _bnf_query(session, f'bib.ean all "{isbn13}"', 5)
    return results


async def bnf_search(session: aiohttp.ClientSession, query: str) -> list[dict]:
    """Recherche BnF par mots, en relâchant la requête si rien ne sort.

    1) tous les mots ; 2) mots tronqués (tolère une faute en fin de mot) ;
    3) en retirant un mot à la fois (tolère un mot faux ou en trop).
    """
    words = [_cql_escape(w) for w in tokens(query) if _cql_escape(w)][:8]
    if not words:
        return []
    found: list[dict] = []

    async def run(cql: str) -> None:
        try:
            found.extend(await _bnf_query(session, cql, 20))
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.debug("BnF : échec de %s : %s", cql, err)

    await run(f'bib.anywhere all "{" ".join(words)}"')
    if len(found) < 5:
        truncated = [w if len(w) <= 4 or w.isdigit() else w[: max(4, len(w) - 2)] + "*" for w in words]
        if truncated != words:
            await run(f'bib.anywhere all "{" ".join(truncated)}"')
    if len(found) < 5 and len(words) > 1:
        subsets = [list(c) for c in combinations(words, len(words) - 1)][:4]
        await asyncio.gather(*(run(f'bib.anywhere all "{" ".join(s)}"') for s in subsets))
    return found


# ---------------------------------------------------------------- Open Library


def ol_book_to_candidate(data: dict[str, Any], isbn: str | None) -> dict[str, Any]:
    full_title = clean(data.get("title"))
    serie, numero, rest = parse_series_title(full_title)
    titre = clean(data.get("subtitle")) or rest
    authors = ", ".join(clean(a.get("name")) for a in data.get("authors", [])[:6] if a.get("name"))
    publishers = data.get("publishers") or []
    editeur = clean(publishers[0].get("name")) if publishers and isinstance(publishers[0], dict) else ""
    cover = (data.get("cover") or {}).get("medium") or (OL_COVER_ISBN.format(isbn=isbn) if isbn else "")
    return _candidate(
        source="openlibrary",
        serie=serie,
        numero=numero,
        titre=titre if numero is not None else (titre or ""),
        auteurs=authors,
        editeur=editeur,
        annee=_year(str(data.get("publish_date") or "")),
        isbn=isbn,
        couverture=cover,
        ref=clean(data.get("key") or data.get("url")),
    )


async def ol_by_isbn(session: aiohttp.ClientSession, isbn13: str) -> list[dict]:
    url = f"{OL_BOOKS}?bibkeys=ISBN:{isbn13}&format=json&jscmd=data"
    async with session.get(url, headers=HEADERS, timeout=TIMEOUT) as resp:
        resp.raise_for_status()
        data = await resp.json(content_type=None)
    book = (data or {}).get(f"ISBN:{isbn13}")
    return [ol_book_to_candidate(book, isbn13)] if book else []


def ol_doc_to_candidate(doc: dict[str, Any]) -> dict[str, Any]:
    full_title = clean(doc.get("title"))
    serie, numero, rest = parse_series_title(full_title)
    isbns = [normalize_isbn(i) for i in doc.get("isbn", [])[:40]]
    isbns = [i for i in isbns if i]
    isbn = isbns[0] if len(isbns) == 1 else None
    cover = OL_COVER_ID.format(cover_id=doc["cover_i"]) if doc.get("cover_i") else ""
    publishers = doc.get("publisher") or []
    return _candidate(
        source="openlibrary",
        serie=serie,
        numero=numero,
        titre=clean(doc.get("subtitle")) or rest,
        auteurs=", ".join(clean(a) for a in (doc.get("author_name") or [])[:6]),
        editeur=clean(publishers[0]) if publishers else "",
        annee=str(doc.get("first_publish_year") or ""),
        isbn=isbn,
        couverture=cover,
        ref=clean(doc.get("key")),
    )


async def ol_search(session: aiohttp.ClientSession, query: str) -> list[dict]:
    fields = "key,title,subtitle,author_name,publisher,first_publish_year,isbn,cover_i"
    url = f"{OL_SEARCH}?q={quote(query)}&limit=20&fields={fields}"
    async with session.get(url, headers=HEADERS, timeout=TIMEOUT) as resp:
        resp.raise_for_status()
        data = await resp.json(content_type=None)
    return [ol_doc_to_candidate(d) for d in (data or {}).get("docs", []) if d.get("title")]


# ---------------------------------------------------------------- Google Books

GOOGLE_API = "https://www.googleapis.com/books/v1/volumes"


class GoogleKeyError(aiohttp.ClientError):
    """Clé Google Books refusée."""


def google_item_to_candidate(item: dict[str, Any]) -> dict[str, Any]:
    info = item.get("volumeInfo") or {}
    full_title = clean(info.get("title"))
    serie, numero, rest = parse_series_title(full_title)
    series_info = info.get("seriesInfo") or {}
    numero = numero or extract_number(series_info.get("bookDisplayNumber"))
    isbn = None
    for ident in info.get("industryIdentifiers") or []:
        if ident.get("type") in ("ISBN_13", "ISBN_10"):
            isbn = normalize_isbn(ident.get("identifier"))
            if isbn:
                break
    links = info.get("imageLinks") or {}
    cover = links.get("thumbnail") or links.get("smallThumbnail") or ""
    if cover:
        cover = cover.replace("http://", "https://").replace("&edge=curl", "")
    return _candidate(
        source="google",
        serie=serie,
        numero=numero,
        titre=clean(info.get("subtitle")) or rest,
        auteurs=", ".join(clean(a) for a in (info.get("authors") or [])[:6]),
        editeur=clean(info.get("publisher")),
        annee=_year(str(info.get("publishedDate") or "")),
        isbn=isbn,
        couverture=cover,
        ref=clean(item.get("id")),
    )


async def _google_query(session: aiohttp.ClientSession, params: dict[str, str], key: str) -> list[dict]:
    query = "&".join(f"{k}={quote(v)}" for k, v in {**params, "key": key}.items())
    async with session.get(f"{GOOGLE_API}?{query}", headers=HEADERS, timeout=TIMEOUT) as resp:
        if resp.status in (400, 403):
            raise GoogleKeyError("clé d'API refusée (vérifie-la dans les options de l'intégration)")
        resp.raise_for_status()
        data = await resp.json(content_type=None)
    return [google_item_to_candidate(i) for i in (data or {}).get("items") or []]


async def google_by_isbn(session: aiohttp.ClientSession, isbn13: str, key: str) -> list[dict]:
    return await _google_query(session, {"q": f"isbn:{isbn13}", "maxResults": "3"}, key)


async def google_search(session: aiohttp.ClientSession, query: str, key: str) -> list[dict]:
    return await _google_query(
        session,
        {"q": query, "maxResults": "20", "printType": "books", "langRestrict": "fr"},
        key,
    )


# ---------------------------------------------------------------- Combiné


def _dedupe(candidates: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for cand in candidates:
        key = cand.get("isbn") or "|".join(
            normalize(str(cand.get(k) or "")) for k in ("serie", "numero", "titre", "editeur", "annee")
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(cand)
    return out


async def lookup_isbn(
    session: aiohttp.ClientSession, raw: str, google_key: str | None = None
) -> dict[str, Any]:
    """Cherche un ISBN : BnF, puis Google Books (avec une clé), puis Open Library."""
    isbn = normalize_isbn(raw)
    if not isbn:
        return {"isbn": None, "resultats": [], "erreurs": ["ISBN invalide"]}
    errors: list[str] = []
    results: list[dict] = []
    try:
        results = await bnf_by_isbn(session, isbn)
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        errors.append(f"BnF : {err}")
    if not results and google_key:
        try:
            results = await google_by_isbn(session, isbn, google_key)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            errors.append(f"Google Books : {err}")
    if not results:
        try:
            results = await ol_by_isbn(session, isbn)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            errors.append(f"Open Library : {err}")
    for cand in results:
        cand["isbn"] = cand.get("isbn") or isbn
    return {"isbn": isbn, "resultats": _dedupe(results), "erreurs": errors}


async def search(
    session: aiohttp.ClientSession, query: str, limit: int = 30, google_key: str | None = None
) -> dict[str, Any]:
    """Recherche par mots sur la BnF, Google Books (avec une clé) et Open Library."""
    if looks := normalize_isbn(query):
        return await lookup_isbn(session, looks, google_key)
    errors: list[str] = []

    async def safe(name: str, coro) -> list[dict]:
        try:
            return await coro
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            errors.append(f"{name} : {err}")
            return []

    async def nothing() -> list[dict]:
        return []

    bnf, google, ol = await asyncio.gather(
        safe("BnF", bnf_search(session, query)),
        safe("Google Books", google_search(session, query, google_key)) if google_key else nothing(),
        safe("Open Library", ol_search(session, query)),
    )
    q_words = tokens(query)
    ranked = []
    for cand in _dedupe(bnf + google + ol):
        text = " ".join(
            str(cand.get(k) or "")
            for k in ("serie", "numero", "titre", "auteurs", "editeur", "collection", "annee")
        )
        score = match_score(q_words, text)
        if cand["source"] == "bnf":
            score += 0.05
        cand["score"] = round(score, 3)
        ranked.append(cand)
    ranked.sort(key=lambda c: c["score"], reverse=True)
    return {"isbn": None, "resultats": ranked[:limit], "erreurs": errors}


_NOT_A_TOME = re.compile(r"int[ée]grale|coffret|pack|tomes? \d+ (?:[àa]|et) \d+", re.I)


def pick_tome_candidates(
    results: list[dict], serie_nom: str, numero: int, editeur: str | None = None
) -> list[dict]:
    """Garde les résultats qui sont bien le tome `numero` de la série.

    Écarte les intégrales et coffrets ; trie : même éditeur, avec ISBN, avec
    titre, le plus ancien tirage, puis BnF > Google > Open Library.
    """
    wanted = tokens(serie_nom)
    out = []
    for cand in results:
        if numero_int(cand.get("numero")) != numero:
            continue
        label = " ".join(str(cand.get(k) or "") for k in ("serie", "titre"))
        if _NOT_A_TOME.search(label):
            continue
        if match_score(wanted, str(cand.get("serie") or "")) < 0.8:
            continue
        out.append(cand)
    ed = normalize(editeur or "")
    order = {"bnf": 0, "google": 1, "openlibrary": 2}

    def key(c: dict):
        same = bool(ed) and ed in normalize(c.get("editeur") or "")
        has_title = bool(c.get("titre"))
        year = int(c["annee"]) if str(c.get("annee") or "").isdigit() else 9999
        has_isbn = bool(c.get("isbn"))  # sans ISBN, pas de couverture possible
        return (not same, not has_isbn, not has_title, year, order.get(c.get("source"), 3))

    out.sort(key=key)
    return out


async def tome_candidates(
    session: aiohttp.ClientSession,
    serie_nom: str,
    numero: int,
    editeur: str | None = None,
    google_key: str | None = None,
) -> dict[str, Any]:
    """Cherche en ligne les tirages du tome `numero` d'une série."""
    found = await search(session, f"{serie_nom} {numero}", limit=60, google_key=google_key)
    return {
        "resultats": pick_tome_candidates(found["resultats"], serie_nom, numero, editeur),
        "erreurs": found["erreurs"],
    }
