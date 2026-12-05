"""Outils texte : normalisation, recherche tolérante, ISBN, titres de série.

Ce module n'importe rien de Home Assistant : il est testable seul.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
import unicodedata

# Mots trop courants pour peser dans une recherche.
STOP_WORDS = {
    "le", "la", "les", "l", "un", "une", "des", "de", "du", "d", "et", "a", "au",
    "aux", "en", "the", "of", "and", "tome", "t", "vol", "volume", "n", "no",
}

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
# Caractères de non-classement de la BnF (NSB / NSE) et équivalents.
_NON_SORTING = re.compile("[\u0088\u0089\u0098\u009c]")


def clean(text: str | None) -> str:
    """Retire les caractères de contrôle de catalogage et les espaces en trop."""
    if not text:
        return ""
    text = _NON_SORTING.sub("", str(text))
    return re.sub(r"\s+", " ", text).strip(" ,;:/.")


def normalize(text: str | None) -> str:
    """Minuscules, sans accents ni ponctuation."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", clean(text).lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("œ", "oe").replace("æ", "ae").replace("ß", "ss")
    return _NON_ALNUM.sub(" ", text).strip()


def tokens(text: str | None, keep_stop: bool = False) -> list[str]:
    """Découpe un texte normalisé en mots."""
    words = normalize(text).split()
    if keep_stop:
        return words
    kept = [w for w in words if w not in STOP_WORDS]
    return kept or words


def _word_similarity(query_word: str, word: str) -> float:
    if query_word == word:
        return 1.0
    if len(query_word) >= 3 and word.startswith(query_word):
        return 0.92
    if len(word) >= 3 and query_word.startswith(word):
        return 0.85
    if query_word.isdigit() or word.isdigit():
        return 0.0
    return SequenceMatcher(None, query_word, word).ratio()


def match_score(query: str | list[str], haystack: str | list[str]) -> float:
    """Score 0..1 : part des mots de la recherche retrouvés dans le texte.

    Chaque mot cherché prend la meilleure ressemblance avec un mot du texte
    (exact, début de mot, ou proche malgré une faute). Les mots absents du
    texte font baisser le score sans l'annuler.
    """
    q_words = tokens(query) if isinstance(query, str) else query
    h_words = tokens(haystack, keep_stop=True) if isinstance(haystack, str) else haystack
    if not q_words or not h_words:
        return 0.0
    h_set = set(h_words)
    total = 0.0
    for qw in q_words:
        if qw in h_set:
            total += 1.0
            continue
        best = max(_word_similarity(qw, hw) for hw in h_set)
        total += best if best >= 0.72 else 0.0
    return total / len(q_words)


# ---------------------------------------------------------------- ISBN


def _isbn13_check(digits12: str) -> str:
    total = sum((1 if i % 2 == 0 else 3) * int(d) for i, d in enumerate(digits12))
    return str((10 - total % 10) % 10)


def _isbn10_valid(isbn: str) -> bool:
    total = 0
    for i, c in enumerate(isbn):
        value = 10 if c == "X" else int(c)
        total += (10 - i) * value
    return total % 11 == 0


def normalize_isbn(raw: str | None) -> str | None:
    """Renvoie l'ISBN-13 (ou EAN 978/979) valide, sinon None."""
    if not raw:
        return None
    text = re.sub(r"[^0-9Xx]", "", str(raw)).upper()
    if len(text) == 13 and text.isdigit():
        if text[:3] in ("978", "979") and _isbn13_check(text[:12]) == text[12]:
            return text
        return None
    if len(text) == 10 and text[:9].isdigit() and (text[9].isdigit() or text[9] == "X"):
        if not _isbn10_valid(text):
            return None
        base = "978" + text[:9]
        return base + _isbn13_check(base)
    return None


def isbn13_to_10(isbn13: str) -> str | None:
    """Convertit un ISBN-13 en 978 vers son ISBN-10."""
    if not isbn13 or len(isbn13) != 13 or not isbn13.startswith("978"):
        return None
    core = isbn13[3:12]
    total = sum((10 - i) * int(d) for i, d in enumerate(core))
    check = (11 - total % 11) % 11
    return core + ("X" if check == 10 else str(check))


def looks_like_isbn(text: str | None) -> bool:
    return normalize_isbn(text) is not None


# ---------------------------------------------------------------- Tomes

_TOME_PATTERNS = [
    # « One Piece, Vol. 12 », « Naruto - Tome 3 », « Astérix T01 », « Lanfeust n°4 »
    re.compile(
        r"^(?P<serie>.+?)[\s,.:;\-–—(]*\b(?:tome|t|vol|volume|n°|no|nº|#)\.?\s*(?P<num>\d+(?:[.,]\d+)?)\b\)?(?P<reste>.*)$",
        re.IGNORECASE,
    ),
    # « One Piece 12 » (nombre final)
    re.compile(r"^(?P<serie>.*\D)\s+(?P<num>\d{1,3})\s*$"),
]


def extract_number(text: str | None) -> str | None:
    """Premier numéro de tome trouvé dans un texte (« Tome 12 » -> « 12 »)."""
    if not text:
        return None
    match = re.search(r"\d+(?:[.,]\d+)?", str(text))
    if not match:
        return None
    num = match.group(0).replace(",", ".")
    if "." in num:
        return num.rstrip("0").rstrip(".") or "0"
    return str(int(num))


def parse_series_title(title: str | None) -> tuple[str, str | None, str]:
    """Sépare « Série, Tome 3 : Titre » en (série, numéro, titre du tome)."""
    title = clean(title)
    if not title:
        return "", None, ""
    for pattern in _TOME_PATTERNS:
        match = pattern.match(title)
        if match and clean(match.group("serie")):
            serie = clean(match.group("serie"))
            num = extract_number(match.group("num"))
            reste = clean(match.groupdict().get("reste") or "")
            return serie, num, reste
    return title, None, ""


def numero_int(numero: str | None) -> int | None:
    """Numéro entier d'un tome, ou None (« HS 1 », « 12.5 »…)."""
    if numero is None:
        return None
    text = str(numero).strip()
    return int(text) if text.isdigit() else None


def numero_sort_key(numero: str | None) -> tuple:
    """Clé de tri : numéros entiers, puis décimaux, puis le reste."""
    text = str(numero or "").strip()
    if text.isdigit():
        return (0, float(text), text)
    try:
        return (0, float(text.replace(",", ".")), text)
    except ValueError:
        return (1, 0.0, normalize(text))
