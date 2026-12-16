import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

# A quiet moment of the simulated layered sample: from here, for more than
# two hours, every discovery run polls the devices these tests name (86 of
# the 88 that discovery polls, the most any run does), so each finding the
# tests name is there.
QUIET = datetime(2026, 12, 3, 5, 1, tzinfo=UTC)


@pytest.fixture
def clock() -> Callable[[], datetime]:
    """A clock for ``create_app`` that starts at a quiet moment and ticks.

    The simulated network takes devices down by the hour, and their
    discovery findings with them, so a test that names a finding gives the
    app this clock in place of the real one.
    """
    began = time.monotonic()
    return lambda: QUIET + timedelta(seconds=time.monotonic() - began)


@pytest.fixture
def topology_data() -> dict:
    """A minimal valid topology: one site, two devices, one link."""
    return {
        "sites": [
            {"code": "DAL", "name": "Dallas", "latitude": 32.8, "longitude": -96.8}
        ],
        "devices": [
            {"name": "r1", "site": "DAL", "role": "core"},
            {"name": "r2", "site": "DAL", "role": "access"},
        ],
        "links": [
            {
                "a": {"device": "r1", "interface": "Te1/0/1"},
                "b": {"device": "r2", "interface": "Te1/0/49"},
                "speed_mbps": 10000,
            }
        ],
    }


@pytest.fixture
def topology_file(tmp_path: Path, topology_data: dict) -> Path:
    """The minimal topology written to a YAML file."""
    path = tmp_path / "topology.yaml"
    path.write_text(yaml.safe_dump(topology_data), encoding="utf-8")
    return path
