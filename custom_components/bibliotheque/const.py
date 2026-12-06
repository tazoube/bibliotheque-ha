"""Constantes de l'intégration Bibliothèque."""

from __future__ import annotations

DOMAIN = "bibliotheque"
NAME = "Bibliothèque"
VERSION = "0.5.1"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

URL_BASE = "/bibliotheque_static"
PANEL_URL_PATH = "bibliotheque"
PANEL_COMPONENT = "bibliotheque-panel"
PANEL_ICON = "mdi:bookshelf"

SIGNAL_UPDATED = f"{DOMAIN}_updated"

USER_AGENT = "HomeAssistant-Bibliotheque/0.1 (+https://github.com/tazoube/bibliotheque-ha)"

TYPES = ["bd", "manga", "comics", "roman", "autre"]
STATUT_POSSEDE = "possede"
STATUT_ENVIE = "envie"
STATUTS = [STATUT_POSSEDE, STATUT_ENVIE]
