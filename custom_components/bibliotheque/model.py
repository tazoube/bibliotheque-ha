"""Modèle de la bibliothèque : séries, éditions, tomes, emplacements.

Pur Python (aucun import de Home Assistant) pour pouvoir être testé seul.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import uuid

from .const import STATUT_ENVIE, STATUT_POSSEDE, STATUTS, TYPES
from .textutil import (
    clean,
    match_score,
    normalize,
    normalize_isbn,
    numero_int,
    numero_sort_key,
    tokens,
)


class BibliothequeError(Exception):
    """Erreur métier, avec un code lisible par le panneau."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: Any, max_len: int = 500) -> str:
    return clean(value)[:max_len] if value not in (None, "") else ""


def _url(value: Any) -> str:
    """Adresse d'image : seulement les espaces retirés (garder « / » et « . »)."""
    return str(value or "").strip()[:1000]


def _opt_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as err:
        raise BibliothequeError("invalide", f"Nombre invalide : {value}") from err
    if number < 0 or number > 10000:
        raise BibliothequeError("invalide", f"Nombre hors limites : {value}")
    return number


def empty_data() -> dict[str, list]:
    return {
        "personnes": [], "univers": [], "series": [], "editions": [], "volumes": [], "locations": [],
        "couvertures_rejetees": [],
    }


