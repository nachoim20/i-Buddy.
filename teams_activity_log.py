"""Lee en memoria el contador agregado que escribe el cliente de Teams."""

import os
from pathlib import Path
import re


_WINDOW = 256 * 1024
_COUNTS = re.compile(
    rb"^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d[.\d:+Z-]*[ \t]+0x[\da-f]+ <INFO> "
    rb"[^\r\n]{0,280}?\btotal number of [^\r\n]{0,240}?"
    rb"\bunread notification count:[ \t]*(\d{1,6})(?!\d)",
    re.IGNORECASE | re.MULTILINE,
)


class TeamsActivityCounter:
    def __init__(self, directory=None):
        self.directory = directory or (
            Path(os.environ["LOCALAPPDATA"]) / "Packages" / "MSTeams_8wekyb3d8bbwe"
            / "LocalCache" / "Microsoft" / "MSTeams" / "Logs"
        )
        self._path = None
        self._offset = 0
        self._count = None
        self.available = False

    def increased(self):
        latest = max(self.directory.glob("MSTeams_*.log"), default=None)
        if latest is None:
            self.available = False
            return False

        changed = False
        if self._path is not None and latest != self._path:
            try:
                changed = self._read(self._path)
            except FileNotFoundError:
                pass
        first = self._path is None
        current = self._read(latest)
        self.available = self._count is not None
        return not first and (changed or current)

    def _read(self, path):
        with path.open("rb") as log:
            size = os.fstat(log.fileno()).st_size
            offset = self._offset if path == self._path and self._offset <= size else 0
            if size - offset > _WINDOW:
                log.seek(size - _WINDOW)
                log.readline(_WINDOW)
                offset = log.tell()
            log.seek(offset)
            data = log.read(_WINDOW)

        complete = data.rfind(b"\n") + 1
        self._path = path
        self._offset = offset + complete
        increased = False
        for match in _COUNTS.finditer(data, 0, complete):
            count = int(match[1])
            if self._count is not None and count > self._count:
                increased = True
            self._count = count
        return increased
