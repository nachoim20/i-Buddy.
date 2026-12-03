"""Sirve la demo del i-Buddy y ejecuta sus secuencias de forma local."""

import argparse
import asyncio
from contextlib import nullcontext
import ctypes
from http.client import HTTPConnection, HTTPException
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event, Lock, Thread
from time import sleep
import webbrowser

from ibuddy_hid import OFF, WindowsHid
from ibuddy_sequences import (
    ALL_OFF, BLUE, CELEBRATION, GREEN, HEART, LEFT, MOTOR_PAUSE, MOTORS, RAINBOW,
    RED, RIGHT, WINGS, Step, run_steps,
)
from teams_events import ANIMATIONS, TEAMS_APP_ID
from teams_listener import WindowsNotifications, observe


SCENES = {
    "espectro": RAINBOW,
    "latido": tuple(Step("Corazón encendido" if on else "Corazón apagado",
                         HEART if on else 0, duration)
                    for on, duration in ((True, .20), (False, .16), (True, .32),
                                         (False, .38), (True, .20), (False, .16), (True, .32))),
    "celebracion": CELEBRATION,
    "baile": (
        Step("Paso rojo a la izquierda", RED | LEFT.outputs, .18),
        Step("Paso azul a la derecha", BLUE | RIGHT.outputs, .18),
        Step("Alas con luz cian", GREEN | BLUE | WINGS[0].outputs, .15),
        Step("Alas con luz magenta", RED | BLUE | WINGS[1].outputs, .15),
        Step("Giro amarillo a la izquierda", RED | GREEN | LEFT.outputs, .18),
        Step("Giro verde a la derecha", GREEN | RIGHT.outputs, .18),
        Step("Remate blanco y corazón", RED | GREEN | BLUE | HEART, .65),
    ),
    "aleteo": (
        Step("Alas arriba en magenta", RED | BLUE | WINGS[0].outputs, .15),
        Step("Alas abajo en azul", BLUE | WINGS[1].outputs, .15),
        Step("Alas arriba en cian", GREEN | BLUE | WINGS[0].outputs, .15),
        Step("Alas abajo en verde", GREEN | WINGS[1].outputs, .15),
        Step("Cierre neón", GREEN | BLUE | HEART, .55),
    ),
    "ola": tuple(Step(label, lights, seconds) for label, lights, seconds in (
        ("Ola roja", RED, .37), ("Ola amarilla y corazón", RED | GREEN | HEART, .36),
        ("Ola verde", GREEN, .34), ("Ola cian y corazón", GREEN | BLUE | HEART, .33),
        ("Ola azul", BLUE, .37), ("Ola magenta y corazón", RED | BLUE | HEART, .36),
        ("Remate blanco", RED | GREEN | BLUE, .55),
    )),
}
APPLICATION_ID = "i-buddy-for-teams"
MODES = ("simulacion", "usb")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
}
DEMO_DIRECTORY = Path(__file__).resolve().parent / "demo"


class Cancelled(Exception):
    pass


class Demo:
    def __init__(self):
        self._lock = Lock()
        self._worker = None
        self._cancel = Event()
        self._closing = False
        self._teams_stop = Event()
        self._teams_worker = None
        self._state = dict(application=APPLICATION_ID, busy=False, scene=None, mode=None, outputs=0, step="",
                           progress=0, total=0, reports=0, result=None, error=None,
                           teams_status="desactivado", teams_error=None, teams_event=None,
                           teams_skipped=False,
                           usb_supported=sys.platform == "win32")

    def snapshot(self):
        with self._lock:
            return self._state.copy()

    def start(self, scene, mode):
        with self._lock:
            if self._closing or self._state["busy"]:
                return False
            self._start_locked(scene, mode, SCENES[scene])
        return True

    def stop(self, mode):
        with self._lock:
            if self._state["busy"]:
                self._cancel.set()
            elif not self._closing:
                self._start_locked("apagar", mode, (ALL_OFF,))

    def request_close(self):
        with self._lock:
            self._closing = True
            self._cancel.set()
            self._teams_stop.set()

    def close(self):
        self.request_close()
        with self._lock:
            worker = self._worker
        if worker is not None:
            worker.join()
        if self._teams_worker is not None:
            self._teams_worker.join()

    def watch_teams(self):
        with self._lock:
            self._state["teams_status"] = "iniciando"
            self._teams_worker = Thread(target=self._watch_teams, name="Notificaciones de Teams")
            self._teams_worker.start()

    def _watch_teams(self):
        def ready():
            with self._lock:
                self._state["teams_status"] = "escuchando"

        def accept(kind):
            with self._lock:
                if self._closing:
                    return
                busy = self._state["busy"]
                self._state.update(teams_event=kind, teams_skipped=busy)
                if not busy:
                    self._start_locked(f"teams:{kind}", "usb", ANIMATIONS[kind])

        async def listen():
            await observe(WindowsNotifications(), accept, ready=ready, stopped=self._teams_stop.is_set)

        try:
            asyncio.run(listen())
        except (OSError, RuntimeError) as exc:
            message = str(exc) or "Windows no respondió a la consulta de notificaciones."
            with self._lock:
                self._state.update(teams_status="error", teams_error=message)
            print(f"Teams: {message}", file=sys.stderr, flush=True)

    def _start_locked(self, scene, mode, steps):
        self._cancel = Event()
        self._state.update(busy=True, scene=scene, mode=mode, outputs=0, step="",
                           progress=0, total=len(steps), reports=0, result=None, error=None)
        self._worker = Thread(target=self._run, args=(mode, steps), name="i-Buddy HID")
        self._worker.start()

    def _run(self, mode, steps):
        result = "terminado"
        error = None
        hardware = mode == "usb"
        api = None

        def wait(seconds):
            if self._cancel.wait(seconds):
                raise Cancelled

        def step_started(step):
            wait(0)
            with self._lock:
                self._state.update(step=step.label, progress=self._state["progress"] + 1)

        try:
            if hardware:
                if sys.platform != "win32":
                    raise RuntimeError("El modo USB requiere Windows.")
                api = WindowsHid()
                interface = api.command_interface()
            connection = api.open(interface.path, access=0xC0000000, share=1) if api else nullcontext()
            with connection as handle:
                def send(command):
                    if api:
                        api.send(handle, command)
                    with self._lock:
                        self._state["outputs"] = OFF ^ command
                        if api:
                            self._state["reports"] += 1

                run_steps(send, steps, wait=wait, on_step=step_started)
        except Cancelled:
            result = "detenido"
        except (OSError, RuntimeError) as exc:
            result, error = "error", str(exc)
            print(f"i-Buddy: {exc}", file=sys.stderr, flush=True)
            for note in getattr(exc, "__notes__", ()):
                print(note, file=sys.stderr, flush=True)
        finally:
            # Maintain the motor rest interval even when a sequence is interrupted.
            if hardware and any(step.outputs & MOTORS for step in steps):
                sleep(MOTOR_PAUSE)
            with self._lock:
                self._state.update(busy=False, outputs=0, result=result, error=error)


class DemoServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), DemoHandler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.demo = Demo()

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class DemoHandler(BaseHTTPRequestHandler):
    timeout = 4

    def log_message(self, _format, *_args):
        pass

    def _respond(self, status, body, mime):
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, payload):
        self._respond(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            self._json(HTTPStatus.FORBIDDEN, {"error": "Abrí la dirección local indicada en PowerShell."})
        elif self.path == "/api/state":
            self._json(HTTPStatus.OK, self.server.demo.snapshot())
        elif self.path in ASSETS:
            asset, mime = ASSETS[self.path]
            self._respond(HTTPStatus.OK, (DEMO_DIRECTORY / asset).read_bytes(), mime)
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "Página inexistente."})

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != self.server.origin):
            self._json(HTTPStatus.FORBIDDEN, {"error": "La demo solo acepta órdenes de su propia página."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 1024:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError
        except (ValueError, OSError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "Solicitud inválida."})
            return

        if self.path == "/api/exit":
            self.server.demo.request_close()
            try:
                self._json(HTTPStatus.ACCEPTED, {"closing": True})
            finally:
                self.server.shutdown()
            return

        mode = payload.get("mode")
        if mode not in MODES:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "Modo de reproducción inválido."})
            return
        scene = payload.get("scene")
        if self.path == "/api/stop":
            self.server.demo.stop(mode)
        elif self.path == "/api/play" and isinstance(scene, str) and scene in SCENES:
            if not self.server.demo.start(scene, mode):
                self._json(HTTPStatus.CONFLICT, {"error": "Ya hay una secuencia en ejecución."})
                return
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "Secuencia inexistente."})
            return
        self._json(HTTPStatus.ACCEPTED, self.server.demo.snapshot())


def is_running(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/api/state")
        reply = connection.getresponse()
        return reply.status == HTTPStatus.OK and json.load(reply).get("application") == APPLICATION_ID
    except (AttributeError, OSError, ValueError, HTTPException):
        return False
    finally:
        connection.close()


def start_teams():
    try:
        processes = subprocess.run(
            ["tasklist.exe", "/FI", "IMAGENAME eq ms-teams.exe", "/NH"],
            capture_output=True, timeout=4, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if b"ms-teams.exe" not in processes.stdout.lower():
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 7  # SW_SHOWMINNOACTIVE
            subprocess.Popen(["explorer.exe", rf"shell:AppsFolder\{TEAMS_APP_ID}"], startupinfo=startup)
    except (OSError, subprocess.TimeoutExpired):
        # The demo and notification reader can run even if Teams must be opened manually.
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="puerto local; 0 elige uno libre")
    parser.add_argument("--no-browser", action="store_true", help="mostrar la URL sin abrir el navegador")
    parser.add_argument("--teams", action="store_true", help="escuchar avisos de Teams en el mismo proceso")
    parser.add_argument("--background", action="store_true", help="inicio sin consola mediante pythonw.exe")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("El puerto debe estar entre 0 y 65535.")
    try:
        server = DemoServer(args.port)
    except OSError as exc:
        if args.background and args.port and is_running(args.port):
            if not args.no_browser:
                webbrowser.open(f"http://127.0.0.1:{args.port}/")
            return
        message = f"No se pudo abrir el servidor local. {exc}\nProbá con --port 0 para elegir un puerto libre."
        if args.background and sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, message, "i-Buddy for Teams", 0x10)
        parser.exit(1, message + "\n")

    with server:
        url = server.origin + "/"
        print(f"Demo i-Buddy: {url}", flush=True)
        print("Presioná Ctrl+C para apagar el dispositivo y cerrar la demo.", flush=True)
        try:
            if args.teams:
                server.demo.watch_teams()
                if args.background and sys.platform == "win32":
                    start_teams()
            if not args.no_browser:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.demo.close()


if __name__ == "__main__":
    main()
