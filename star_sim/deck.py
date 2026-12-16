"""Deck layout for the Hamilton STAR / STARlet digital twin.

Defines a small, reproducible deck: one 1000 uL filtered tip rack on a tip
carrier, plus a source and destination 96-well plate on a plate carrier.

The layout is intentionally backend-agnostic: the same `build_deck()` result is
used for both the simulated and the physical robot. Resource names are stable so
protocols (and an AI agent) can refer to them by name.

The robot model only changes the deck underneath (its width and rail count). The
carriers sit on the same rails on either model, so protocols are unaffected.
"""

from dataclasses import dataclass
from typing import Callable

import pylabrobot.resources as plr
from pylabrobot.resources import STARDeck, STARLetDeck


@dataclass(frozen=True)
class RobotModel:
    """One Hamilton STAR-family instrument the twin can lay out."""

    make_deck: Callable[[], plr.hamilton.HamiltonSTARDeck]
    # Instrument width in slots as the firmware reports it (extended configuration
    # field `xt`). Hardware mode compares this to the connected robot so the twin
    # never drives a robot whose deck it has mis-modelled.
    firmware_slots: int


ROBOT_MODELS: dict[str, RobotModel] = {
    "STAR": RobotModel(make_deck=STARDeck, firmware_slots=54),
    # 30 is the STARlet's published track count; not yet confirmed against a real
    # STARlet's firmware. A wrong value fails safe: hardware setup refuses to start.
    "STARLET": RobotModel(make_deck=STARLetDeck, firmware_slots=30),
}
DEFAULT_ROBOT_MODEL = "STARLET"


@dataclass
class DeckLayout:
    """Handles to the named resources placed on the deck.

    Returned alongside the deck so callers don't have to re-fetch resources by
    string lookup. Every field is a live PyLabRobot resource.
    """

    deck: plr.hamilton.HamiltonSTARDeck
    tip_rack: plr.TipRack
    source_plate: plr.Plate
    dest_plate: plr.Plate


# Rails are the numbered slots along the deck (1 = far left). Both positions
# exist on a STAR and a STARlet.
TIP_CARRIER_RAILS = 1
PLATE_CARRIER_RAILS = 10


def get_robot_model(model: str) -> RobotModel:
    """Look up a robot model by name, case-insensitively."""
    try:
        return ROBOT_MODELS[model.strip().upper()]
    except KeyError:
        valid = ", ".join(ROBOT_MODELS)
        raise ValueError(f"unknown robot model {model!r}; expected one of: {valid}") from None


def build_deck(model: str = DEFAULT_ROBOT_MODEL) -> DeckLayout:
    """Build a deck for `model` ("STAR" or "STARLET") with a tip rack and two plates.

    Returns a `DeckLayout` carrying the deck plus direct handles to the tip rack,
    source plate, and destination plate. Does not assign any liquids or set tip
    state — that is the protocol's job, so the same deck can be reused across runs.
    """
    deck = get_robot_model(model).make_deck()

    # Tip carrier (5 sites) with one Hamilton 1000 uL filtered rack in site 0.
    tip_carrier = plr.TIP_CAR_480_A00(name="tip_carrier")
    tip_rack = plr.hamilton_96_tiprack_1000uL_filter(name="tip_rack")
    tip_carrier[0] = tip_rack

    # Plate carrier (5 sites) with source plate in site 0, destination in site 1.
    plate_carrier = plr.PLT_CAR_L5AC_A00(name="plate_carrier")
    source_plate = plr.cor_96_wellplate_2mL_Vb(name="source_plate")
    dest_plate = plr.cor_96_wellplate_2mL_Vb(name="dest_plate")
    plate_carrier[0] = source_plate
    plate_carrier[1] = dest_plate

    deck.assign_child_resource(tip_carrier, rails=TIP_CARRIER_RAILS)
    deck.assign_child_resource(plate_carrier, rails=PLATE_CARRIER_RAILS)

    return DeckLayout(
        deck=deck,
        tip_rack=tip_rack,
        source_plate=source_plate,
        dest_plate=dest_plate,
    )
