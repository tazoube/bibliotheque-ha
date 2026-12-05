"""Capteurs : nombre de livres, de séries, de tomes manquants et d'envies."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import BibliothequeEntity

SENSORS = {
    # clé: (nom, icône, unité)
    "livres": ("Livres", "mdi:book-multiple", "livres"),
    "series": ("Séries", "mdi:bookshelf", "séries"),
    "manquants": ("Tomes manquants", "mdi:book-alert", "tomes"),
    "envies": ("Envies", "mdi:book-heart", "tomes"),
}


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(BibliothequeSensor(entry, key) for key in SENSORS)


class BibliothequeSensor(BibliothequeEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry, key: str) -> None:
        name, icon, unit = SENSORS[key]
        super().__init__(entry, key, name)
        self._key = key
        self._attr_icon = icon
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self) -> int:
        return self.library.stats()[self._key]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        lib = self.library
        if self._key == "livres":
            return {
                "derniers_ajouts": [lib.describe_volume(v) for v in lib.recent(5)],
                "editions": lib.stats()["editions"],
                "par_personne": lib.books_per_person(),
            }
        if self._key == "manquants":
            missing = lib.missing()
            detail = {}
            for edition in lib.data["editions"]:
                nums = missing.get(edition["id"])
                if not nums:
                    continue
                serie = lib._find("series", edition["serie_id"]) or {}
                label = serie.get("nom", "?")
                if edition["nom"].lower() != "originale":
                    label += f" ({edition['nom']})"
                detail[label] = _ranges(nums)
            return {"detail": detail}
        return None


def _ranges(numbers: list[int]) -> str:
    """[1,2,3,5] -> « 1-3, 5 »."""
    parts: list[str] = []
    start = prev = None
    for n in numbers:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            parts.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = n
    if start is not None:
        parts.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(parts)
