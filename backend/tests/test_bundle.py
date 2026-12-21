"""The import of a bundle of hirdir's as a topology's generated part (SI-09)."""

import copy
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from sunstone.api import create_app
from sunstone.bundle import BundleError, generate, import_bundle, read_bundle
from sunstone.cli import main
from sunstone.keys import confirmed_matches, matches_path
from sunstone.loader import TopologyError, load_topology, source_path, topology_of
from sunstone.model import Link
from sunstone.simulate import SimulatedState


def hid(n: int) -> str:
    """A fictional HID."""
    return f"0193a8e2-6c1f-7a10-8b2c-{n:012d}"


def device(n: int, name: str, site: int, state: str = "enabled", **more) -> dict:
    return {
        "id": hid(n),
        "hid": hid(n),
        "name": name,
        "hostname": name,
        "fqdn": f"{name}.example.net",
        "site_id": hid(site),
        "admin_state": state,
        **more,
    }


def circuit(n: int, ecid: str, a: dict, z: dict | None, **more) -> dict:
    return {
        "id": hid(n),
        "hid": hid(n),
        "enterprise_circuit_id": ecid,
        "carrier": "Example Carrier",
        "carrier_hid": hid(3001),
        "a": a,
        "z": z,
        **more,
    }


def end(device: int, port: str, **more) -> dict:
    return {"device_id": hid(device), "interface": port, **more}


@pytest.fixture
def bundle() -> dict:
    """One fictional network, in the shape of netops-contract's examples."""
    return {
        "contract": "netops/exchange/1",
        "contract_version": "1.2.0",
        "producer": {
            "system": "hirdir",
            "version": "0.9.27",
            "time_zone": "America/New_York",
        },
        "generated_at": "2026-12-18T15:05:00Z",
        "mode": "full",
        "regions": [
            {"id": hid(1), "hid": hid(1), "name": "East"},
            {"id": hid(2), "hid": hid(2), "name": "South", "parent_id": hid(1)},
        ],
        "sites": [
            {
                "id": hid(10),
                "hid": hid(10),
                "code": "exa",
                "name": "Example Alpha",
                "region_id": hid(1),
                "latitude": 35.4676,
                "longitude": -97.5164,
                "time_zone": "America/Chicago",
            },
            {
                "id": hid(11),
                "hid": hid(11),
                "code": "exb",
                "name": "Example Bravo",
                "region_id": hid(2),
            },
            {"id": hid(12), "hid": hid(12), "code": "", "name": "Example Charlie"},
        ],
        "locations": [
            {"id": hid(20), "hid": hid(20), "site_id": hid(10), "name": "Main"},
            {
                "id": hid(22),
                "hid": hid(22),
                "site_id": hid(10),
                "name": "Rack 1",
                "parent_id": hid(20),
            },
        ],
        "operators": [{"id": hid(30), "hid": hid(30), "label": "Example Ops"}],
        "devices": [
            device(
                1001,
                "exa-rtr-01",
                10,
                function="edge",
                pid="C8300-1N1S-6T",
                model_name="Catalyst 8300",
                platform="cisco_ios",
                location_id=hid(22),
                management_addresses=[
                    {"address": "2001:db8:10::10", "primary": False},
                    {"address": "192.0.2.10", "primary": True},
                ],
            ),
            device(1004, "exa-rtr-02", 10, "ping", function="wan"),
            device(1002, "exb-rtr-01", 11, "maintenance", function="aggregation"),
            device(1010, "exa-sw-01", 10, "disabled", function="access"),
            device(1011, "exa-fw-01", 10, function="firewall"),
            device(1012, "exb-fw-01", 11, record_status="draft"),
            device(1005, "exc-rtr-01", 12, function="edge"),
        ],
        "carrier_networks": [
            {
                "id": hid(4001),
                "hid": hid(4001),
                "name": "Example Carrier MPLS",
                "carrier": "Example Carrier",
                "carrier_hid": hid(3001),
            },
            {"id": hid(4002), "hid": hid(4002), "name": "Internet", "carrier": None},
        ],
        "circuits": [
            circuit(
                2001,
                "EXC-000123",
                end(1001, "Gi0/0/1"),
                end(1002, "Gi0/0/2"),
                circuit_type="point_to_point",
                port_mbps=1000,
                down_mbps=500,
                up_mbps=100,
                carriers=[
                    {
                        "carrier": "Example Bell",
                        "role": "local_exchange",
                        "side": "a",
                        "carrier_circuit_id": "12/KXFU/000001",
                    }
                ],
            ),
            circuit(
                2002,
                "EXC-000124",
                end(1001, "Gi0/0/2", other_devices=[end(1004, "Gi0/0/2")]),
                {"carrier_network_id": hid(4001)},
                circuit_type="mpls",
                down_mbps=1.54,
            ),
            circuit(
                2003,
                "EXC-000125",
                end(1004, "Gi0/0/3"),
                {"carrier_network_id": hid(4002)},
                circuit_type="internet",
            ),
            circuit(
                2004, "EXC-000126", end(1002, "Gi0/0/3"), {"note": "Example Partner DC"}
            ),
        ],
    }