class Library:
    """Collection en mémoire, sérialisable en JSON."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        base = empty_data()
        if data:
            for key in base:
                base[key] = list(data.get(key) or [])
        self.data = base
        self._migrate()

    def _migrate(self) -> None:
        """Données d'une version antérieure : chaque série reçoit un univers."""
        for serie in self.data["series"]:
            serie.setdefault("personne_id", None)
            if not serie.get("univers_id") or not self._find("univers", serie["univers_id"]):
                serie["univers_id"] = self._univers_for(serie["nom"])["id"]
            if "emplacement_id" not in serie:
                # Emplacement le plus fréquent parmi ses tomes (versions < 0.5).
                counts: dict[str, int] = {}
                for vol in self._volumes_of_series(serie["id"]):
                    if vol.get("emplacement_id"):
                        counts[vol["emplacement_id"]] = counts.get(vol["emplacement_id"], 0) + 1
                serie["emplacement_id"] = max(counts, key=counts.get) if counts else None
                self._spread_location(serie)

    def _volumes_of_series(self, serie_id: str) -> list[dict]:
        ids = {e["id"] for e in self.data["editions"] if e["serie_id"] == serie_id}
        return [v for v in self.data["volumes"] if v["edition_id"] in ids]

    def _spread_location(self, serie: dict) -> None:
        """Tous les tomes d'une série sont rangés au même endroit qu'elle."""
        if serie.get("emplacement_id"):
            for vol in self._volumes_of_series(serie["id"]):
                vol["emplacement_id"] = serie["emplacement_id"]

    def serie_of_edition(self, edition_id: str) -> dict | None:
        edition = self._find("editions", edition_id) or {}
        return self._find("series", edition.get("serie_id"))

    def _univers_for(self, nom: str) -> dict:
        """Univers de ce nom, créé s'il n'existe pas."""
        wanted = normalize(nom)
        found = next((u for u in self.data["univers"] if normalize(u["nom"]) == wanted), None)
        if found:
            return found
        return self.save_univers({"nom": nom})

    # ------------------------------------------------------------ accès

    def _find(self, kind: str, item_id: str | None) -> dict | None:
        if not item_id:
            return None
        return next((x for x in self.data[kind] if x["id"] == item_id), None)

    def _get(self, kind: str, item_id: str | None, label: str) -> dict:
        item = self._find(kind, item_id)
        if item is None:
            raise BibliothequeError("introuvable", f"{label} introuvable")
        return item

    def series(self, serie_id: str) -> dict:
        return self._get("series", serie_id, "Série")

    def edition(self, edition_id: str) -> dict:
        return self._get("editions", edition_id, "Édition")

    def volume(self, volume_id: str) -> dict:
        return self._get("volumes", volume_id, "Tome")

    def location(self, location_id: str) -> dict:
        return self._get("locations", location_id, "Emplacement")

    def personne(self, personne_id: str) -> dict:
        return self._get("personnes", personne_id, "Personne")

    def univers(self, univers_id: str) -> dict:
        return self._get("univers", univers_id, "Univers")

    def editions_of(self, serie_id: str) -> list[dict]:
        return [e for e in self.data["editions"] if e["serie_id"] == serie_id]

    def volumes_of(self, edition_id: str) -> list[dict]:
        return [v for v in self.data["volumes"] if v["edition_id"] == edition_id]

    def find_series_by_name(self, name: str) -> dict | None:
        wanted = normalize(name)
        if not wanted:
            return None
        return next((s for s in self.data["series"] if normalize(s["nom"]) == wanted), None)

    def find_volume_by_isbn(self, isbn: str | None) -> dict | None:
        isbn = normalize_isbn(isbn)
        if not isbn:
            return None
        return next((v for v in self.data["volumes"] if v.get("isbn") == isbn), None)

    # ------------------------------------------------------------ séries

    def save_series(self, payload: dict[str, Any]) -> dict:
        nom = _text(payload.get("nom"), 300)
        if not nom:
            raise BibliothequeError("invalide", "Le nom de la série est obligatoire")
        type_ = payload.get("type") or "autre"
        if type_ not in TYPES:
            raise BibliothequeError("invalide", f"Type inconnu : {type_}")
        existing = self._find("series", payload.get("id")) if payload.get("id") else None
        if "personne_id" in payload:
            personne_id = payload.get("personne_id") or None
        else:
            personne_id = existing.get("personne_id") if existing else None
        if personne_id:
            self.personne(personne_id)
        univers_id = payload.get("univers_id") or None
        if univers_id:
            self.univers(univers_id)
        elif _text(payload.get("univers_nom"), 200):
            univers_id = self._univers_for(_text(payload.get("univers_nom"), 200))["id"]
        elif existing and existing.get("univers_id"):
            univers_id = existing["univers_id"]
        else:
            univers_id = self._univers_for(nom)["id"]
        fields = {
            "nom": nom,
            "type": type_,
            "personne_id": personne_id,
            "univers_id": univers_id,
            "auteurs": _text(payload.get("auteurs"), 500),
            "notes": _text(payload.get("notes"), 2000),
            "lien": _url(payload["lien"]) if "lien" in payload else (existing or {}).get("lien", ""),
            "emplacement_id": self._location_field(payload, existing),
            # Collection en envie : série à commencer / compléter
            "envie": bool(payload["envie"]) if "envie" in payload else bool((existing or {}).get("envie")),
        }
        if payload.get("id"):
            serie = self.series(payload["id"])
            serie.update(fields)
            self._spread_location(serie)
            return serie
        serie = {"id": _new_id(), **fields, "ajoute_le": _now()}
        self.data["series"].append(serie)
        return serie

    def _location_field(self, payload: dict, existing: dict | None) -> str | None:
        if "emplacement_id" not in payload:
            return (existing or {}).get("emplacement_id")
        location_id = payload.get("emplacement_id") or None
        if location_id:
            self.location(location_id)
        return location_id

    def delete_series(self, serie_id: str) -> None:
        self.series(serie_id)
        for edition in list(self.editions_of(serie_id)):
            self.delete_edition(edition["id"])
        univers_id = self.series(serie_id).get("univers_id")
        self.data["series"] = [s for s in self.data["series"] if s["id"] != serie_id]
        if univers_id and not any(s.get("univers_id") == univers_id for s in self.data["series"]):
            self.data["univers"] = [u for u in self.data["univers"] if u["id"] != univers_id]

    # ------------------------------------------------------------ éditions

    def save_edition(self, payload: dict[str, Any]) -> dict:
        nom = _text(payload.get("nom"), 200) or "Originale"
        fields = {
            "nom": nom,
            "editeur": _text(payload.get("editeur"), 200),
            "tomes_parus": _opt_int(payload.get("tomes_parus")),
            "terminee": bool(payload.get("terminee")),
        }
        if payload.get("id"):
            edition = self.edition(payload["id"])
            if payload.get("serie_id") and payload["serie_id"] != edition["serie_id"]:
                self.series(payload["serie_id"])
                edition["serie_id"] = payload["serie_id"]
            edition.update(fields)
            return edition
        serie = self.series(payload.get("serie_id"))
        edition = {"id": _new_id(), "serie_id": serie["id"], **fields, "ajoute_le": _now()}
        self.data["editions"].append(edition)
        return edition

    def delete_edition(self, edition_id: str) -> None:
        self.edition(edition_id)
        self.data["volumes"] = [v for v in self.data["volumes"] if v["edition_id"] != edition_id]
        for vol in self.data["volumes"]:
            if (vol.get("contient") or {}).get("edition_id") == edition_id:
                vol["contient"] = None
        self.data["editions"] = [e for e in self.data["editions"] if e["id"] != edition_id]

    # ------------------------------------------------------------ tomes

    def _contient(self, value: Any) -> dict | None:
        if not value:
            return None
        if not isinstance(value, dict):
            raise BibliothequeError("invalide", "Contenu d'intégrale invalide")
        edition_id = value.get("edition_id")
        de = _opt_int(value.get("de"))
        a = _opt_int(value.get("a"))
        if not edition_id or de is None or a is None:
            return None
        self.edition(edition_id)
        if a < de:
            de, a = a, de
        if a - de > 2000:
            raise BibliothequeError("invalide", "Plage de tomes trop grande")
        return {"edition_id": edition_id, "de": de, "a": a}

    def save_volume(self, payload: dict[str, Any], allow_duplicate: bool = False) -> dict:
        statut = payload.get("statut") or STATUT_POSSEDE
        if statut not in STATUTS:
            raise BibliothequeError("invalide", f"Statut inconnu : {statut}")
        raw_isbn = payload.get("isbn")
        isbn = normalize_isbn(raw_isbn) if raw_isbn else None
        if raw_isbn and not isbn:
            raise BibliothequeError("invalide", f"ISBN invalide : {raw_isbn}")
        location_id = payload.get("emplacement_id") or None
        target_edition = payload.get("edition_id") or (self._find("volumes", payload.get("id")) or {}).get("edition_id")
        serie = self.serie_of_edition(target_edition) if target_edition else None
        if serie and serie.get("emplacement_id"):
            location_id = serie["emplacement_id"]  # rangé avec sa série
        if location_id:
            self.location(location_id)
        fields = {
            "numero": _text(payload.get("numero"), 30),
            "titre": _text(payload.get("titre"), 300),
            "isbn": isbn,
            "couverture": _url(payload.get("couverture")),
            "annee": _text(payload.get("annee"), 10),
            "auteurs": _text(payload.get("auteurs"), 500),
            "emplacement_id": location_id,
            "statut": statut,
            "contient": self._contient(payload.get("contient")),
            "notes": _text(payload.get("notes"), 2000),
            "couverture_cherchee": bool(payload.get("couverture_cherchee")),
            "couverture_sha1": payload.get("couverture_sha1") or None,
        }
        existing = self.find_volume_by_isbn(isbn) if isbn else None
        if payload.get("id"):
            volume = self.volume(payload["id"])
            if existing and existing["id"] != volume["id"] and not allow_duplicate:
                raise BibliothequeError("doublon", "Un autre tome a déjà cet ISBN")
            if payload.get("edition_id") and payload["edition_id"] != volume["edition_id"]:
                self.edition(payload["edition_id"])
                volume["edition_id"] = payload["edition_id"]
            if fields["couverture"] != volume.get("couverture") or fields["isbn"] != volume.get("isbn"):
                fields["couverture_cherchee"] = False
                fields["couverture_sha1"] = None
            if fields["statut"] == STATUT_POSSEDE and volume.get("statut") == STATUT_ENVIE:
                volume["ajoute_le"] = _now()
            volume.update(fields)
            return volume
        if existing and not allow_duplicate:
            raise BibliothequeError("doublon", "Ce livre (même ISBN) est déjà dans la bibliothèque")
        edition = self.edition(payload.get("edition_id"))
        volume = {"id": _new_id(), "edition_id": edition["id"], **fields, "ajoute_le": _now()}
        self.data["volumes"].append(volume)
        return volume

    def delete_volume(self, volume_id: str) -> None:
        self.volume(volume_id)
        self.data["volumes"] = [v for v in self.data["volumes"] if v["id"] != volume_id]

    def set_statut(self, volume_id: str, statut: str) -> dict:
        volume = self.volume(volume_id)
        payload = {**volume, "statut": statut}
        return self.save_volume(payload, allow_duplicate=True)

    # ------------------------------------------------------------ personnes

    def save_personne(self, payload: dict[str, Any]) -> dict:
        nom = _text(payload.get("nom"), 100)
        if not nom:
            raise BibliothequeError("invalide", "Le nom de la personne est obligatoire")
        same = next(
            (p for p in self.data["personnes"]
             if normalize(p["nom"]) == normalize(nom) and p["id"] != payload.get("id")),
            None,
        )
        if same:
            raise BibliothequeError("doublon", f"« {nom} » existe déjà")
        if payload.get("id"):
            personne = self.personne(payload["id"])
            personne["nom"] = nom
            return personne
        personne = {"id": _new_id(), "nom": nom}
        self.data["personnes"].append(personne)
        return personne

    def delete_personne(self, personne_id: str) -> None:
        self.personne(personne_id)
        for serie in self.data["series"]:
            if serie.get("personne_id") == personne_id:
                serie["personne_id"] = None
        self.data["personnes"] = [p for p in self.data["personnes"] if p["id"] != personne_id]

    # ------------------------------------------------------------ univers

    def save_univers(self, payload: dict[str, Any]) -> dict:
        nom = _text(payload.get("nom"), 200)
        if not nom:
            raise BibliothequeError("invalide", "Le nom de l'univers est obligatoire")
        same = next(
            (u for u in self.data["univers"]
             if normalize(u["nom"]) == normalize(nom) and u["id"] != payload.get("id")),
            None,
        )
        if same:
            raise BibliothequeError("doublon", f"L'univers « {nom} » existe déjà")
        if payload.get("id"):
            univers = self.univers(payload["id"])
            univers["nom"] = nom
            return univers
        univers = {"id": _new_id(), "nom": nom}
        self.data["univers"].append(univers)
        return univers

    def delete_univers(self, univers_id: str) -> None:
        self.univers(univers_id)
        used = [s["nom"] for s in self.data["series"] if s.get("univers_id") == univers_id]
        if used:
            raise BibliothequeError(
                "utilise", "Univers encore utilisé par : " + ", ".join(used[:5])
            )
        self.data["univers"] = [u for u in self.data["univers"] if u["id"] != univers_id]

    # ------------------------------------------------------------ emplacements

    def save_location(self, payload: dict[str, Any]) -> dict:
        piece = _text(payload.get("piece"), 100)
        etagere = _text(payload.get("etagere"), 100)
        if not piece and not etagere:
            raise BibliothequeError("invalide", "Indique au moins une pièce ou une étagère")
        fields = {"piece": piece, "etagere": etagere}
        if payload.get("id"):
            location = self.location(payload["id"])
            location.update(fields)
            return location
        location = {"id": _new_id(), **fields}
        self.data["locations"].append(location)
        return location

    def delete_location(self, location_id: str) -> None:
        self.location(location_id)
        for vol in self.data["volumes"]:
            if vol.get("emplacement_id") == location_id:
                vol["emplacement_id"] = None
        for serie in self.data["series"]:
            if serie.get("emplacement_id") == location_id:
                serie["emplacement_id"] = None
        self.data["locations"] = [x for x in self.data["locations"] if x["id"] != location_id]

    # ------------------------------------------------------------ ajout guidé

    def add_book(self, payload: dict[str, Any]) -> dict:
        """Ajoute un livre en créant la série et l'édition si besoin.

        payload : serie_id ou serie_nom (+ type, auteurs), edition_id ou
        edition_nom (+ editeur, tomes_parus), et les champs du tome.
        """
        serie_id = payload.get("serie_id")
        if serie_id:
            serie = self.series(serie_id)
        else:
            nom = payload.get("serie_nom") or payload.get("titre")
            serie = self.find_series_by_name(nom or "")
            if serie is None:
                serie = self.save_series(
                    {
                        "nom": nom,
                        "type": payload.get("type") or "autre",
                        "auteurs": payload.get("auteurs"),
                        "personne_id": payload.get("personne_id"),
                        "univers_id": payload.get("univers_id"),
                        "univers_nom": payload.get("univers_nom"),
                        "emplacement_id": payload.get("emplacement_id"),
                        # Série créée par une envie : toute la collection est en envie
                        "envie": payload.get("statut") == STATUT_ENVIE,
                    }
                )
        if not serie.get("emplacement_id") and payload.get("emplacement_id"):
            serie["emplacement_id"] = self.location(payload["emplacement_id"])["id"]
            self._spread_location(serie)
        edition_id = payload.get("edition_id")
        if edition_id:
            edition = self.edition(edition_id)
            if edition["serie_id"] != serie["id"]:
                raise BibliothequeError("invalide", "Cette édition n'appartient pas à la série")
        else:
            wanted = normalize(payload.get("edition_nom") or "Originale")
            edition = next(
                (e for e in self.editions_of(serie["id"]) if normalize(e["nom"]) == wanted),
                None,
            )
            if edition is None:
                edition = self.save_edition(
                    {
                        "serie_id": serie["id"],
                        "nom": payload.get("edition_nom") or "Originale",
                        "editeur": payload.get("editeur"),
                        "tomes_parus": payload.get("tomes_parus"),
                    }
                )
            elif payload.get("editeur") and not edition.get("editeur"):
                edition["editeur"] = _text(payload.get("editeur"), 200)
        volume_payload = {
            k: payload.get(k)
            for k in (
                "numero", "titre", "isbn", "couverture", "annee", "auteurs",
                "emplacement_id", "statut", "contient", "notes",
            )
        }
        volume_payload["edition_id"] = edition["id"]
        placeholder = None if payload.get("forcer") else self._placeholder_for(edition["id"], volume_payload)
        if placeholder is not None:
            # Le tome existait déjà sans ISBN (« Je l'ai », complété en ligne) : on le complète.
            merged = {**placeholder}
            for key, value in volume_payload.items():
                if key in ("statut", "isbn") or (value not in (None, "") and not placeholder.get(key)):
                    merged[key] = value
            merged["statut"] = volume_payload.get("statut") or STATUT_POSSEDE
            merged.pop("isbn_ref", None)
            placeholder.pop("isbn_ref", None)
            volume = self.save_volume(merged)
            return {"serie": serie, "edition": edition, "volume": volume, "complete": True}
        volume = self.save_volume(volume_payload, allow_duplicate=bool(payload.get("forcer")))
        return {"serie": serie, "edition": edition, "volume": volume}

    def _placeholder_for(self, edition_id: str, payload: dict) -> dict | None:
        """Tome sans ISBN de même numéro dans l'édition, à compléter plutôt que dupliquer."""
        if not payload.get("isbn"):
            return None
        num = numero_int(payload.get("numero"))
        if num is None:
            return None
        return next(
            (v for v in self.volumes_of(edition_id)
             if not v.get("isbn") and numero_int(v.get("numero")) == num and not v.get("contient")),
            None,
        )

    def empty_volumes_of_series(self, serie_id: str) -> list[dict]:
        """Tomes numérotés sans titre ni ISBN (créés avec « Je l'ai » ou « Envie »)."""
        self.series(serie_id)
        ids = {e["id"] for e in self.editions_of(serie_id)}
        return [
            v for v in self.data["volumes"]
            if v["edition_id"] in ids and not v.get("isbn") and not v.get("titre")
            and not v.get("contient") and numero_int(v.get("numero")) is not None
        ]

    def fill_volume(self, volume_id: str, cand: dict, with_isbn: bool) -> dict:
        """Remplit les champs VIDES d'un tome avec un résultat en ligne.

        with_isbn=False : l'ISBN du résultat ne sert qu'à trouver la couverture
        (isbn_ref) ; le vrai ISBN sera posé quand le livre sera scanné.
        """
        volume = self.volume(volume_id)
        isbn = normalize_isbn(cand.get("isbn") or "") if cand.get("isbn") else None
        if isbn and with_isbn and not volume.get("isbn"):
            other = self.find_volume_by_isbn(isbn)
            if other and other["id"] != volume["id"]:
                raise BibliothequeError("doublon", "Un autre tome a déjà cet ISBN")
        for key, size in (("titre", 300), ("annee", 10), ("auteurs", 500)):
            value = _text(cand.get(key), size)
            if value and not volume.get(key):
                volume[key] = value
        if isbn and not volume.get("isbn"):
            if with_isbn:
                volume["isbn"] = isbn
                volume.pop("isbn_ref", None)
            else:
                volume["isbn_ref"] = isbn
            if not volume.get("couverture"):
                volume["couverture_cherchee"] = False
                volume["couverture_sha1"] = None
        edition = self.edition(volume["edition_id"])
        if cand.get("editeur") and not edition.get("editeur"):
            edition["editeur"] = _text(cand.get("editeur"), 200)
        return volume

    # ------------------------------------------------------------ calculs

    def owned_numbers(self) -> dict[str, set[int]]:
        """Numéros entiers possédés par édition, intégrales comprises."""
        owned: dict[str, set[int]] = {e["id"]: set() for e in self.data["editions"]}
        for vol in self.data["volumes"]:
            if vol.get("statut") != STATUT_POSSEDE:
                continue
            num = numero_int(vol.get("numero"))
            if num is not None:
                owned.setdefault(vol["edition_id"], set()).add(num)
            contient = vol.get("contient")
            if contient:
                owned.setdefault(contient["edition_id"], set()).update(
                    range(contient["de"], contient["a"] + 1)
                )
        return owned

    def missing(self) -> dict[str, list[int]]:
        """Tomes manquants par édition.

        Avec le nombre de tomes parus : de 1 à ce nombre. Sans : les trous
        entre 1 et le plus grand numéro possédé.
        """
        owned = self.owned_numbers()
        result: dict[str, list[int]] = {}
        for edition in self.data["editions"]:
            have = owned.get(edition["id"], set())
            top = edition.get("tomes_parus") or 0
            if not top and have and max(have) <= 100:
                # Sans nombre de tomes parus : les trous jusqu'au plus grand numéro,
                # sauf pour les numéros de collection (Folio junior n° 1960…).
                top = max(have)
            result[edition["id"]] = [n for n in range(1, top + 1) if n not in have]
        return result

    def wish_missing(self, edition_id: str) -> list[dict]:
        """Ajoute aux envies tous les tomes manquants d'une édition."""
        edition = self.edition(edition_id)
        already = {numero_int(v.get("numero")) for v in self.volumes_of(edition["id"])}
        added = []
        for num in self.missing().get(edition["id"], []):
            if num in already:
                continue  # déjà en envie
            added.append(self.save_volume(
                {"edition_id": edition["id"], "numero": str(num), "statut": STATUT_ENVIE}
            ))
        if not added:
            raise BibliothequeError("invalide", "Aucun tome manquant à ajouter (indique le nombre de tomes parus)")
        return added

    def wished_numbers(self) -> dict[str, set[str]]:
        wished: dict[str, set[str]] = {}
        for vol in self.data["volumes"]:
            if vol.get("statut") == STATUT_ENVIE:
                wished.setdefault(vol["edition_id"], set()).add(str(vol.get("numero") or ""))
        return wished

    def stats(self) -> dict[str, int]:
        volumes = self.data["volumes"]
        missing = self.missing()
        return {
            "livres": sum(1 for v in volumes if v.get("statut") == STATUT_POSSEDE),
            "envies": sum(1 for v in volumes if v.get("statut") == STATUT_ENVIE),
            "collections_envie": sum(1 for s in self.data["series"] if s.get("envie")),
            "series": len(self.data["series"]),
            "editions": len(self.data["editions"]),
            "manquants": sum(len(m) for m in missing.values()),
            "emplacements": len(self.data["locations"]),
            "univers": len(self.data["univers"]),
        }

    def books_per_person(self) -> dict[str, int]:
        """Livres possédés par personne (« Sans propriétaire » si aucune)."""
        names = {p["id"]: p["nom"] for p in self.data["personnes"]}
        owner = {s["id"]: names.get(s.get("personne_id"), "Sans propriétaire") for s in self.data["series"]}
        serie_of = {e["id"]: e["serie_id"] for e in self.data["editions"]}
        result: dict[str, int] = {}
        for vol in self.data["volumes"]:
            if vol.get("statut") != STATUT_POSSEDE:
                continue
            name = owner.get(serie_of.get(vol["edition_id"]), "Sans propriétaire")
            result[name] = result.get(name, 0) + 1
        return result

    def recent(self, limit: int = 10) -> list[dict]:
        owned = [v for v in self.data["volumes"] if v.get("statut") == STATUT_POSSEDE]
        owned.sort(key=lambda v: v.get("ajoute_le") or "", reverse=True)
        return owned[:limit]

    def describe_volume(self, volume: dict) -> str:
        edition = self._find("editions", volume["edition_id"]) or {}
        serie = self._find("series", edition.get("serie_id")) or {}
        parts = [serie.get("nom") or "?"]
        if volume.get("numero"):
            parts.append(f"T.{volume['numero']}")
        label = " ".join(parts)
        if volume.get("titre") and normalize(volume["titre"]) != normalize(serie.get("nom")):
            label += f" – {volume['titre']}"
        if edition.get("nom") and normalize(edition["nom"]) != "originale":
            label += f" ({edition['nom']})"
        return label

    def sorted_volumes(self, edition_id: str) -> list[dict]:
        return sorted(self.volumes_of(edition_id), key=lambda v: numero_sort_key(v.get("numero")))

    def snapshot(self) -> dict[str, Any]:
        """Données complètes + calculs, pour le panneau et la carte."""
        missing = self.missing()
        return {
            **self.data,
            "manquants": missing,
            "stats": self.stats(),
        }

    # ------------------------------------------------------------ recherche locale

    def search(self, query: str, limit: int = 30) -> list[dict]:
        """Recherche tolérante dans la collection, regroupée par série."""
        q_words = tokens(query)
        if not q_words:
            return []
        results = []
        for serie in self.data["series"]:
            editions = self.editions_of(serie["id"])
            univers = self._find("univers", serie.get("univers_id")) or {}
            personne = self._find("personnes", serie.get("personne_id")) or {}
            serie_text = " ".join(
                [serie["nom"], serie.get("auteurs", ""), serie.get("type", ""),
                 univers.get("nom", ""), personne.get("nom", "")]
                + [f"{e['nom']} {e.get('editeur', '')}" for e in editions]
            )
            best = match_score(q_words, serie_text)
            hits = []
            for edition in editions:
                for vol in self.volumes_of(edition["id"]):
                    vol_text = " ".join(
                        str(x or "")
                        for x in (
                            serie_text, vol.get("titre"), vol.get("auteurs"),
                            vol.get("numero"), vol.get("isbn"), vol.get("annee"),
                        )
                    )
                    score = match_score(q_words, vol_text)
                    if vol.get("isbn") and normalize_isbn(query) == vol["isbn"]:
                        score = 1.0
                    if score >= 0.6:
                        hits.append({"volume_id": vol["id"], "score": round(score, 3)})
                    best = max(best, score)
            if best >= 0.6:
                hits.sort(key=lambda h: h["score"], reverse=True)
                results.append({"serie_id": serie["id"], "score": round(best, 3), "tomes": hits[:20]})
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:limit]
