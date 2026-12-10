"""Read Teams toast and badge metadata from the local Windows notification store."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET

from teams_events import TEAMS_APP_ID


_FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)
_TOAST_HEADER = re.compile(r"^(?:<\?xml[^>]*\?>\s*)?(<toast\b[^>]*>)", re.IGNORECASE)


@dataclass(frozen=True)
class StoredNotification:
    id: int
    creation_time: datetime
    kind: str


def toast_kind(payload):
    if not payload:
        return "notificacion"
    if isinstance(payload, bytes):
        encoding = "utf-16" if payload.startswith((b"\xff\xfe", b"\xfe\xff")) else (
            "utf-16-le" if payload.startswith(b"<\x00") else "utf-8-sig"
        )
        payload = payload.decode(encoding, errors="replace")
    header = _TOAST_HEADER.match(payload.lstrip())
    if header:
        try:
            tag = header[1]
            element = ET.fromstring(tag if tag.endswith("/>") else tag + "</toast>")
            if element.get("scenario", "").casefold() == "incomingcall":
                return "llamada"
        except ET.ParseError:
            pass
    return "notificacion"


def badge_value(payload):
    try:
        root = ET.fromstring(payload)
    except (ET.ParseError, TypeError, ValueError):
        return 0
    if root.tag != "badge":
        return 0
    value = root.get("value", "none").lower()
    if value.isascii() and value.isdecimal():
        return int(value)
    if value in {"newmessage", "alert", "attention", "alarm"}:
        return value
    return 0


class WindowsNotificationStore:
    def __init__(self, path=None):
        self.path = path or (Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows"
                             / "Notifications" / "wpndatabase.db")
        self._last_badge = None

    def snapshot(self):
        sql = """
            SELECT n.Id, n.ArrivalTime, n.Type, substr(n.Payload, 1, 2048)
              FROM NotificationHandler h JOIN Notification n ON n.HandlerId = h.RecordId
             WHERE h.PrimaryId COLLATE NOCASE = ? AND n.Type IN ('toast', 'badge')
             ORDER BY n.ArrivalTime DESC
        """
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=.4)) as db:
            records = db.execute(sql, (TEAMS_APP_ID,)).fetchall()
        current_badge = None
        events = []
        for identifier, arrival, kind, payload in records:
            if kind == "badge":
                if current_badge is None:
                    current_badge = badge_value(payload)
                continue
            if isinstance(arrival, int) and arrival > 0:
                created = _FILETIME_EPOCH + timedelta(microseconds=arrival // 10)
                events.append(StoredNotification(identifier, created, toast_kind(payload)))

        current_badge = 0 if current_badge is None else current_badge
        before = self._last_badge
        self._last_badge = current_badge
        if before is not None and current_badge != before:
            if isinstance(current_badge, int):
                increased = current_badge > before if isinstance(before, int) else False
            else:
                increased = True
            if increased:
                events.append(StoredNotification(-1, datetime.now(timezone.utc), "insignia"))
        return events
