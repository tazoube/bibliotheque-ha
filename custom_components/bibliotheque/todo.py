"""Liste « Envies » : les tomes à acheter."""

from __future__ import annotations

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import STATUT_ENVIE, STATUT_POSSEDE
from .entity import BibliothequeEntity
from .model import BibliothequeError
from .textutil import numero_sort_key, parse_series_title


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([EnviesTodo(entry)])


class EnviesTodo(BibliothequeEntity, TodoListEntity):
    """Chaque envie est un tome ; le cocher le passe en « possédé »."""

    _attr_icon = "mdi:book-heart"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, entry) -> None:
        super().__init__(entry, "envies_liste", "Envies")

    @property
    def todo_items(self) -> list[TodoItem]:
        lib = self.library
        wishes = [v for v in lib.data["volumes"] if v.get("statut") == STATUT_ENVIE]
        wishes.sort(key=lambda v: (lib.describe_volume(v).lower(), numero_sort_key(v.get("numero"))))
        return [
            TodoItem(summary=lib.describe_volume(v), uid=v["id"], status=TodoItemStatus.NEEDS_ACTION)
            for v in wishes
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        serie, numero, titre = parse_series_title(item.summary or "")
        if not serie:
            raise ServiceValidationError("Indique au moins le nom de la série")
        try:
            self.library.add_book(
                {"serie_nom": serie, "numero": numero, "titre": titre, "statut": STATUT_ENVIE}
            )
        except BibliothequeError as err:
            raise ServiceValidationError(err.message) from err
        self._entry.runtime_data.changed()

    async def async_update_todo_item(self, item: TodoItem) -> None:
        try:
            if item.status == TodoItemStatus.COMPLETED:
                self.library.set_statut(item.uid, STATUT_POSSEDE)
            elif item.summary:
                volume = self.library.volume(item.uid)
                _, numero, titre = parse_series_title(item.summary)
                if numero is not None:
                    volume["numero"] = numero
                if titre:
                    volume["titre"] = titre
        except BibliothequeError as err:
            raise ServiceValidationError(err.message) from err
        self._entry.runtime_data.changed()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        try:
            for uid in uids:
                if self.library.volume(uid).get("statut") == STATUT_ENVIE:
                    self.library.delete_volume(uid)
        except BibliothequeError as err:
            raise ServiceValidationError(err.message) from err
        self._entry.runtime_data.changed()
