"""Sirve la demo del i-Buddy y ejecuta sus secuencias de forma local."""

import argparse
import asyncio
from contextlib import ExitStack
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
from time import monotonic, sleep
import webbrowser

from ibuddy_hid import OFF, WindowsHid
from ibuddy_sequences import (
    ALL_OFF, BLUE, CELEBRATION, GREEN, HEART, LEFT, MOTOR_PAUSE, MOTORS, RAINBOW,
    RED, RIGHT, WINGS, Step, run_steps,
)
from teams_events import ANIMATIONS, MESSAGE_ALERTS, PRIORITY, TEAMS_APP_ID
from teams_call_status import observe_call_status
from teams_listener import WindowsNotifications, observe


SCENES = {
    "espectro": RAINBOW,
    "latido": tuple(Step("Corazón encendido" if on else "Corazón apagado",
                         HEART if on else 0, duration)
                    for on, duration in ((True, .20), (False, .16), (True, .32),
                                         (False, .38), (True, .20), (False, .16), (True, .32))),
    "celebracion": CELEBRATION,
    "llamada-entrante": ANIMATIONS["llamada"],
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
CALL_FLAP_INTERVAL = 30
CALL_LIGHT_INTERVAL = .15
RING_SCENE = "teams:llamada"
RING_NOTICE_WINDOW = 6
RING_USB_RETRY = 2
MESSAGE_BACKUP_WINDOW = 3
IN_CALL_MESSAGE = (Step("Pulso de corazón", HEART, .24), Step("Pulso de corazón", HEART, .24))
HEAD_RGB = RED | GREEN | BLUE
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
        self._call_worker = None
        self._call_light_worker = None
        self._usb_connection = ExitStack()
        self._usb_target = None
        self._call_active = False
        self._call_red = False
        self._call_refresh = False
        self._call_next_flap = None
        self._call_ringing = False
        self._ring_muted = False
        self._ring_notice_until = float("-inf")
        self._ring_retry_at = float("-inf")
        self._call_idle_polls = 0
        self._last_call_alert = float("-inf")
        self._last_chat_message = float("-inf")
        self._state = dict(application=APPLICATION_ID, busy=False, scene=None, mode=None, outputs=0, step="",
                           progress=0, total=0, reports=0, result=None, error=None,
                           teams_status="desactivado", teams_error=None, teams_event=None,
                           teams_badge_available=False, teams_call_probe=False, teams_call_active=False,
                           teams_call_ringing=False,
                           teams_call_paused=False, teams_call_interval_s=CALL_FLAP_INTERVAL, usb_outputs=0,
                           teams_call_light_refreshes=0, teams_call_light_error=None,
                           teams_activity_available=False, teams_pending=None,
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
            self._ring_muted = self._call_ringing
            self._ring_notice_until = float("-inf")
            self._state["teams_pending"] = None
            if self._call_red or self._state["usb_outputs"]:
                self._call_red = False
                self._call_next_flap = None
                self._call_refresh = bool(self._state["usb_outputs"])
                self._state["teams_call_paused"] = self._call_active
                mode = "usb"
            if self._state["busy"]:
                self._cancel.set()
            elif not self._closing:
                self._call_refresh = False
                self._start_locked("apagar", mode, (ALL_OFF,))

    def resume_call(self):
        with self._lock:
            if self._closing or not self._call_active:
                return False
            if self._state["teams_call_paused"]:
                now = monotonic()
                self._call_red = True
                self._call_next_flap = now + CALL_FLAP_INTERVAL
                self._call_refresh = True
                self._state["teams_call_paused"] = False
                self._schedule_call_locked(now)
            return True

    def request_close(self):
        with self._lock:
            self._closing = True
            self._call_red = False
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
        if self._call_worker is not None:
            self._call_worker.join()
        if self._call_light_worker is not None:
            self._call_light_worker.join()
        with self._lock:
            try:
                if self._state["usb_outputs"]:
                    self._send_usb_locked(0)
            except (OSError, RuntimeError) as exc:
                print(f"i-Buddy: no se pudo apagar al cerrar. {exc}", file=sys.stderr, flush=True)
            finally:
                self._close_usb_locked()

    def watch_teams(self):
        with self._lock:
            self._state["teams_status"] = "iniciando"
            self._teams_worker = Thread(target=self._watch_teams, name="Notificaciones de Teams")
            self._teams_worker.start()
            self._call_worker = Thread(target=self._watch_calls, name="Llamadas de Teams")
            self._call_worker.start()
            self._call_light_worker = Thread(target=self._watch_call_light, name="Luz de llamada")
            self._call_light_worker.start()

    def _teams_event_locked(self, kind):
        now = monotonic()
        if kind == "llamada":
            if not (self._call_active or self._ring_muted or self._call_ringing):
                if now - self._last_call_alert >= RING_NOTICE_WINDOW:
                    self._ring_notice_until = now + RING_NOTICE_WINDOW
                    self._schedule_call_locked(now)
            return
        if kind == "mensaje":
            self._last_chat_message = now
        elif kind in MESSAGE_ALERTS and now - self._last_chat_message < MESSAGE_BACKUP_WINDOW:
            return
        pending = self._state["teams_pending"]
        if pending is None or PRIORITY[kind] > PRIORITY[pending]:
            self._state["teams_pending"] = kind
        self._schedule_call_locked(now)

    def _watch_calls(self):
        def chat_received():
            with self._lock:
                if not self._closing:
                    self._teams_event_locked("mensaje")

        asyncio.run(observe_call_status(self._call_status, self._teams_stop.is_set, on_chat=chat_received))

    def _watch_call_light(self):
        delay = CALL_LIGHT_INTERVAL
        while not self._teams_stop.wait(delay):
            delay = CALL_LIGHT_INTERVAL
            with self._lock:
                if not self._call_red:
                    continue
                outputs = self._state["usb_outputs"]
                # A motor pulse is sent only by the sequence, never by the LED refresh.
                if self._usb_target is not None and outputs & MOTORS:
                    continue
                try:
                    self._send_usb_locked((outputs & HEART) | RED)
                except (OSError, RuntimeError) as exc:
                    self._state["teams_call_light_error"] = str(exc)
                    delay = 1.0
                else:
                    self._state["teams_call_light_error"] = None
                    self._state["teams_call_light_refreshes"] += 1

    def _call_status(self, status):
        with self._lock:
            if self._closing:
                return
            now = monotonic()
            self._state["teams_call_probe"] = status != "unknown"
            self._call_idle_polls = 0 if status == "active" else self._call_idle_polls + 1
            active = status == "active" or (
                self._call_active and status != "unknown" and self._call_idle_polls < 2
            )
            if active != self._call_active:
                self._call_active = self._call_red = active
                self._call_next_flap = now + CALL_FLAP_INTERVAL if active else None
                self._call_refresh = True
                self._state.update(teams_call_active=active, teams_call_paused=False)
                if active and self._state["busy"] and self._state["scene"].removeprefix("teams:") in MESSAGE_ALERTS:
                    self._cancel.set()
            ringing = status == "ringing" and not active
            if ringing and not self._call_ringing:
                self._ring_retry_at = now
                if self._state["busy"] and self._state["scene"].removeprefix("teams:") in MESSAGE_ALERTS:
                    self._cancel.set()
            if active or (self._call_ringing and not ringing):
                self._ring_notice_until = float("-inf")
                if self._state["busy"] and self._state["scene"] == RING_SCENE:
                    self._cancel.set()
            if self._call_ringing and not ringing:
                self._ring_muted = False
            self._call_ringing = ringing
            self._state["teams_call_ringing"] = ringing
            self._schedule_call_locked(now)

    def _schedule_call_locked(self, now):
        if self._closing or self._state["busy"]:
            return
        if self._call_refresh:
            self._call_refresh = False
            step = Step("Luz roja de llamada" if self._call_red else "Luz de llamada apagada", seconds=0)
            self._start_locked("teams:estado-llamada", "usb", (step,))
        elif self._call_next_flap is not None and now >= self._call_next_flap:
            next_flap = self._call_next_flap + CALL_FLAP_INTERVAL
            self._call_next_flap = next_flap if next_flap > now else now + CALL_FLAP_INTERVAL
            self._start_locked("teams:aleteo-llamada", "usb", WINGS)
        elif (not self._call_active and not self._ring_muted
              and now >= self._ring_retry_at
              and (self._call_ringing or now < self._ring_notice_until)):
            self._ring_notice_until = float("-inf")
            self._last_call_alert = now
            self._state["teams_event"] = "llamada"
            self._start_locked(RING_SCENE, "usb", ANIMATIONS["llamada"])
        elif self._state["teams_pending"] is not None:
            kind = self._state["teams_pending"]
            self._state.update(teams_event=kind, teams_pending=None)
            steps = IN_CALL_MESSAGE if self._call_red and kind in MESSAGE_ALERTS else ANIMATIONS[kind]
            self._start_locked(f"teams:{kind}", "usb", steps)

    def _watch_teams(self):
        async def listen():
            source = WindowsNotifications()

            def ready():
                with self._lock:
                    self._state.update(teams_status="escuchando", teams_badge_available=source.store_available,
                                       teams_activity_available=source.activity.available)

            def accept(kind):
                with self._lock:
                    if not self._closing:
                        self._state.update(teams_badge_available=source.store_available,
                                           teams_activity_available=source.activity.available)
                        self._teams_event_locked(kind)

            await observe(source, accept, ready=ready, stopped=self._teams_stop.is_set)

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
        self._worker = Thread(target=self._run, args=(scene, mode, steps), name="i-Buddy HID")
        self._worker.start()

    def _close_usb_locked(self):
        self._usb_target = None
        self._usb_connection.close()

    def _send_usb_locked(self, outputs):
        try:
            if self._usb_target is None:
                if sys.platform != "win32":
                    raise RuntimeError("El modo USB requiere Windows.")
                api = WindowsHid()
                interface = api.command_interface()
                handle = self._usb_connection.enter_context(api.open(interface.path, access=0xC0000000, share=1))
                self._usb_target = api, handle
            api, handle = self._usb_target
            api.send(handle, OFF ^ outputs)
            self._state["usb_outputs"] = outputs
        except (OSError, RuntimeError):
            self._close_usb_locked()
            raise

    def _run(self, scene, mode, steps):
        result = "terminado"
        error = None
        hardware = mode == "usb"

        def wait(seconds):
            if self._cancel.wait(seconds):
                raise Cancelled

        def step_started(step):
            wait(0)
            with self._lock:
                self._state.update(step=step.label, progress=self._state["progress"] + 1)

        def send(command):
            outputs = OFF ^ command
            with self._lock:
                if hardware:
                    if self._call_red:
                        outputs = (outputs & ~HEAD_RGB) | RED
                    self._send_usb_locked(outputs)
                    self._state["reports"] += 1
                self._state["outputs"] = outputs

        try:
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
                if hardware and not self._call_red:
                    self._close_usb_locked()
                outputs = self._state["usb_outputs"] if hardware else 0
                self._state.update(busy=False, outputs=outputs, result=result, error=error)
                now = monotonic()
                if scene == RING_SCENE and result == "error":
                    self._ring_retry_at = now + RING_USB_RETRY
                if scene == "teams:aleteo-llamada" and self._call_next_flap is not None:
                    self._call_next_flap = max(self._call_next_flap, now + MOTOR_PAUSE)
                self._schedule_call_locked(now)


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

        if self.path == "/api/resume-call":
            if self.server.demo.resume_call():
                self._json(HTTPStatus.ACCEPTED, self.server.demo.snapshot())
            else:
                self._json(HTTPStatus.CONFLICT, {"error": "Ya no hay una llamada activa para reanudar."})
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
    parser.add_argument("--no-start-teams", action="store_true", help="esperar a que Teams se abra por separado")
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
                if args.background and not args.no_start_teams and sys.platform == "win32":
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
