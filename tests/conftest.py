import pytest


@pytest.fixture(autouse=True)
def _demo_deck_by_default(monkeypatch):
    """Run every test on the demo (STARLET) deck unless it picks a model itself.

    The protocol tests use deep-well volumes, and `import agent` loads `.env`,
    which on the Hamilton PC sets ROBOT_MODEL=STAR (whose PCR plate holds far
    less). Tests that need a model set it explicitly.
    """
    monkeypatch.setenv("ROBOT_MODEL", "STARLET")