def write_bundle(tmp_path: Path, bundle: dict) -> Path:
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(bundle), encoding="utf-8")
    return path


def made(bundle: dict, last: dict | None = None) -> tuple[dict, list[str]]:
    imported = generate(bundle, last)
    return imported.part, imported.notes


def by(records: list[dict], field: str = "name") -> dict[str, dict]:
    return {r[field]: r for r in records}


def test_every_record_kind_is_written_with_its_hid(bundle: dict) -> None:
    part, _ = made(bundle)
    assert part["bundle"] == {
        "producer": "hirdir",
        "version": "0.9.27",
        "contract_version": "1.2.0",
        "generated_at": "2026-12-18T15:05:00Z",
        "time_zone": "America/New_York",
    }
    assert part["regions"] == [
        {"hid": hid(1), "name": "East"},
        {"hid": hid(2), "name": "South", "parent": "East"},
    ]
    assert by(part["sites"], "code") == {
        "exa": {
            "hid": hid(10),
            "code": "exa",
            "name": "Example Alpha",
            "region": "East",
            "latitude": 35.4676,
            "longitude": -97.5164,
            "time_zone": "America/Chicago",
        },
        "exb": {
            "hid": hid(11),
            "code": "exb",
            "name": "Example Bravo",
            "region": "South",
        },
    }
    assert part["locations"] == [
        {"hid": hid(20), "site": "exa", "name": "Main"},
        {"hid": hid(22), "site": "exa", "name": "Rack 1", "parent": "Main"},
    ]
    assert by(part["devices"])["exa-rtr-01"] == {
        "hid": hid(1001),
        "name": "exa-rtr-01",
        "hostname": "exa-rtr-01",
        "fqdn": "exa-rtr-01.example.net",
        "site": "exa",
        "site_hid": hid(10),
        "role": "wan-edge",
        "pid": "C8300-1N1S-6T",
        "model_name": "Catalyst 8300",
        "platform": "cisco_ios",
        "mgmt_ip": "192.0.2.10",
        "location": "Rack 1",
    }
    assert {d["name"]: d["role"] for d in part["devices"]} == {
        "exa-rtr-01": "wan-edge",
        "exa-rtr-02": "wan-edge",
        "exb-rtr-01": "distribution",
        "exa-sw-01": "access",
        "exa-fw-01": "access",
    }
    assert part["transports"] == [
        {
            "hid": hid(4001),
            "name": "Example Carrier MPLS",
            "kind": "private-wan",
            "carrier": "Example Carrier",
        },
        {"hid": hid(4002), "name": "Internet", "kind": "internet"},
    ]
    assert part["externals"] == [{"name": "Example Partner DC", "kind": "partner"}]
    topology = topology_of(Path("net.yaml"), None, part)
    assert topology.bundle and topology.bundle.time_zone == "America/New_York"


def test_each_circuit_is_a_wan_link_from_each_device_at_its_a_side(
    bundle: dict,
) -> None:
    part, _ = made(bundle)
    links = [Link.model_validate(ln) for ln in part["links"]]
    assert sorted(ln.id for ln in links) == [
        "exa-rtr-01:gigabitethernet0/0/1--exb-rtr-01:gigabitethernet0/0/2",
        "exa-rtr-01:gigabitethernet0/0/2--transport:Example Carrier MPLS",
        "exa-rtr-02:gigabitethernet0/0/2--transport:Example Carrier MPLS",
        "exa-rtr-02:gigabitethernet0/0/3--transport:Internet",
        "exb-rtr-01:gigabitethernet0/0/3--external:Example Partner DC",
    ]
    first = links[0]
    assert first.kind == "wan" and first.speed_mbps == 1000
    assert first.circuit and first.circuit.model_dump(exclude_defaults=True) == {
        "carrier": "Example Carrier",
        "circuit_hid": hid(2001),
        "carrier_hid": hid(3001),
        "enterprise_circuit_id": "EXC-000123",
        "circuit_type": "point_to_point",
        "carriers": [
            {
                "carrier": "Example Bell",
                "role": "local_exchange",
                "side": "a",
                "carrier_circuit_id": "12/KXFU/000001",
            }
        ],
        "port_mbps": 1000,
        "down_mbps": 500,
        "up_mbps": 100,
    }
    # Rates have no side: they are copied as they are (hirdir P-388).
    mpls = [ln for ln in links if ln.circuit and ln.circuit.down_mbps == 1.54]
    assert [ln.speed_mbps for ln in mpls] == [2, 2]
    internet = next(ln for ln in links if "Internet" in ln.id)
    assert internet.speed_mbps == 1000


