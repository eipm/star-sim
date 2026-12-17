"""Deck layout for the Hamilton STAR / STARlet digital twin.

Defines a small, reproducible deck: one 1000 uL filtered tip rack on a tip
carrier, plus a source and destination 96-well plate on a plate carrier.

The layout is intentionally backend-agnostic: the same `build_deck()` result is
used for both the simulated and the physical robot, so on hardware it must match
the real deck exactly. Resource names are stable so protocols (and an AI agent)
can refer to them by name, whatever labware sits behind them.

Each robot model has its own layout (`DeckPlan`):
  STAR     the lab's physical STAR, copied from its Venus deck layout.
  STARLET  a generic demo deck (no physical STARlet has been mapped).
"""

from dataclasses import dataclass
from typing import Callable

import pylabrobot.resources as plr
from pylabrobot.resources import STARDeck, STARLetDeck

from .labware import Epind_96_PCR, Nal_96_Res

CARRIER_SITES = 5  # both carriers used here have 5 sites


def venus_position(position: int) -> int:
    """Venus carrier position (1 = back) -> PyLabRobot site index (0 = front)."""
    if not 1 <= position <= CARRIER_SITES:
        raise ValueError(f"carrier position must be 1-{CARRIER_SITES}, got {position}")
    return CARRIER_SITES - position


@dataclass(frozen=True)
class DeckPlan:
    """Where the tips and the two plates sit, and what they are.

    Rails are the numbered tracks along the deck (1 = far left), as in Venus.
    A carrier's rail is its leftmost track. Sites are PyLabRobot indices
    (0 = front); use `venus_position()` to convert from Venus numbering.
    """

    tip_carrier_rails: int
    tip_site: int
    plate_carrier_rails: int
    source_site: int
    dest_site: int
    make_source: Callable[[str], plr.Plate]
    make_dest: Callable[[str], plr.Plate]
    # PyLabRobot lowers a plate onto the plate carrier's modelled pedestal. Venus
    # does not: its .lay puts the plate base at the site height (z 186.15 on
    # PLT_CAR_L5AC_A00). False matches Venus.
    plates_sink_onto_pedestal: bool
    # One line each, for the agent's prompt.
    source_description: str
    dest_description: str


# The lab's STAR, from its Venus deck layout: TIP_CAR_480_A00 on track 48 with
# HTF tips in position 5; PLT_CAR_L5AC_A00 on track 39 with Nal_96_Res in
# position 1 and Epind_96_PCR in position 5. Positions and heights checked
# against the lab's saliva.lay (same carriers and tracks).
LAB_STAR_PLAN = DeckPlan(
    tip_carrier_rails=48,
    tip_site=venus_position(5),
    plate_carrier_rails=39,
    source_site=venus_position(1),
    dest_site=venus_position(5),
    make_source=Nal_96_Res,
    make_dest=Epind_96_PCR,
    plates_sink_onto_pedestal=False,
    source_description="Nalgene 96-position reagent reservoir (Venus Nal_96_Res)",
    dest_description="96-well PCR plate (Venus Epind_96_PCR)",
)

DEMO_PLAN = DeckPlan(
    tip_carrier_rails=1,
    tip_site=0,
    plate_carrier_rails=10,
    source_site=0,
    dest_site=1,
    make_source=plr.cor_96_wellplate_2mL_Vb,
    make_dest=plr.cor_96_wellplate_2mL_Vb,
    plates_sink_onto_pedestal=True,
    source_description="96-well deep-well plate",
    dest_description="96-well deep-well plate",
)


@dataclass(frozen=True)
class RobotModel:
    """One Hamilton STAR-family instrument the twin can lay out."""

    make_deck: Callable[[], plr.hamilton.HamiltonSTARDeck]
    # Instrument width in slots as the firmware reports it (extended configuration
    # field `xt`). Hardware mode compares this to the connected robot so the twin
    # never drives a robot whose deck it has mis-modelled.
    firmware_slots: int
    plan: DeckPlan


ROBOT_MODELS: dict[str, RobotModel] = {
    "STAR": RobotModel(make_deck=STARDeck, firmware_slots=54, plan=LAB_STAR_PLAN),
    # 30 is the STARlet's published track count; not yet confirmed against a real
    # STARlet's firmware. A wrong value fails safe: hardware setup refuses to start.
    "STARLET": RobotModel(make_deck=STARLetDeck, firmware_slots=30, plan=DEMO_PLAN),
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



def get_robot_model(model: str) -> RobotModel:
    """Look up a robot model by name, case-insensitively."""
    try:
        return ROBOT_MODELS[model.strip().upper()]
    except KeyError:
        valid = ", ".join(ROBOT_MODELS)
        raise ValueError(f"unknown robot model {model!r}; expected one of: {valid}") from None


def build_deck(model: str = DEFAULT_ROBOT_MODEL) -> DeckLayout:
    """Build the deck for `model` ("STAR" or "STARLET") per its `DeckPlan`.

    Returns a `DeckLayout` carrying the deck plus direct handles to the tip rack,
    source plate, and destination plate. Does not assign any liquids or set tip
    state — that is the protocol's job, so the same deck can be reused across runs.
    """
    robot = get_robot_model(model)
    plan = robot.plan
    deck = robot.make_deck()

    # Tip carrier (5 sites) with one Hamilton 1000 uL filtered rack (Venus HTF).
    tip_carrier = plr.TIP_CAR_480_A00(name="tip_carrier")
    tip_rack = plr.hamilton_96_tiprack_1000uL_filter(name="tip_rack")
    tip_carrier[plan.tip_site] = tip_rack

    # Plate carrier (5 sites) with the source and destination plates.
    plate_carrier = plr.PLT_CAR_L5AC_A00(name="plate_carrier")
    if not plan.plates_sink_onto_pedestal:
        for site in plate_carrier.sites.values():
            site.pedestal_size_z = 0
    source_plate = plan.make_source("source_plate")
    dest_plate = plan.make_dest("dest_plate")
    plate_carrier[plan.source_site] = source_plate
    plate_carrier[plan.dest_site] = dest_plate

    deck.assign_child_resource(tip_carrier, rails=plan.tip_carrier_rails)
    deck.assign_child_resource(plate_carrier, rails=plan.plate_carrier_rails)

    return DeckLayout(
        deck=deck,
        tip_rack=tip_rack,
        source_plate=source_plate,
        dest_plate=dest_plate,
    )


def describe_deck(model: str = DEFAULT_ROBOT_MODEL) -> str:
    """The DECK LAYOUT section of the agent's prompt, from the actual labware."""
    plan = get_robot_model(model).plan
    layout = build_deck(model)

    def plate_line(handle: str, plate: plr.Plate, what: str, role: str) -> str:
        max_ul = plate.get_well("A1").max_volume
        return (
            f"  {handle:<13} {what}, 12 cols x 8 rows (A-H). {max_ul:.0f} µL max per well.\n"
            f"                {role}"
        )

    return "\n".join([
        plate_line("source_plate", layout.source_plate, plan.source_description,
                   "Holds reagent stocks (compounds, buffer, media)."),
        plate_line("dest_plate", layout.dest_plate, plan.dest_description,
                   "Receives the experiment."),
    ])
