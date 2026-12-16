"""Robot-model selection and the hardware deck-size check.

None of these touch USB: the size check is exercised by stubbing the firmware
query the STAR backend makes during setup.
"""

import pytest
from pylabrobot.liquid_handling import LiquidHandler
from pylabrobot.liquid_handling.backends import STARBackend
from pylabrobot.liquid_handling.backends.hamilton.STAR_backend import ExtendedConfiguration

from star_sim import RobotEnv, build_deck, make_liquid_handler
from star_sim.lab import RobotModelMismatch, _size_checked_star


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


def _firmware_reports(monkeypatch, slots):
    async def fake(self):
        return ExtendedConfiguration(instrument_size_slots=slots)

    monkeypatch.setattr(STARBackend, "request_extended_configuration", fake)


async def test_size_check_rejects_a_mismatched_robot(monkeypatch):
    _firmware_reports(monkeypatch, 54)
    backend = _size_checked_star("STARLET")
    with pytest.raises(RobotModelMismatch, match="54-slot.*ROBOT_MODEL is STARLET"):
        await backend.request_extended_configuration()


async def test_size_check_accepts_a_matching_robot(monkeypatch):
    _firmware_reports(monkeypatch, 54)
    conf = await _size_checked_star("STAR").request_extended_configuration()
    assert conf.instrument_size_slots == 54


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
