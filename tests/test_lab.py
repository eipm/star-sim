"""Robot-model selection and the hardware start-up guard.

None of these touch USB: the guard is exercised by stubbing the firmware
queries the STAR backend makes during setup.
"""

import pytest
from pylabrobot.liquid_handling import LiquidHandler
from pylabrobot.liquid_handling.backends import STARBackend
from pylabrobot.liquid_handling.backends.hamilton.STAR_backend import ExtendedConfiguration

from star_sim import RobotEnv, build_deck, make_liquid_handler
from star_sim.lab import RobotModelMismatch, RobotNotInitialized, _guarded_star


def test_each_model_builds_its_own_deck():
    assert build_deck("STAR").deck.num_rails == 56
    assert build_deck("STARLET").deck.num_rails == 32


def test_model_name_is_case_insensitive():
    assert build_deck("star").deck.num_rails == 56


def test_unknown_model_is_rejected():
    with pytest.raises(ValueError, match="STAR, STARLET"):
        build_deck("VANTAGE")


def test_robot_model_env_var_picks_the_deck(monkeypatch):
    monkeypatch.setenv("ROBOT_MODEL", "STAR")
    _, layout = make_liquid_handler()
    assert layout.deck.num_rails == 56


def test_default_model_is_starlet(monkeypatch):
    monkeypatch.delenv("ROBOT_MODEL", raising=False)
    _, layout = make_liquid_handler()
    assert layout.deck.num_rails == 32


def test_explicit_model_overrides_env(monkeypatch):
    monkeypatch.setenv("ROBOT_MODEL", "STARLET")
    _, layout = make_liquid_handler(model="STAR")
    assert layout.deck.num_rails == 56


def _firmware_reports(monkeypatch, slots, initialized=True, head96=None):
    """Stub the setup queries. head96: None = no 96-head, else its init status."""

    async def extended(self):
        conf = ExtendedConfiguration(instrument_size_slots=slots)
        conf.left_x_drive.core_96_head_installed = head96 is not None
        return conf

    async def instrument_status(self):
        return initialized

    async def head96_status(self):
        return head96

    monkeypatch.setattr(STARBackend, "request_extended_configuration", extended)
    monkeypatch.setattr(STARBackend, "request_instrument_initialization_status", instrument_status)
    monkeypatch.setattr(STARBackend, "request_core_96_head_initialization_status", head96_status)


async def test_guard_rejects_a_mismatched_robot(monkeypatch):
    _firmware_reports(monkeypatch, 54)
    backend = _guarded_star("STARLET")
    with pytest.raises(RobotModelMismatch, match="54-slot.*ROBOT_MODEL is STARLET"):
        await backend.request_extended_configuration()


async def test_guard_accepts_a_matching_initialized_robot(monkeypatch):
    _firmware_reports(monkeypatch, 54, head96=True)
    conf = await _guarded_star("STAR").request_extended_configuration()
    assert conf.instrument_size_slots == 54


async def test_guard_rejects_an_uninitialized_robot(monkeypatch):
    """Just powered on: PLR would home it, sending the 96-head to a default waste."""
    _firmware_reports(monkeypatch, 54, initialized=False, head96=False)
    with pytest.raises(RobotNotInitialized, match="Initialize it in Venus first"):
        await _guarded_star("STAR").request_extended_configuration()


async def test_guard_rejects_an_uninitialized_96_head(monkeypatch):
    _firmware_reports(monkeypatch, 54, initialized=True, head96=False)
    with pytest.raises(RobotNotInitialized):
        await _guarded_star("STAR").request_extended_configuration()


async def test_failed_setup_closes_the_connection(monkeypatch):
    stopped = []

    async def failing_setup(self, **_):
        raise RobotModelMismatch("wrong robot")

    async def record_stop(self):
        stopped.append(True)

    monkeypatch.setattr(LiquidHandler, "setup", failing_setup)
    monkeypatch.setattr(LiquidHandler, "stop", record_stop)

    with pytest.raises(RobotModelMismatch, match="wrong robot"):
        await RobotEnv().setup()
    assert stopped


