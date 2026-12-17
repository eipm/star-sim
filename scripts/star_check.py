"""Step-by-step checks for bringing up the physical STAR with PyLabRobot.

Run from the repo root with the robot attached to this machine (on the Hamilton
PC: `usbipd attach --wsl --busid <BUSID>` first) and Venus closed:

    .venv/bin/python scripts/star_check.py probe    # reads state; nothing moves
    .venv/bin/python scripts/star_check.py connect  # initialises: channels lift, arms park
    .venv/bin/python scripts/star_check.py align    # channels hover over tips, then each plate

Run them in that order. Each one stops if the previous kind of problem shows up:
`connect` and `align` refuse to start if ROBOT_MODEL (from .env) does not match
the robot's firmware, before anything moves.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(REPO / ".env")

from pylabrobot.resources import Coordinate  # noqa: E402

from star_sim import RobotEnv  # noqa: E402
from star_sim.deck import DeckLayout, build_deck  # noqa: E402
from star_sim.lab import resolve_robot_model  # noqa: E402

ROWS = "ABCDEFGH"


def column_targets(resource, column: int = 1) -> list[Coordinate]:
    """Top-centre of each item in `column`, back row (A) first: one per channel."""
    return [resource.get_item(f"{row}{column}").get_absolute_location("c", "c", "t") for row in ROWS]


def tip_column_targets(layout: DeckLayout, column: int = 1) -> list[Coordinate]:
    return column_targets(layout.tip_rack, column)


async def probe() -> None:
    """Open USB, ask the firmware about its state, close. Sends no movement commands."""
    from pylabrobot.liquid_handling.backends import STARBackend
    from pylabrobot.liquid_handling.backends.hamilton.base import HamiltonLiquidHandler

    model = resolve_robot_model()
    backend = STARBackend()
    backend.set_deck(build_deck(model).deck)
    await HamiltonLiquidHandler.setup(backend)  # USB + reader thread only
    try:
        m = await backend.request_machine_configuration()
        x = await backend.request_extended_configuration()
        print(f"ROBOT_MODEL:          {model}")
        print(f"size (slots):         {x.instrument_size_slots}")
        print(f"channels:             {m.num_pip_channels}")
        print(f"initialized:          {await backend.request_instrument_initialization_status()}")
        print(f"tips on channels:     {await backend.request_tip_presence()}")
        print(f"tip waste x (mm):     {x.tip_waste_x_position}")
        print(f"autoload fitted:      {m.auto_load_installed}")
        print(f"iSWAP fitted:         {x.left_x_drive.iswap_installed}")
        if x.left_x_drive.iswap_installed:
            print(f"  iSWAP initialized:  {await backend.request_iswap_initialization_status()}")
        print(f"96-head fitted:       {x.left_x_drive.core_96_head_installed}")
        if x.left_x_drive.core_96_head_installed:
            print(f"  96-head initialized: {await backend.request_core_96_head_initialization_status()}")
    finally:
        await backend.stop()


async def connect() -> None:
    """Full PyLabRobot setup (the robot initialises), report, disconnect."""
    env = RobotEnv(use_hardware=True)
    await env.setup()
    try:
        b, x = env.lh.backend, env.lh.backend.extended_conf
        print(
            f"connected: {b.num_channels} channels | size: {x.instrument_size_slots} "
            f"| iSWAP: {x.left_x_drive.iswap_installed} "
            f"| 96-head: {x.left_x_drive.core_96_head_installed}"
        )
    finally:
        await env.teardown()


async def align() -> None:
    """Hold all channels at their highest position over column 1 of the tip rack,
    then the source plate, then the destination plate, waiting at each.

    Never lowers a channel or picks up a tip: if the deck model is off, the
    channels end up visibly beside the column rather than in it.
    """
    env = RobotEnv(use_hardware=True)
    await env.setup()
    try:
        b = env.lh.backend
        stops = [
            ("tip rack", env.layout.tip_rack),
            ("source plate", env.layout.source_plate),
            ("destination plate", env.layout.dest_plate),
        ]
        for i, (label, resource) in enumerate(stops):
            targets = column_targets(resource)
            print(f"\n{label} ({resource.model}), column 1:")
            for row, c in zip(ROWS, targets):
                print(f"  {row}1: x={c.x:.1f} y={c.y:.1f} mm")
            await b.move_all_channels_in_z_safety()
            await b.position_channels_in_y_direction(
                {ch: round(c.y, 1) for ch, c in enumerate(targets)}, make_space=True
            )
            await b.move_channel_x(0, round(targets[0].x, 1))
            nxt = "move on" if i < len(stops) - 1 else "disconnect"
            input(f"Channels should be centred above {label} A1-H1. Look from the front and "
                  f"the side, then press Enter to {nxt} (Ctrl+C stops here). ")
    finally:
        await env.teardown()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("check", choices=["probe", "connect", "align"])
    asyncio.run({"probe": probe, "connect": connect, "align": align}[parser.parse_args().check]())


if __name__ == "__main__":
    main()
