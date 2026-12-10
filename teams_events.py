"""Clasificación local de notificaciones de Teams y animaciones asociadas."""

from datetime import datetime, timedelta, timezone
import re
from unicodedata import normalize

from ibuddy_sequences import BLUE, GREEN, HEART, LEFT, RED, RIGHT, WINGS, Step


TEAMS_PACKAGE = "msteams_8wekyb3d8bbwe"
TEAMS_APP_ID = "MSTeams_8wekyb3d8bbwe!MSTeams"
HINTS = (
    ("llamada", re.compile(r"^(?:llamada entrante|incoming (?:teams )?call)(?:$|[ :·–-])")),
    ("mencion", re.compile(r"^(?:mencion directa|nueva mencion|direct mention|new mention|"
                          r"you were mentioned)(?:$|[ :·–-])|(?: te menciono| mentioned you)[.!]?$")),
    ("reaccion", re.compile(r"^(?:nueva reaccion|reaccion a tu mensaje|new reaction|reaction to your message)"
                            r"(?:$|[ :·–-])|(?: reacciono a tu mensaje| reacted to your message)[.!]?$")),
)
MESSAGE_ALERTS = ("actividad", "insignia", "notificacion", "mensaje")
VIOLET = RED | BLUE
MESSAGE_DANCE = (
    Step("Giro a la izquierda en violeta", VIOLET | LEFT.outputs, .15),
    Step("Giro a la derecha en violeta", VIOLET | RIGHT.outputs, .15),
    Step("Alas arriba en violeta", VIOLET | WINGS[0].outputs, .15),
    Step("Alas abajo en violeta", VIOLET | WINGS[1].outputs, .15),
    Step("Destello violeta y corazón", VIOLET | HEART, .32),
    Step("Alas arriba en violeta y corazón", VIOLET | HEART | WINGS[0].outputs, .15),
    Step("Alas abajo en violeta", VIOLET | WINGS[1].outputs, .15),
    Step("Destello blanco", RED | GREEN | BLUE, .24),
    Step("Cierre violeta y corazón", VIOLET | HEART, .95),
)
ANIMATIONS = {
    **dict.fromkeys(MESSAGE_ALERTS, MESSAGE_DANCE),
    "reaccion": (Step("Reacción de Teams", RED | BLUE | HEART, 0.55),),
    "mencion": (Step("Mención de Teams", RED | GREEN | HEART, 0.65),),
    "llamada": (
        Step("Giro a la izquierda, cian y corazón", GREEN | BLUE | HEART | LEFT.outputs, .18),
        Step("Giro a la derecha en magenta", RED | BLUE | RIGHT.outputs, .18),
        Step("Alas arriba, azul y corazón", BLUE | HEART | WINGS[0].outputs, .15),
        Step("Alas abajo en verde", GREEN | WINGS[1].outputs, .15),
        Step("Destello amarillo y corazón", RED | GREEN | HEART, .26),
        Step("Destello rojo", RED, .22),
        Step("Alas arriba, blanco y corazón", RED | GREEN | BLUE | HEART | WINGS[0].outputs, .15),
        Step("Alas abajo en cian", GREEN | BLUE | WINGS[1].outputs, .15),
        Step("Destello violeta y corazón", VIOLET | HEART, .26),
        Step("Destello blanco", RED | GREEN | BLUE, .22),
    ),
}
PRIORITY = {kind: rank for rank, kind in enumerate(ANIMATIONS)}


def is_teams(app_id, family):
    if family:
        return family.casefold() == TEAMS_PACKAGE
    return app_id.casefold() == TEAMS_APP_ID.casefold()


def classify(title):
    # The title stays in memory. No conversation body is inspected.
    folded = re.sub(r"[\u0300-\u036f]", "", normalize("NFD", title.casefold())).strip()
    return next((kind for kind, pattern in HINTS if pattern.search(folded)), "notificacion")


class NewNotifications:
    """Track identities locally while ignoring the notification history at startup."""

    def __init__(self, now=None):
        self.started = now if now is not None else datetime.now(timezone.utc)
        self.seen = set()

    def fresh(self, items, now=None):
        current = now if now is not None else datetime.now(timezone.utc)
        oldest = max(self.started, current - timedelta(minutes=5))
        self.seen = {key for key in self.seen if key[1] >= oldest}
        result = []
        for item in items:
            key = (item.id, item.creation_time)
            if key[1] >= oldest and key not in self.seen:
                self.seen.add(key)
                result.append(item)
        return result
