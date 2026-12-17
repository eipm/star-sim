"""Backend factory: one switch between the simulated and physical robot.

`make_liquid_handler()` returns a configured `LiquidHandler`. Pass
`use_hardware=False` (the default) for the ChatterBox simulation backend, or
`use_hardware=True` to drive the physical Hamilton STAR over USB. The protocol
code on top is identical either way.

The robot model ("STAR" or "STARLET") picks the deck. It comes from the `model`
argument, else the `ROBOT_MODEL` environment variable (settable in `.env`), else
STARLET. On hardware the connected robot's firmware must agree with it, and the
robot must already be initialised (by Venus).
"""

import os

from pylabrobot.liquid_handling import LiquidHandler
from pylabrobot.resources import set_tip_tracking, set_volume_tracking

from .deck import DEFAULT_ROBOT_MODEL, DeckLayout, build_deck, get_robot_model


class RobotModelMismatch(RuntimeError):
    """The connected robot is not the model the deck was built for."""


class RobotNotInitialized(RuntimeError):
    """The connected robot needs initialising, which this app leaves to Venus."""


def resolve_robot_model(model: str | None = None) -> str:
    """Return the configured robot model name, normalised to upper case."""
    name = model or os.environ.get("ROBOT_MODEL") or DEFAULT_ROBOT_MODEL
    get_robot_model(name)  # raises ValueError on an unknown name
    return name.strip().upper()


def _guarded_star(model: str):
    """A STAR backend that refuses to start on a robot it could move wrongly.

    `STARBackend.setup()` queries the extended configuration before it moves
    anything, so the checks run there, the last point where stopping costs
    nothing. Two refusals:

    - The firmware's instrument size differs from `model`, so the deck is wrong.
    - The robot (or its 96-head) is not initialised, e.g. just powered on. Setup
      would then home it, sending the 96-head to PyLabRobot's default waste
      position, which is not where a given lab's waste is (on our STAR it was
      ~350 mm off). Venus knows the real position, so initialise there first.
    """
    from pylabrobot.liquid_handling.backends import STARBackend

    expected = get_robot_model(model).firmware_slots

    class GuardedSTARBackend(STARBackend):
        async def request_extended_configuration(self):
            conf = await super().request_extended_configuration()
            if conf.instrument_size_slots != expected:
                raise RobotModelMismatch(
                    f"the connected robot reports a {conf.instrument_size_slots}-slot "
                    f"instrument, but ROBOT_MODEL is {model} ({expected} slots). "
                    "Set ROBOT_MODEL in .env to match the robot and restart. "
                    "Stopped before any movement."
                )
            needs_init = not await self.request_instrument_initialization_status()
            if not needs_init and conf.left_x_drive.core_96_head_installed:
                needs_init = not await self.request_core_96_head_initialization_status()
            if needs_init:
                raise RobotNotInitialized(
                    "the robot is not initialized (was it just powered on?). "
                    "Initialize it in Venus first, then close Venus and connect again. "
                    "Stopped before any movement."
                )
            return conf

    return GuardedSTARBackend()


def make_liquid_handler(
    use_hardware: bool = False,
    num_channels: int = 8,
    model: str | None = None,
) -> tuple[LiquidHandler, DeckLayout]:
    """Create a LiquidHandler + deck layout for sim or hardware.

    Tip and volume tracking are enabled globally so the simulator validates
    state (no aspirating empty wells, no overfilling) and the visualizer can
    render tips and liquid levels.

    Args:
        use_hardware: False -> ChatterBox simulation backend (no robot needed);
            True -> physical Hamilton STAR over USB.
        num_channels: pipetting channels to model in simulation. Ignored by the
            STAR backend, which reports its own channel count from firmware.
        model: "STAR" or "STARLET". Defaults to $ROBOT_MODEL, then STARLET.

    Returns:
        (liquid_handler, layout). The caller must `await liquid_handler.setup()`.
    """
    # Must be enabled before resources are created/used for tracking to apply.
    set_tip_tracking(True)
    set_volume_tracking(True)

    model = resolve_robot_model(model)
    layout = build_deck(model)

    if use_hardware:
        backend = _guarded_star(model)
    else:
        from pylabrobot.liquid_handling.backends import LiquidHandlerChatterboxBackend

        backend = LiquidHandlerChatterboxBackend(num_channels=num_channels)

    lh = LiquidHandler(backend=backend, deck=layout.deck)
    return lh, layout
