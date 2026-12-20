import pytest
from pydantic import BaseModel, ValidationError

from sunstone.model import (
    Circuit,
    Fabric,
    Lag,
    Link,
    Site,
    SitePosition,
    Topology,
    Transport,
    Tunnel,
    cid,
    circuits_by_cid,
)
from sunstone.places import in_us

SECOND_LINK_ON_R1_TE1 = {
    "a": {"device": "r1", "interface": "Te1/0/1"},
    "b": {"device": "r2", "interface": "Te1/0/50"},
    "speed_mbps": 10000,
}


def test_valid_topology_loads(topology_data: dict) -> None:
    topology = Topology.model_validate(topology_data)
    assert topology.links[0].kind == "lan"


def test_a_site_may_name_its_own_zone(topology_data: dict) -> None:
    assert Topology.model_validate(topology_data).sites[0].time_zone is None
    topology_data["sites"][0]["time_zone"] = "America/Chicago"
    site = Topology.model_validate(topology_data).sites[0]
    assert site.time_zone == "America/Chicago"


def test_link_id_ignores_end_order() -> None:
    a = {"device": "r1", "interface": "Te1/0/1"}
    b = {"device": "r2", "interface": "Te1/0/49"}
    forward = Link.model_validate({"a": a, "b": b, "speed_mbps": 1})
    backward = Link.model_validate({"a": b, "b": a, "speed_mbps": 1})
    assert (
        forward.id
        == backward.id
        == "r1:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/49"
    )


def test_link_id_is_serialized(topology_data: dict) -> None:
    dumped = Topology.model_validate(topology_data).model_dump()
    assert (
        dumped["links"][0]["id"]
        == "r1:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/49"
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["sites"].append(dict(d["sites"][0])), "duplicate site code"),
        (lambda d: d["devices"].append(dict(d["devices"][0])), "devices share 'r1'"),
        (lambda d: d["devices"][0].update(site="HOU"), "unknown site 'HOU'"),
        (lambda d: d["links"][0]["b"].update(device="r9"), "unknown device 'r9'"),
        (lambda d: d["links"][0]["b"].update(device="r1"), "a device to itself"),
        (
            lambda d: d["links"].append(SECOND_LINK_ON_R1_TE1),
            "interface r1:Te1/0/1 is used by 2 links",
        ),
        (
            # The same port, written another way.
            lambda d: d["links"].append(
                {
                    **SECOND_LINK_ON_R1_TE1,
                    "a": {"device": "r1", "interface": "TenGigabitEthernet 1/0/1"},
                }
            ),
            r"interface r1:Te1/0/1 \(also TenGigabitEthernet 1/0/1\) is used by "
            "2 links",
        ),
        (lambda d: d["devices"][0].update(rol="core"), "Extra inputs"),
        (lambda d: d["devices"][0].update(role="spine"), "role"),
        (lambda d: d["sites"][0].update(time_zone="Mars/Base"), "Mars/Base"),
        (lambda d: d["sites"][0].pop("longitude"), "both latitude and longitude"),
        (lambda d: d["sites"][0].update(latitude=91), "latitude"),
    ],
)
def test_invalid_topology_is_rejected(topology_data: dict, change, message) -> None:
    change(topology_data)
    with pytest.raises(ValidationError, match=message):
        Topology.model_validate(topology_data)


def test_a_site_without_coordinates_is_placed_by_its_address(
    topology_data: dict,
) -> None:
    site = topology_data["sites"][0]
    del site["latitude"], site["longitude"]
    site.update(city="Dallas", state="TX", postal_code="75201", country="US")
    loaded = Topology.model_validate(topology_data).sites[0]
    assert loaded.city == "Dallas"
    assert loaded.position is not None
    assert (loaded.position.source, loaded.position.detail) == ("postal_code", "75201")


def test_a_site_without_coordinates_or_address_needs_a_location(
    topology_data: dict,
) -> None:
    site = topology_data["sites"][0]
    del site["latitude"], site["longitude"]
    assert Topology.model_validate(topology_data).sites[0].position is None


def test_a_site_with_coordinates_is_placed_by_them(topology_data: dict) -> None:
    site = Topology.model_validate(topology_data).sites[0]
    assert site.position == SitePosition(
        latitude=32.8, longitude=-96.8, source="coordinates", detail=None
    )
    assert site.model_dump()["position"]["source"] == "coordinates"
    # A copy with new coordinates is placed by them.
    moved = site.model_copy(update={"latitude": 30.3})
    assert moved.position is not None and moved.position.latitude == 30.3


@pytest.mark.parametrize(
    ("country", "us"),
    [
        (None, True),
        (" ", True),
        ("US", True),
        ("usa", True),
        ("United States ", True),
        ("Canada", False),
        ("U.S.", True),
    ],
)
def test_a_blank_country_is_the_us(country: str | None, us: bool) -> None:
    assert in_us(country) is us


@pytest.mark.parametrize(
    ("r1", "r2", "message"),
    [
        ({}, {"name": "R1"}, "devices share 'r1': the name of 'r1', the name of 'R1'"),
        ({}, {"hostname": "R1"}, "share 'r1': the name of 'r1', the hostname of 'r2'"),
        (
            {"fqdn": "r1.example.net"},
            {"fqdn": "R1.Example.NET"},
            "share 'r1.example.net': the fqdn of 'r1', the fqdn of 'r2'",
        ),
    ],
)
def test_devices_do_not_share_a_name(
    topology_data: dict, r1: dict, r2: dict, message: str
) -> None:
    topology_data["devices"][0].update(r1)
    topology_data["devices"][1].update(r2)
    with pytest.raises(ValidationError, match=message):
        Topology.model_validate(topology_data)