def test_hirdir_intent(bundle: dict) -> None:
    part, notes = made(bundle)
    devices = by(part["devices"])
    # Ping counts as usual: it is watched, by ping alone.
    assert devices["exa-rtr-02"]["ping_only"] is True
    assert "priority" not in devices["exa-rtr-02"]
    assert devices["exb-rtr-01"]["priority"] == "ignored"
    assert devices["exa-sw-01"]["priority"] == "ignored"
    assert "ping_only" not in devices["exa-rtr-01"]
    assert "priority" not in devices["exa-rtr-01"]
    # A draft is left out, as is a site without a code, with its devices.
    assert "exb-fw-01" not in devices
    assert "exc-rtr-01" not in devices
    assert [s["code"] for s in part["sites"]] == ["exa", "exb"]
    assert notes == [
        "leaves out site 'Example Charlie': it has no code",
        "leaves out device 'exc-rtr-01': its site is not here",
        "draws device 'exa-fw-01' as access: no role for 'firewall'",
        "draws circuit 'EXC-000125' at 1000 Mb/s: no speed in hirdir",
        "draws circuit 'EXC-000126' at 1000 Mb/s: no speed in hirdir",
    ]


def test_a_device_with_no_function_or_no_site_says_so(bundle: dict) -> None:
    by(bundle["devices"])["exa-fw-01"]["function"] = None
    by(bundle["devices"])["exc-rtr-01"]["site_id"] = None
    part, notes = made(bundle)
    assert by(part["devices"])["exa-fw-01"]["role"] == "access"
    assert notes[:3] == [
        "leaves out site 'Example Charlie': it has no code",
        "leaves out device 'exc-rtr-01': it has no site",
        "draws device 'exa-fw-01' as access: it has no function",
    ]


def test_only_a_tombstone_or_a_retired_record_ends_one(bundle: dict) -> None:
    last, _ = made(bundle)
    later = copy.deepcopy(bundle)
    devices = by(later["devices"])
    later["devices"].remove(devices["exa-sw-01"])  # left out: kept
    later["devices"].remove(devices["exb-rtr-01"])  # ended by a tombstone
    later["tombstones"] = [
        {
            "entity": "device",
            "id": hid(1002),
            "hid": hid(1002),
            "retired_at": "2026-12-18T15:00:00Z",
            "reason": "retired",
        }
    ]
    later["regions"][1]["record_status"] = "retired"
    later["circuits"][2]["record_status"] = "retired"
    later["circuits"].pop(1)  # left out: kept
    part, notes = made(later, last)
    assert [d["name"] for d in part["devices"]] == [
        "exa-rtr-01",
        "exa-rtr-02",
        "exa-fw-01",
        "exa-sw-01",
    ]
    assert [r["name"] for r in part["regions"]] == ["East"]
    assert "region" not in by(part["sites"], "code")["exb"]
    assert notes == [
        "leaves out site 'Example Charlie': it has no code",
        "leaves out device 'exc-rtr-01': its site is not here",
        "draws device 'exa-fw-01' as access: no role for 'firewall'",
        "leaves out circuit 'EXC-000123': its Z side has a device that is not here",
        "leaves out circuit 'EXC-000126': its A side has a device that is not here",
        "keeps device 'exa-sw-01': the bundle leaves it out",
        "keeps circuit 'EXC-000124': the bundle leaves it out",
    ]
    ids = sorted(Link.model_validate(ln).id for ln in part["links"])
    assert ids == [
        "exa-rtr-01:gigabitethernet0/0/2--transport:Example Carrier MPLS",
        "exa-rtr-02:gigabitethernet0/0/2--transport:Example Carrier MPLS",
    ]
    assert "externals" not in part
    topology_of(Path("net.yaml"), None, part)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"contract": "netops/exchange/2"}, "not a bundle"),
        ({"contract_version": "2.0.0"}, "Sunstone reads 1.x"),
        ({"mode": "changes", "since": "c1"}, "a bundle of changes"),
    ],
)
def test_a_bundle_of_another_contract_is_refused(
    tmp_path: Path, bundle: dict, change: dict, message: str
) -> None:
    assert read_bundle(write_bundle(tmp_path, bundle))["contract_version"] == "1.2.0"
    with pytest.raises(BundleError, match=message):
        read_bundle(write_bundle(tmp_path, {**bundle, **change}))


OWN = {
    "devices": [{"name": "exa-sw-02", "site": "exa", "role": "access"}],
    "links": [
        {
            "a": {"device": "exa-rtr-01", "interface": "Gi0/1/0"},
            "b": {"device": "exa-sw-02", "interface": "Gi1/0/48"},
            "speed_mbps": 1000,
        }
    ],
    "priorities": {"tbd": "high"},
}


def test_the_loader_joins_the_two_parts(tmp_path: Path, bundle: dict) -> None:
    topology = tmp_path / "net.yaml"
    import_bundle(write_bundle(tmp_path, bundle), topology)
    # The generated part alone is a topology.
    assert len(load_topology(topology).devices) == 5
    topology.write_text(yaml.safe_dump(OWN), encoding="utf-8")
    joined = load_topology(topology)
    assert [d.name for d in joined.devices][-1] == "exa-sw-02"
    assert len(joined.links) == 6
    assert joined.priorities == {"tbd": "high"}


