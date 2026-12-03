"""Pruebas breves de luces y motores del i-Buddy en Windows."""

import argparse
import sys
from time import sleep

from ibuddy_hid import WindowsHid
from ibuddy_sequences import (
    ALL_OFF, CELEBRATION, COLORS, HEART_OFF, HEART_ON, LEFT, RAINBOW, RGB, RIGHT,
    WINGS, run_steps,
)


TESTS = {
    **{name: (step,) for name, step in COLORS.items()},
    "rgb": RGB,
    "corazon-encender": (HEART_ON,),
    "corazon-apagar": (HEART_OFF,),
    "corazon": (HEART_ON, HEART_OFF),
    "alas": WINGS,
    "torso-izquierda": (LEFT,),
    "torso-derecha": (RIGHT,),
    "torso": (LEFT, RIGHT),
    "arcoiris": RAINBOW,
    "celebracion": CELEBRATION,
    "animacion": (*RAINBOW, *CELEBRATION),
    "apagar": (ALL_OFF,),
    "todo": (*RGB, HEART_ON, HEART_OFF, *WINGS, LEFT, RIGHT, *RAINBOW,
             *CELEBRATION, ALL_OFF),
}


def diagnostic(api):
    paths = api.paths()
    print(f"Interfaces i-Buddy presentes: {len(paths)}", flush=True)
    errors = 0
    for path in paths:
        print(path, flush=True)
        try:
            interface = api.inspect(path)
        except (OSError, RuntimeError) as error:
            print(f"  No se pudieron leer las capacidades HID: {error}", flush=True)
            errors += 1
            continue
        ids, caps = interface.attributes, interface.caps
        print(f"  VID:PID {ids.vendor:04X}:{ids.product:04X}, revisión {ids.version:04X}")
        print(f"  Uso {caps.usage_page:04X}:{caps.usage:04X}; bytes con ID incluido "
              f"(entrada/salida/feature): {caps.input_length}/{caps.output_length}/"
              f"{caps.feature_length}; salida con ID 0: {interface.output_id_zero}")
        print(f"  Fabricante: {interface.manufacturer or 'sin cadena'}; "
              f"producto: {interface.product or 'sin cadena'}", flush=True)
    return int(not paths or errors > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prueba", choices=("diagnostico", *TESTS),
                        nargs="?", default="diagnostico")
    parser.add_argument("--dispositivo", help="ruta HID exacta de MI_01")
    parser.add_argument("--espera", type=int, choices=range(31), metavar="0-30",
                        default=0, help="segundos antes de iniciar la prueba física")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "Esta prueba requiere Windows.\n")
    try:
        api = WindowsHid()
        if args.prueba == "diagnostico":
            return diagnostic(api)
        interface = api.command_interface(args.dispositivo)
        with api.open(interface.path, access=0xC0000000, share=1) as handle:
            if args.espera:
                print(f"La prueba empieza en {args.espera} s.", flush=True)
                sleep(args.espera)
            accepted = run_steps(lambda command: api.send(handle, command), TESTS[args.prueba],
                                 on_step=lambda step: print(step.label, flush=True))
        print(f"Windows aceptó {accepted} informes HID. Verificá el resultado en el muñeco.")
        return 0
    except (OSError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            print(note, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Prueba interrumpida.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