def test_a_device_may_repeat_its_own_name(topology_data: dict) -> None:
    topology_data["devices"][0].update(hostname="R1", fqdn="r1.example.net")
    topology_data["devices"][1].update(hostname="r2", fqdn="r2.example.net")
    device = Topology.model_validate(topology_data).devices[0]
    assert (device.hostname, device.fqdn) == ("R1", "r1.example.net")


@pytest.mark.parametrize(
    ("model", "data"),
    [
        (Site, {"code": "A", "name": "A", "lat": 1, "lon": 2}),
        (Circuit, {"provider": "Example Carrier"}),
        (Circuit, {"carrier": "Example Carrier", "circuit_id": "X-1"}),
        (Transport, {"name": "Internet", "kind": "internet", "provider": "X"}),
    ],
)
def test_old_names_are_refused(model: type[BaseModel], data: dict) -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        model.model_validate(data)


def test_ids_are_one_value(topology_data: dict) -> None:
    topology_data["links"][0]["enterprise_cid"] = "C-1"
    with pytest.raises(ValidationError, match="Extra inputs"):
        Topology.model_validate(topology_data)
    del topology_data["links"][0]["enterprise_cid"]
    topology_data["links"][0]["cable_id"] = "C-1"
    assert Topology.model_validate(topology_data).links[0].cable_id == "C-1"
    lag = {"a": {"device": "r1", "interface": "Po1"}}
    lag["b"] = {"device": "r2", "interface": "Po1"}
    assert Lag.model_validate({**lag, "enterprise_id": "L-1"}).enterprise_id == "L-1"
    with pytest.raises(ValidationError, match="Extra inputs"):
        Lag.model_validate({**lag, "enterprise_cid": "L-1"})
    for model in (Tunnel, Fabric):
        assert "enterprise_id" in model.model_fields
        assert "enterprise_cid" not in model.model_fields


CIRCUIT = {
    "carrier": "Example Carrier",
    "carrier_circuit_id": "ME-502327",
    "enterprise_circuit_id": "AUS-SAT-01",
    "circuit_type": "point_to_point",
    "carriers": [
        {
            "carrier": "Pecos Bell",
            "role": "local_exchange",
            "side": "a",
            "carrier_circuit_id": "12/KXFU/204411",
        },
        {"carrier": "Gulf Coast Bell", "side": "z"},
    ],
    "port_mbps": 1000,
    "down_mbps": 4.35,
    "up_mbps": 1.54,
}


def test_a_circuit_has_the_shared_fields() -> None:
    circuit = Circuit.model_validate(CIRCUIT)
    assert circuit.carriers[0].side == "a"
    assert circuit.carriers[1].carrier_circuit_id is None
    assert (circuit.port_mbps, circuit.down_mbps, circuit.up_mbps) == (
        1000,
        4.35,
        1.54,
    )
    assert circuit.type == "carrier"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"down_mbps": 1.005}, "at most two decimals"),
        ({"up_mbps": -1}, "greater than or equal to 0"),
        ({"port_mbps": float("inf")}, "finite number"),
        ({"carriers": [{"carrier": "X", "side": "b"}]}, "side"),
        ({"carriers": [{"role": "local_exchange"}]}, "carrier"),
        ({"carriers": [{"carrier": "X", "role": "local access"}]}, "role"),
    ],
)
def test_a_circuit_is_checked(change: dict, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Circuit.model_validate({**CIRCUIT, **change})


def test_a_huge_rate_is_read_as_written() -> None:
    # Rounding it would need more digits than Python's decimals keep.
    assert Circuit.model_validate({**CIRCUIT, "port_mbps": 1e30}).port_mbps == 1e30


def test_a_connection_is_named_by_the_enterprise_id_first() -> None:
    ends = {
        "a": {"device": "r1", "interface": "Gi0/1"},
        "b": {"device": "r2", "interface": "Gi0/1"},
        "speed_mbps": 1000,
    }
    carrier = {"carrier": "X", "carrier_circuit_id": "X-1"}
    cable = Link.model_validate({**ends, "cable_id": "C-1"})
    bare = Link.model_validate({**ends, "circuit": carrier})
    named = Link.model_validate(
        {
            **ends,
            "cable_id": "C-1",
            "circuit": {**carrier, "enterprise_circuit_id": "E-1"},
        }
    )
    assert [cid(cable), cid(bare), cid(named)] == ["C-1", "X-1", "E-1"]
    # Resources name circuits by their enterprise circuit ID alone.
    assert circuits_by_cid([cable, bare, named]) == {"E-1": [named]}


def test_every_problem_is_reported(topology_data: dict) -> None:
    topology_data["devices"][0]["site"] = "HOU"
    topology_data["links"][0]["b"]["device"] = "r9"
    with pytest.raises(ValidationError) as excinfo:
        Topology.model_validate(topology_data)
    assert "unknown site 'HOU'" in str(excinfo.value)
    assert "unknown device 'r9'" in str(excinfo.value)