def test_a_record_in_both_parts_is_refused(tmp_path: Path, bundle: dict) -> None:
    topology = tmp_path / "net.yaml"
    import_bundle(write_bundle(tmp_path, bundle), topology)
    twice = {
        **OWN,
        "sites": [{"code": "exa", "name": "Again"}],
        "devices": [{"name": "exa-rtr-01", "site": "exa", "role": "core"}],
        "locations": [{"site": "exa", "name": "Main"}],
    }
    topology.write_text(yaml.safe_dump(twice), encoding="utf-8")
    with pytest.raises(TopologyError) as e:
        load_topology(topology)
    assert str(e.value).endswith(
        "net.yaml: defines again what net.source.yaml defines: site 'exa', "
        "location 'Main' at exa, device 'exa-rtr-01'"
    )


def test_an_import_that_does_not_load_writes_nothing(
    tmp_path: Path, bundle: dict
) -> None:
    topology = tmp_path / "net.yaml"
    path = write_bundle(tmp_path, bundle)
    import_bundle(path, topology)
    before = source_path(topology).read_text(encoding="utf-8")
    assert before.startswith("# Written by sunstone import")
    assert "&id" not in before  # no YAML anchors
    # Two circuits on one port.
    bundle["circuits"][2]["a"] = end(1001, "Gi0/0/1")
    with pytest.raises(TopologyError, match="is used by 2 links"):
        import_bundle(write_bundle(tmp_path, bundle), topology)
    assert source_path(topology).read_text(encoding="utf-8") == before
    assert not source_path(topology).with_name("net.source.yaml.new").exists()


