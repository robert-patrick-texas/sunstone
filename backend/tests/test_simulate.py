"""The simulator's sites: where each one is, for distances and local time."""

from datetime import UTC, datetime

import pytest

from sunstone import places
from sunstone.model import Topology
from sunstone.simulate import MIDDLE, SimulatedState, _km

NOW = datetime(2026, 10, 27, 15, 0, tzinfo=UTC)


def network(*sites: dict) -> Topology:
    """A core router at each site, all joined to the first."""
    devices = [
        {"name": f"r-{s['code']}", "site": s["code"], "role": "core"} for s in sites
    ]
    links = [
        {
            "a": {"device": "r-" + sites[0]["code"], "interface": f"Te1/0/{n}"},
            "b": {"device": d["name"], "interface": "Te1/0/1"},
            "speed_mbps": 10_000,
        }
        for n, d in enumerate(devices[1:], start=1)
    ]
    return Topology.model_validate(
        {"sites": list(sites), "devices": devices, "links": links}
    )


def test_a_site_without_a_position_is_in_the_middle_of_those_with_one() -> None:
    topology = network(
        {"code": "A", "name": "A", "latitude": 30.0, "longitude": -97.0},
        {"code": "B", "name": "B", "latitude": 40.0, "longitude": -75.0},
        {"code": "Z", "name": "By ZIP", "postal_code": "75201"},
        {"code": "C", "name": "Nowhere yet"},
    )
    where = SimulatedState(topology).where
    zip_point = places.gazetteer().zips["75201"]
    assert where["A"] == (30.0, -97.0)
    assert where["Z"] == zip_point
    assert where["C"] == pytest.approx(
        ((30 + 40 + zip_point[0]) / 3, (-97 - 75 + zip_point[1]) / 3)
    )


def test_without_any_position_every_site_is_in_the_middle_of_the_us() -> None:
    topology = network({"code": "C", "name": "C"}, {"code": "D", "name": "D"})
    state = SimulatedState(topology)
    assert set(state.where.values()) == {MIDDLE}
    assert state.snapshot(NOW).devices


def test_round_trip_time_follows_the_sites_positions() -> None:
    # The site without a position is the middle of the two with one.
    topology = network(
        {"code": "A", "name": "A", "latitude": 47.6, "longitude": -122.3},
        {"code": "B", "name": "B", "latitude": 25.8, "longitude": -80.2},
        {"code": "C", "name": "Nowhere yet"},
    )
    state = SimulatedState(topology)
    hubs = {p.name: state.where[p.site] for p in state.positions}
    for device in state.snapshot(NOW).devices:
        here = state.where[device.device.removeprefix("r-")]
        for r in device.reachability:
            if r.rtt_ms is not None:
                km = _km(here, hubs[r.position])
                assert km / 100 <= r.rtt_ms <= km / 100 + 1.5
