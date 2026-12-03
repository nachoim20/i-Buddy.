"""Escucha avisos locales de Microsoft Teams y activa un i-Buddy USB."""

import argparse
import asyncio
import sys

from ibuddy_hid import WindowsHid
from ibuddy_sequences import run_steps
from teams_events import ANIMATIONS, PRIORITY, NewNotifications, classify, is_teams


class ListenerUnavailable(RuntimeError):
    pass


class WindowsNotifications:
    def __init__(self):
        try:
            import winrt.windows.applicationmodel  # Register the AppInfo projection.
            from winrt.windows.ui.notifications import NotificationKinds
            from winrt.windows.ui.notifications.management import (
                UserNotificationListener, UserNotificationListenerAccessStatus,
            )
        except ImportError as exc:
            raise ListenerUnavailable(
                "Instalá las dependencias de Teams con pip install -r requirements-teams.txt."
            ) from exc
        self.listener = UserNotificationListener.current
        self.toast = NotificationKinds.TOAST
        self.allowed = UserNotificationListenerAccessStatus.ALLOWED

    def check_access(self):
        status = self.listener.get_access_status()
        if status != self.allowed:
            raise ListenerUnavailable(
                f"Windows devolvió {status.name}. Revisá el acceso a notificaciones para "
                "aplicaciones de escritorio en Privacidad y seguridad de Windows. "
                "Esta sesión necesita que Windows autorice la lectura."
            )

    async def snapshot(self):
        self.check_access()
        async with asyncio.timeout(5):
            notifications = await self.listener.get_notifications_async(self.toast)
        teams = []
        for item in notifications:
            try:
                app_info = item.app_info
                if is_teams(app_info.app_user_model_id or "", getattr(app_info, "package_family_name", "")):
                    teams.append(item)
            except (AttributeError, OSError):
                # Some shell notifications no longer resolve an AppInfo after removal.
                continue
        return teams

    @staticmethod
    def event_type(item):
        try:
            binding = item.notification.visual.get_binding("ToastGeneric")
            if binding is not None:
                texts = iter(binding.get_text_elements())
                title = next(texts, None)
                if title is not None:
                    return classify(title.text or "")
        except (AttributeError, OSError):
            pass
        return "notificacion"


def play(kind, *, simulation):
    steps = ANIMATIONS[kind]
    if simulation:
        print(f"Evento {kind}: simulación completada.", flush=True)
        return
    api = WindowsHid()
    interface = api.command_interface()
    with api.open(interface.path, access=0xC0000000, share=1) as handle:
        reports = run_steps(lambda command: api.send(handle, command), steps)
    print(f"Evento {kind}: Windows aceptó {reports} informes HID.", flush=True)


async def observe(source, accept, *, ready, stopped=None):
    await source.snapshot()
    tracker = NewNotifications()
    ready()
    while stopped is None or not stopped():
        fresh = tracker.fresh(await source.snapshot())
        if fresh:
            # One animation per batch keeps USB writes and motor pulses bounded.
            kind = max((source.event_type(item) for item in fresh), key=PRIORITY.__getitem__)
            accept(kind)
        await asyncio.sleep(1)


async def listen(args):
    source = WindowsNotifications()
    if args.diagnostico:
        initial = await source.snapshot()
        print(f"Acceso permitido. Notificaciones de Teams visibles para Windows: {len(initial)}.",
              flush=True)
        return 0

    def ready():
        print("Escuchando nuevas notificaciones de Teams. Ctrl+C detiene el lector.", flush=True)
        if args.simulacion:
            print("Modo simulación. Se muestran categorías de eventos en la consola.", flush=True)

    def accept(kind):
        try:
            play(kind, simulation=args.simulacion)
        except (OSError, RuntimeError) as exc:
            print(f"Evento {kind}: error del i-Buddy. {exc}", file=sys.stderr, flush=True)

    deadline = asyncio.timeout(args.duracion)
    try:
        async with deadline:
            await observe(source, accept, ready=ready)
    except TimeoutError:
        if not deadline.expired():
            raise
        print("Terminó el período de escucha.", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--diagnostico", action="store_true", help="contar avisos de Teams sin leerlos")
    operation.add_argument("--prueba", choices=ANIMATIONS, help="ejecutar un evento de prueba sin Teams")
    parser.add_argument("--simulacion", action="store_true", help="mostrar categorías sin usar USB")
    parser.add_argument("--duracion", type=int, metavar="SEGUNDOS", help="límite optativo de escucha")
    args = parser.parse_args()
    if args.duracion is not None and args.duracion <= 0:
        parser.error("La duración debe ser de al menos un segundo.")
    if sys.platform != "win32":
        parser.exit(1, "Este lector requiere Windows.\n")
    try:
        if args.prueba:
            play(args.prueba, simulation=args.simulacion)
            return 0
        return asyncio.run(listen(args))
    except ListenerUnavailable as exc:
        print(exc, file=sys.stderr)
    except TimeoutError:
        print("Windows no respondió a tiempo al consultar las notificaciones.", file=sys.stderr)
    except (OSError, RuntimeError) as exc:
        print(f"Windows no pudo completar la operación. {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("Lector detenido.", flush=True)
        return 130
    return 1


if __name__ == "__main__":
    sys.exit(main())