def test_the_command_imports_and_check_warns_of_another_zone(
    tmp_path: Path,
    bundle: dict,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    topology = tmp_path / "net.yaml"
    path = write_bundle(tmp_path, bundle)
    run = ["sunstone", "import", str(path), "--topology", str(topology)]
    monkeypatch.setattr("sys.argv", run)
    with pytest.raises(SystemExit) as done:
        main()
    assert done.value.code == 0
    out = capsys.readouterr().out.splitlines()
    assert (
        out[0] == "sunstone import: leaves out site 'Example Charlie': it has no code"
    )
    assert out[-1] == (
        f"sunstone import: wrote {tmp_path / 'net.source.yaml'}: 2 sites, "
        "5 devices, 5 links; the server takes it at its next start"
    )
    check = [
        "sunstone",
        "check",
        "--topology",
        str(topology),
        "--state-dir",
        str(tmp_path),
        "--time-zone",
        "America/Chicago",
    ]
    monkeypatch.setattr("sys.argv", check)
    with pytest.raises(SystemExit) as done:
        main()
    assert done.value.code == 0
    out = capsys.readouterr().out
    assert (
        "sunstone check: warning: hirdir shows every time in America/New_York; "
        "set one zone in both"
    ) in out
    # And names each circuit drawn at a speed hirdir does not give.
    assert (
        "sunstone check: warning: circuit 'EXC-000125': No speed in hirdir: "
        "drawn at 1000 Mb/s\n"
        "sunstone check: warning: circuit 'EXC-000126': No speed in hirdir: "
        "drawn at 1000 Mb/s\n"
    ) in out
    monkeypatch.setattr("sys.argv", [*check[:-1], "America/New_York"])
    with pytest.raises(SystemExit):
        main()
    assert "shows every time in" not in capsys.readouterr().out


def test_a_new_generated_part_is_taken_at_a_restart(
    tmp_path: Path, bundle: dict
) -> None:
    topology = tmp_path / "net.yaml"
    import_bundle(write_bundle(tmp_path, bundle), topology)
    app = create_app(topology, warm=False)
    bundle["devices"][4]["name"] = "exa-fw-02"
    import_bundle(write_bundle(tmp_path, bundle), topology)
    assert "exa-fw-01" in {d.name for d in app.state.topology.devices}
    again = create_app(topology, warm=False)
    names = {d.name for d in again.state.topology.devices}
    assert "exa-fw-02" in names and "exa-fw-01" not in names


AT = datetime(2026, 12, 18, 15, 0, tzinfo=UTC)


def test_a_device_watched_by_ping_alone_gives_no_port_readings(bundle: dict) -> None:
    part, _ = made(bundle)
    state = SimulatedState(topology_of(Path("net.yaml"), None, part)).snapshot(AT)
    ports = {i.device for i in state.interfaces}
    assert "exa-rtr-02" in {d.device for d in state.devices}
    assert "exa-rtr-02" not in ports
    assert "exa-rtr-01" in ports


def test_what_ends_a_record_or_moves_it(bundle: dict) -> None:
    devices = by(bundle["devices"])
    devices["exa-fw-01"]["admin_state"] = "retired"
    devices["exb-rtr-01"]["location_id"] = hid(20)  # a location at another site
    bundle["tombstones"] = [{"entity": "device", "id": hid(1010), "reason": "retired"}]
    bundle["circuits"][2]["z"] = {"carrier_network_id": hid(4001)}  # Internet
    part, _ = made(bundle)
    devices = by(part["devices"])
    assert "exa-fw-01" not in devices  # retired
    assert "exa-sw-01" not in devices  # a tombstone, though still in its list
    assert "location" not in devices["exb-rtr-01"]
    mpls = by(part["transports"])["Example Carrier MPLS"]
    assert mpls["kind"] == "internet"


def _rename_main(later: dict) -> None:
    """Rack 1 has no device and drops out; Main, which it is in, is renamed."""
    later["locations"].pop(1)
    later["devices"][0]["location_id"] = hid(20)
    later["locations"][0]["name"] = "Hall"


def _rename_region(later: dict) -> None:
    """Site exb has no device and drops out; its region is renamed."""
    later["sites"].pop(1)
    later["devices"].pop(2)
    later["tombstones"] = [{"entity": "device", "id": hid(1002), "reason": "retired"}]
    later["regions"][1]["name"] = "Southern"


def _recode_site(later: dict) -> None:
    """Rack 1 has no device and drops out; its site takes a new code."""
    later["locations"].pop(1)
    later["devices"][0]["location_id"] = hid(20)
    later["sites"][0]["code"] = "exa1"


def _end_site(later: dict) -> None:
    """A tombstone ends site exb; its device drops out."""
    later["sites"].pop(1)
    later["devices"].pop(2)
    later["tombstones"] = [{"entity": "site", "id": hid(11), "reason": "retired"}]


def _end_device(later: dict) -> None:
    """A tombstone ends exa-rtr-02; its circuit into MPLS drops out."""
    later["circuits"].pop(1)
    later["devices"].pop(1)
    later["tombstones"] = [{"entity": "device", "id": hid(1004), "reason": "retired"}]


@pytest.mark.parametrize(
    ("change", "note"),
    [
        (_rename_main, "leaves out location 'Rack 1' at exa: what it names is gone"),
        (_rename_region, "leaves out site 'exb': what it names is gone"),
        (_recode_site, "leaves out location 'Rack 1' at exa: what it names is gone"),
        (_end_site, "leaves out device 'exb-rtr-01': what it names is gone"),
        (_end_device, "leaves out circuit 'EXC-000124': what it names is gone"),
    ],
)
def test_a_kept_record_that_names_one_gone_is_left_out(
    bundle: dict, change, note: str
) -> None:
    last, _ = made(bundle)
    later = copy.deepcopy(bundle)
    change(later)
    part, notes = made(later, last)
    assert note in notes
    topology_of(Path("net.yaml"), None, part)  # every later import loads


def test_the_device_that_stays_on_a_kept_circuit_keeps_its_link(bundle: dict) -> None:
    last, _ = made(bundle)
    later = copy.deepcopy(bundle)
    _end_device(later)
    part, notes = made(later, last)
    ids = [Link.model_validate(ln).id for ln in part["links"]]
    assert "exa-rtr-01:gigabitethernet0/0/2--transport:Example Carrier MPLS" in ids
    assert "keeps circuit 'EXC-000124': the bundle leaves it out" in notes


def test_a_name_that_repeats_takes_its_path(bundle: dict) -> None:
    bundle["locations"] += [
        {"id": hid(23), "hid": hid(23), "site_id": hid(10), "name": "Building B"},
        {
            "id": hid(24),
            "hid": hid(24),
            "site_id": hid(10),
            "name": "Rack 1",
            "parent_id": hid(23),
        },
    ]
    bundle["devices"][4]["location_id"] = hid(24)  # exa-fw-01
    bundle["regions"] += [
        {"id": hid(3), "hid": hid(3), "name": "West"},
        {"id": hid(4), "hid": hid(4), "name": "South", "parent_id": hid(3)},
    ]
    bundle["sites"][1]["region_id"] = hid(4)
    part, _ = made(bundle)
    assert [(x["name"], x.get("parent")) for x in part["locations"]] == [
        ("Main", None),
        ("Main / Rack 1", "Main"),
        ("Building B", None),
        ("Building B / Rack 1", "Building B"),
    ]
    devices = by(part["devices"])
    assert devices["exa-rtr-01"]["location"] == "Main / Rack 1"
    assert devices["exa-fw-01"]["location"] == "Building B / Rack 1"
    assert [(r["name"], r.get("parent")) for r in part["regions"]] == [
        ("East", None),
        ("East / South", "East"),
        ("West", None),
        ("West / South", "West"),
    ]
    assert by(part["sites"], "code")["exb"]["region"] == "West / South"
    topology_of(Path("net.yaml"), None, part)


def test_a_bundle_without_hids_ends_a_retired_record(bundle: dict) -> None:
    for records in bundle.values():
        for r in records if isinstance(records, list) else []:
            r.pop("hid", None)
    last, _ = made(bundle)
    later = copy.deepcopy(bundle)
    by(later["devices"])["exa-rtr-02"]["record_status"] = "retired"
    by(later["devices"])["exa-fw-01"]["admin_state"] = "retired"
    later["circuits"][3]["record_status"] = "retired"
    part, notes = made(later, last)
    assert "exa-rtr-02" not in by(part["devices"])
    assert "exa-fw-01" not in by(part["devices"])
    assert not [n for n in notes if n.startswith("keeps")]


def test_the_notes_say_what_to_fix(bundle: dict) -> None:
    bundle["circuits"][0]["a"]["other_devices"] = [end(1004, "Gi0/0/9")]
    bundle["circuits"][0]["z"]["other_devices"] = [end(1012, "Gi0/0/8")]  # a draft
    bundle["carrier_networks"][1]["record_status"] = "retired"
    bundle["circuits"][3]["a"] = {"device_id": hid(1002)}
    bundle["circuits"][1]["a"]["device_id"] = None  # its other device stays
    _, notes = made(bundle)
    assert notes[3:] == [
        "leaves device 'exa-rtr-02' off circuit 'EXC-000123': "
        "its link joins only the main device of each side",
        f"leaves device '{hid(1012)}' off circuit 'EXC-000123': "
        "its link joins only the main device of each side",
        "leaves out an A side of circuit 'EXC-000124': it has no device",
        "leaves out circuit 'EXC-000125': its carrier network is retired, a draft, "
        "or not in the bundle",
        "leaves out circuit 'EXC-000126': "
        "its A side has device 'exb-rtr-01' with no port",
    ]


def test_a_generated_part_that_is_not_a_mapping_is_refused() -> None:
    own = {"sites": [{"code": "exa", "name": "Example Alpha"}], "devices": []}
    with pytest.raises(TopologyError, match="net.source.yaml: not a generated part"):
        topology_of(Path("net.yaml"), {**own, "links": []}, ["not", "a", "mapping"])


HAND_WRITTEN = {
    "sites": [
        {"code": "exa", "name": "Example Alpha"},
        {"code": "exb", "name": "Example Bravo"},
    ],
    "devices": [
        {"name": "r1", "hostname": "exa-rtr-01", "site": "exa", "role": "wan-edge"},
        {"name": "r2", "mgmt_ip": "192.0.2.11", "site": "exb", "role": "distribution"},
    ],
    "links": [
        {
            "a": {"device": "r1", "interface": "Gi0/0/1"},
            "b": {"device": "r2", "interface": "Gi0/0/2"},
            "speed_mbps": 1000,
        }
    ],
}


def saved(client: TestClient) -> tuple[dict, list, dict]:
    """The tags, the saved layout's nodes, and its path, as the page reads them."""
    tags = {
        o["target"]["id"]: o["value"]
        for o in client.get("/api/overrides").json()["overrides"]
    }
    layout = client.get("/api/layouts/Core").json()
    return tags, sorted(layout["positions"]), layout["settings"]["path"]


def test_saved_state_follows_a_first_match_a_rename_and_a_replacement(
    tmp_path: Path, bundle: dict, clock
) -> None:
    """SI-01 with SI-09, end to end (D-07, D-03)."""
    topology = tmp_path / "net.yaml"
    topology.write_text(yaml.safe_dump(HAND_WRITTEN), encoding="utf-8")
    hand = TestClient(create_app(topology, warm=False, now=clock))
    for name, value in (("r1", "lab"), ("r2", "spare")):
        tag = {"target": {"kind": "device", "id": name}, "kind": "tag", "value": value}
        made = hand.post("/api/overrides", json={**tag, "by": "Ann"})
        assert made.status_code == 201
    layout = {
        "settings": {
            "scope": "path",
            "layout": "force",
            "grouped": True,
            "hops": 2,
            "path": {"from": "r1", "to": "r2"},
            "expanded": ["exa"],
        },
        "positions": {"r1": {"x": 1, "y": 2}, "r2": {"x": 3, "y": 4}},
    }
    assert hand.put("/api/layouts/Core", json=layout).status_code == 200

    # The first import proposes the matches, and the own part still holds them.
    by(bundle["devices"])["exb-rtr-01"]["management_addresses"] = [
        {"address": "192.0.2.11", "primary": True}
    ]
    with pytest.raises(TopologyError, match="defines again") as refused:
        import_bundle(write_bundle(tmp_path, bundle), topology)
    matches = matches_path(topology)
    assert refused.value.__notes__ == [
        f"proposes 4 first matches in {matches}: check each, then set confirmed: true"
    ]
    text = matches.read_text(encoding="utf-8")
    assert yaml.safe_load(text) == {
        "confirmed": False,
        "devices": {"r1": hid(1001), "r2": hid(1002)},
        "sites": {"exa": hid(10), "exb": hid(11)},
    }
    assert "# device 'exa-rtr-01', by host name" in text  # r1's field
    assert "# device 'exb-rtr-01', by address" in text
    assert confirmed_matches(topology) == {}

    # A person confirms them, and takes out of the own part what hirdir holds.
    matches.write_text(text.replace("confirmed: false", "confirmed: true"))
    topology.write_text("{}\n", encoding="utf-8")
    imported = import_bundle(write_bundle(tmp_path, bundle), topology)
    assert not [n for n in imported.notes if n.startswith("proposes")]
    assert matches.read_text(encoding="utf-8") != text  # confirmed, and kept
    first = TestClient(create_app(topology, warm=False, now=clock))
    assert saved(first) == (
        {"exa-rtr-01": "lab", "exb-rtr-01": "spare"},
        ["exa-rtr-01", "exb-rtr-01"],
        {"from": "exa-rtr-01", "to": "exb-rtr-01"},
    )

    # hirdir renames one device and replaces the other's hardware.
    later = json.loads(json.dumps(bundle).replace(hid(1002), hid(1003)))
    by(later["devices"])["exa-rtr-01"]["name"] = "exa-rtr-01-new"
    by(later["devices"])["exb-rtr-01"]["replaces"] = [hid(1002)]
    later["tombstones"] = [
        {
            "entity": "device",
            "id": hid(1002),
            "hid": hid(1002),
            "reason": "replaced",
            "replaced_by": hid(1003),
        }
    ]
    import_bundle(write_bundle(tmp_path, later), topology)
    again = TestClient(create_app(topology, warm=False, now=clock))
    assert saved(again) == (
        {"exa-rtr-01-new": "lab", "exb-rtr-01": "spare"},
        ["exa-rtr-01-new", "exb-rtr-01"],
        {"from": "exa-rtr-01-new", "to": "exb-rtr-01"},
    )
    assert by(load_topology(topology).model_dump()["devices"])["exb-rtr-01"][
        "replaces"
    ] == [hid(1002)]


def test_a_first_match_that_is_not_unique_is_named_and_not_proposed(
    tmp_path: Path, bundle: dict
) -> None:
    topology = tmp_path / "net.yaml"
    own = {
        "sites": [{"code": "EXA", "name": "Example Alpha"}],
        "devices": [
            {"name": "r1", "hostname": "exa-fw-01", "site": "EXA", "role": "access"},
            {  # one by address, another by FQDN
                "name": "r3",
                "fqdn": "exa-rtr-02.example.net",
                "mgmt_ip": "192.0.2.10",
                "site": "EXA",
                "role": "access",
            },
            {"name": "r4", "hostname": "exb-rtr-01", "site": "EXA", "role": "access"},
            {
                "name": "r5",
                "fqdn": "EXB-RTR-01.example.net",
                "site": "EXA",
                "role": "access",
            },
            {"name": "r6", "site": "EXA", "role": "access"},  # no match
        ],
        "links": [],
    }
    topology.write_text(yaml.safe_dump(own), encoding="utf-8")
    with pytest.raises(TopologyError):
        import_bundle(write_bundle(tmp_path, bundle), topology)
    text = matches_path(topology).read_text(encoding="utf-8")
    assert yaml.safe_load(text) == {
        "confirmed": False,
        "devices": {"r1": hid(1011)},
        "sites": {"EXA": hid(10)},
    }
    assert text.endswith(
        "# Not unique, so not proposed: device 'r3' matches device 'exa-rtr-01', "
        "device 'exa-rtr-02'\n"
        "# Not unique, so not proposed: device 'r4' matches device 'exb-rtr-01'\n"
        "# Not unique, so not proposed: device 'r5' matches device 'exb-rtr-01'\n"
    )
    # No later import proposes again, but each says the matches wait.
    with pytest.raises(TopologyError) as again:
        import_bundle(write_bundle(tmp_path, bundle), topology)
    assert again.value.__notes__ == [
        f"warning: the first matches in {matches_path(topology)} are not "
        "confirmed: check each, then set confirmed: true"
    ]
    assert matches_path(topology).read_text(encoding="utf-8") == text
    # A person who deletes every line of a kind leaves it empty.
    matches_path(topology).write_text(
        f"confirmed: true\ndevices:\nsites: {{EXA: {hid(10)}}}\n"
    )
    assert confirmed_matches(topology) == {hid(10): "EXA"}
    # A person who matches one HID twice is told so.
    matches_path(topology).write_text(
        f"confirmed: true\ndevices: {{r1: {hid(1011)}, r6: {hid(1011)}}}\n"
    )
    with pytest.raises(TopologyError, match=f"matched twice: {hid(1011)}"):
        confirmed_matches(topology)


def test_a_match_proposes_only_an_hid_of_the_right_form(
    tmp_path: Path, bundle: dict
) -> None:
    topology = tmp_path / "net.yaml"
    topology.write_text(yaml.safe_dump(HAND_WRITTEN), encoding="utf-8")
    by(bundle["devices"])["exa-rtr-01"]["hid"] = f"{hid(1001)}\nconfirmed: true"
    with pytest.raises(TopologyError):
        import_bundle(write_bundle(tmp_path, bundle), topology)
    text = matches_path(topology).read_text(encoding="utf-8")
    assert yaml.safe_load(text) == {
        "confirmed": False,
        "sites": {"exa": hid(10), "exb": hid(11)},
    }


def mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def test_each_file_takes_the_topology_files_group_and_mode(
    tmp_path: Path, bundle: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The service reads the part as it reads the topology file, whatever
    the umask of the person who imports."""
    topology = tmp_path / "net.yaml"
    topology.write_text(yaml.safe_dump(HAND_WRITTEN), encoding="utf-8")
    topology.chmod(0o640)
    old = os.umask(0o077)
    try:
        with pytest.raises(TopologyError):
            import_bundle(write_bundle(tmp_path, bundle), topology)
        assert mode(matches_path(topology)) == 0o640
        topology.write_text("{}\n", encoding="utf-8")
        import_bundle(write_bundle(tmp_path, bundle), topology)
        assert mode(source_path(topology)) == 0o640
        # Without a topology file, as the package installs one.
        topology.unlink()
        source_path(topology).chmod(0o600)
        import_bundle(write_bundle(tmp_path, bundle), topology)
        assert mode(source_path(topology)) == 0o640
    finally:
        os.umask(old)
    # Root also gives it the topology file's group.
    topology.write_text("{}\n", encoding="utf-8")
    owners: list[tuple[str, int, int]] = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(
        os, "chown", lambda p, u, g: owners.append((Path(p).name, u, g))
    )
    import_bundle(write_bundle(tmp_path, bundle), topology)
    assert owners == [("net.source.yaml.new", -1, topology.stat().st_gid)]


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_an_import_that_cannot_write_says_so(
    tmp_path: Path,
    bundle: dict,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "etc"
    folder.mkdir(mode=0o555)
    path = write_bundle(tmp_path, bundle)
    topology = folder / "net.yaml"
    run = ["sunstone", "import", str(path), "--topology", str(topology)]
    monkeypatch.setattr("sys.argv", run)
    with pytest.raises(SystemExit) as done:
        main()
    assert done.value.code == 1
    assert capsys.readouterr().err == (
        f"sunstone import: cannot write {folder / 'net.source.yaml'}: "
        "Permission denied\n"
    )


def test_a_refusal_says_each_problem_in_a_line_of_its_own(
    tmp_path: Path,
    bundle: dict,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    topology = tmp_path / "net.yaml"
    path = write_bundle(tmp_path, bundle)
    import_bundle(path, topology)
    own: dict = copy.deepcopy(OWN)
    own["links"][0]["b"]["device"] = "exa-sw-03"
    own["devices"].append({"name": "exa-sw-04", "site": "exa"})
    topology.write_text(yaml.safe_dump(own), encoding="utf-8")
    for command in (["import", str(path)], ["check"]):
        run = ["sunstone", *command, "--topology", str(topology)]
        monkeypatch.setattr("sys.argv", run)
        with pytest.raises(SystemExit) as done:
            main()
        assert done.value.code == 1
        assert capsys.readouterr().err.splitlines() == [
            f"sunstone {command[0]}: {topology}: devices.6.role: Field required"
        ]
    del own["devices"][1]
    topology.write_text(yaml.safe_dump(own), encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv", ["sunstone", "import", str(path), "--topology", str(topology)]
    )
    with pytest.raises(SystemExit):
        main()
    assert capsys.readouterr().err.splitlines() == [
        f"sunstone import: {topology}: link {hid(1001)}:gigabitethernet0/1/0"
        "--exa-sw-03:gigabitethernet1/0/48 references unknown device 'exa-sw-03'"
    ]


def test_check_and_import_say_while_the_first_matches_wait(
    tmp_path: Path,
    bundle: dict,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    topology = tmp_path / "net.yaml"
    topology.write_text(yaml.safe_dump(HAND_WRITTEN), encoding="utf-8")
    path = write_bundle(tmp_path, bundle)
    with pytest.raises(TopologyError):
        import_bundle(path, topology)
    topology.write_text("{}\n", encoding="utf-8")  # the hand-written taken out
    warning = (
        f"warning: the first matches in {matches_path(topology)} are not "
        "confirmed: check each, then set confirmed: true"
    )
    assert warning in import_bundle(path, topology).notes
    check = ["sunstone", "check", "--topology", str(topology)]
    monkeypatch.setattr("sys.argv", [*check, "--state-dir", str(tmp_path)])
    with pytest.raises(SystemExit) as done:
        main()
    assert done.value.code == 0
    assert capsys.readouterr().out.splitlines()[0] == f"sunstone check: {warning}"
    text = matches_path(topology).read_text(encoding="utf-8")
    matches_path(topology).write_text(
        text.replace("confirmed: false", "confirmed: true")
    )
    with pytest.raises(SystemExit):
        main()
    assert "first matches" not in capsys.readouterr().out
    assert not [n for n in import_bundle(path, topology).notes if "matches" in n]
