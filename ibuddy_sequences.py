"""Estados y tiempos compartidos por la consola y la demo del navegador."""

from dataclasses import dataclass
from time import sleep

from ibuddy_hid import OFF


RED, GREEN, BLUE, HEART = 0x10, 0x20, 0x40, 0x80
TORSO_LEFT, TORSO_RIGHT, WING_DOWN, WING_UP = 0x01, 0x02, 0x04, 0x08
MOTORS = TORSO_LEFT | TORSO_RIGHT | WING_DOWN | WING_UP
MOTOR_LIMIT = 0.20
MOTOR_PAUSE = 0.40


@dataclass(frozen=True)
class Step:
    label: str
    outputs: int = 0
    seconds: float = 0.65

    def __post_init__(self):
        motor = self.outputs & MOTORS
        if motor and (motor.bit_count() != 1 or not 0 < self.seconds <= MOTOR_LIMIT):
            raise ValueError("Cada paso admite un motor y hasta 200 ms de activación.")


COLORS = {
    "rojo": Step("Cabeza roja", RED),
    "verde": Step("Cabeza verde", GREEN),
    "azul": Step("Cabeza azul", BLUE),
    "amarillo": Step("Cabeza amarilla", RED | GREEN),
    "cian": Step("Cabeza cian", GREEN | BLUE),
    "magenta": Step("Cabeza magenta", RED | BLUE),
    "blanco": Step("Cabeza blanca", RED | GREEN | BLUE),
}
HEART_ON = Step("Corazón encendido", HEART, 0.80)
HEART_OFF = Step("Corazón apagado", seconds=0.40)
WINGS = (Step("Alas, subir", WING_UP, 0.15), Step("Alas, bajar", WING_DOWN, 0.15))
LEFT = Step("Torso, izquierda", TORSO_LEFT, MOTOR_LIMIT)
RIGHT = Step("Torso, derecha", TORSO_RIGHT, MOTOR_LIMIT)
RGB = (*COLORS.values(), Step("Cabeza apagada (RGB 000)", seconds=0.40))
RAINBOW = tuple(Step(step.label, step.outputs, 0.28) for step in COLORS.values())
CELEBRATION = (Step("Destello y alas", BLUE | HEART | WING_UP, 0.15), WINGS[1],
               LEFT, RIGHT, Step("Destello final", RED | BLUE | HEART, 0.55))
ALL_OFF = Step("Apagado completo", seconds=0)


def run_steps(send, steps, *, wait=sleep, on_step=None):
    accepted = 0

    def report(command):
        nonlocal accepted
        send(command)
        accepted += 1

    try:
        report(OFF)
        for step in steps:
            if on_step is not None:
                on_step(step)
            report(OFF ^ step.outputs)
            if step.seconds:
                wait(step.seconds)
            if step.outputs:
                report(OFF)
                wait(MOTOR_PAUSE if step.outputs & MOTORS else 0.12)
    finally:
        report(OFF)
    return accepted