def test_alignment_targets_follow_the_channel_pitch():
    """`star_check.py align` puts channel i over row i of tip column 1."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "scripts" / "star_check.py"
    spec = importlib.util.spec_from_file_location("star_check", path)
    star_check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(star_check)

    targets = star_check.tip_column_targets(build_deck("STAR"))
    assert len(targets) == 8
    assert len({round(t.x, 1) for t in targets}) == 1  # one column: same x
    gaps = [round(a.y - b.y, 1) for a, b in zip(targets, targets[1:])]
    assert gaps == [9.0] * 7  # back to front, at the 9 mm channel pitch


# --- the lab STAR's layout, copied from its Venus deck ---------------------

def _centre(resource, well="A1"):
    return resource.get_item(well).get_absolute_location("c", "c", "b")


def test_venus_positions_count_from_the_back():
    from star_sim.deck import venus_position

    assert venus_position(1) == 4  # back
    assert venus_position(5) == 0  # front
    with pytest.raises(ValueError):
        venus_position(6)


def test_star_layout_matches_the_venus_deck():
    layout = build_deck("STAR")
    tip_carrier = layout.tip_rack.parent.parent
    plate_carrier = layout.source_plate.parent.parent
    rail_x = lambda r: 100.0 + (r - 1) * 22.5  # noqa: E731

    assert tip_carrier.model == "TIP_CAR_480_A00"
    assert tip_carrier.location.x == rail_x(48)
    assert plate_carrier.model == "PLT_CAR_L5AC_A00"
    assert plate_carrier.location.x == rail_x(39)

    # Tips (HTF) in Venus position 5 = the front site.
    assert layout.tip_rack.model == "hamilton_96_tiprack_1000uL_filter"
    assert layout.tip_rack.parent is tip_carrier.sites[0]

    # Source in position 1 (back), destination in position 5 (front).
    assert layout.source_plate.model == "Nal_96_Res"
    assert layout.dest_plate.model == "Epind_96_PCR"
    assert layout.source_plate.parent is plate_carrier.sites[4]
    assert layout.dest_plate.parent is plate_carrier.sites[0]
    assert _centre(layout.source_plate).y > _centre(layout.dest_plate).y


def test_venus_plates_put_a1_at_bndry_from_the_plate_corner():
    """BndryX / BndryY are the first well's centre from the left / front edge."""
    from star_sim.labware import Epind_96_PCR, Nal_96_Res

    for make, bndry_x, base in ((Nal_96_Res, 13.0, 1.4), (Epind_96_PCR, 14.0, 2.5)):
        plate = make("p")
        a1 = plate.get_item("A1").get_location_wrt(plate, "c", "c", "b")
        h12 = plate.get_item("H12").get_location_wrt(plate, "c", "c", "b")
        assert a1.x == pytest.approx(bndry_x)
        assert h12.x == pytest.approx(bndry_x + 11 * 9)
        assert h12.y == pytest.approx(11.5)  # front row
        assert a1.y == pytest.approx(11.5 + 7 * 9)  # back row
        assert a1.z == pytest.approx(base)


def test_star_deck_builds_in_the_agent_prompt(monkeypatch):
    from star_sim.deck import describe_deck

    text = describe_deck("STAR")
    assert "Nal_96_Res" in text and "Epind_96_PCR" in text


def test_star_layout_heights_match_the_venus_lay():
    """saliva.lay's ZTrans: plates' base at 186.15, tip racks at 214.95 on these carriers."""
    layout = build_deck("STAR")
    assert layout.source_plate.get_absolute_location().z == pytest.approx(186.15)
    assert layout.dest_plate.get_absolute_location().z == pytest.approx(186.15)
    assert layout.tip_rack.get_absolute_location().z == pytest.approx(214.95)


def test_saliva_lay_a1_positions():
    """saliva.lay records each item's A1 (TForm.3) for these carriers and sites."""
    layout = build_deck("STAR")
    for resource, (x, y) in (
        (layout.tip_rack, (1175.4, 145.8)),  # HTF_L_0020, track 48 position 5
        (layout.source_plate, (972.0, 530.0)),  # Nal_96_Res, track 39 position 1
        (layout.dest_plate, (973.0, 146.0)),  # position 5 (rck BndryX 14)
    ):
        c = _centre(resource)
        assert (round(c.x, 2), round(c.y, 2)) == (x, y), resource.name


def test_venus_container_volumes():
    from star_sim.labware import Epind_96_PCR, Nal_96_Res

    assert Epind_96_PCR("p").get_item("A1").max_volume == pytest.approx(103.0)
    assert Nal_96_Res("r").get_item("A1").max_volume == pytest.approx(3134.7)
