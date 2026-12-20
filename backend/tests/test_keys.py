"""hirdir's HID as a record's key, and link ids by it (SI-01, D-12)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError

from sunstone.api import create_app
from sunstone.changes import Change, ChangeStore, applied
from sunstone.discovery import Fix
from sunstone.impact import Network
from sunstone.incidents import IncidentStore
from sunstone.keys import SavedKeys
from sunstone.layouts import DeviceCenter, LayoutIn, LayoutStore, LinksCenter
from sunstone.model import (
    Circuit,
    Device,
    Lag,
    Link,
    Location,
    Region,
    Site,
    Topology,
    Transport,
    link_id,
    record_key,
)
from sunstone.operations import OperationsStore, WindowIn
from sunstone.overrides import OverrideIn, OverrideStore, Target, apply, new_override

H1 = "0193a8e2-6c1f-7a10-8b2c-3d4e5f601001"
H2 = "0193a8e2-6c1f-7a10-8b2c-3d4e5f601002"
H3 = "0193a8e2-6c1f-7a10-8b2c-3d4e5f601003"
H4 = "0193a8e2-6c1f-7a10-8b2c-3d4e5f601004"
H5 = "0193a8e2-6c1f-7a10-8b2c-3d4e5f601005"


def test_records_take_an_hid(topology_data: dict) -> None:
    topology_data["sites"][0]["hid"] = H1
    topology_data["devices"][0].update(hid=H2, site_hid=H1)
    topology_data["regions"] = [{"name": "South", "hid": H3}]
    topology_data["locations"] = [{"site": "DAL", "name": "Hall 1", "hid": H4}]
    topology_data["transports"] = [{"name": "MPLS", "kind": "private-wan", "hid": H5}]
    topology = Topology.model_validate(topology_data)
    assert topology.sites[0].hid == H1
    assert (topology.devices[0].hid, topology.devices[0].site_hid) == (H2, H1)
    assert topology.devices[1].hid is None
    assert topology.regions[0].hid == H3
    assert topology.locations[0].hid == H4
    assert topology.transports[0].hid == H5


def test_a_circuit_takes_its_hids() -> None:
    circuit = Circuit.model_validate(
        {
            "carrier": "Carrier A",
            "circuit_hid": H1,
            "carrier_hid": H2,
            "carriers": [{"carrier": "Carrier B", "carrier_hid": H3}],
        }
    )
    assert (circuit.circuit_hid, circuit.carrier_hid) == (H1, H2)
    assert circuit.carriers[0].carrier_hid == H3


@pytest.mark.parametrize(
    "hid",
    [
        H1.upper(),
        "0193a8e2-6c1f-4a10-8b2c-3d4e5f601001",  # version 4
        "0193a8e26c1f7a108b2c3d4e5f601001",
        "",
    ],
)
def test_an_hid_is_a_lower_case_uuid7(hid: str) -> None:
    with pytest.raises(ValidationError, match="hid"):
        Device.model_validate({"name": "r1", "site": "DAL", "role": "core", "hid": hid})


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda d: [x.update(hid=H1) for x in d["devices"]],
            f"hid {H1} is on 2 records",
        ),
        (
            lambda d: (d["sites"][0].update(hid=H1), d["devices"][0].update(hid=H1)),
            f"hid {H1} is on 2 records",
        ),
        (
            lambda d: d["devices"][0].update(site_hid=H1),
            f"device 'r1' has site_hid {H1}, which is not the hid of site 'DAL'",
        ),
        (
            lambda d: (
                d["sites"][0].update(hid=H2),
                d["devices"][0].update(site_hid=H1),
            ),
            f"device 'r1' has site_hid {H1}, which is not the hid of site 'DAL'",
        ),
    ],
)
def test_hids_are_checked(topology_data: dict, change, message: str) -> None:
    change(topology_data)
    with pytest.raises(ValidationError, match=message):
        Topology.model_validate(topology_data)


@pytest.mark.parametrize(
    ("record", "key"),
    [
        (Device(name="r1", site="DAL", role="core"), "r1"),
        (Device(name="r1", site="DAL", role="core", hid=H1), H1),
        (Site(code="DAL", name="Dallas"), "DAL"),
        (Site(code="DAL", name="Dallas", hid=H1), H1),
        (Region(name="South"), "South"),
        (Region(name="South", hid=H1), H1),
        (Location(site="DAL", name="Hall 1"), "DAL/Hall 1"),
        (Location(site="DAL", name="Hall 1", hid=H1), H1),
        (Transport(name="MPLS", kind="private-wan"), "MPLS"),
        (Transport(name="MPLS", kind="private-wan", hid=H1), H1),
    ],
)
def test_a_record_is_keyed_by_its_hid_else_as_before(record, key: str) -> None:
    assert record_key(record) == key


def _link(a: dict, b: dict) -> Link:
    return Link.model_validate({"a": a, "b": b, "speed_mbps": 1})


def test_a_link_id_is_made_of_device_keys_and_ports() -> None:
    a = {"device": "r1", "interface": "Te1/0/1"}
    b = {"device": "r2", "interface": "TenGigabitEthernet 1/0/49"}
    devices = {"r1": H1, "r2": "r2"}
    expected = f"{H1}:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/49"
    assert link_id(_link(a, b), devices, {}) == expected
    assert link_id(_link(b, a), devices, {}) == expected


def test_a_link_id_keeps_through_a_rename() -> None:
    before = _link(
        {"device": "r1", "interface": "Gi1/0/1"},
        {"device": "r2", "interface": "Gi1/0/2"},
    )
    after = _link(
        {"device": "r1-new", "interface": "GigabitEthernet1/0/1"},
        {"device": "r2", "interface": "Gi1/0/2"},
    )
    assert link_id(before, {"r1": H1}, {}) == link_id(after, {"r1-new": H1}, {})


def test_a_link_id_names_a_transport_by_its_key_and_an_external_by_name() -> None:
    a = {"device": "r1", "interface": "Gi0/0"}
    into = _link(a, {"transport": "MPLS"})
    assert link_id(into, {}, {"MPLS": H2}) == f"r1:gigabitethernet0/0--transport:{H2}"
    assert link_id(into, {}, {}) == "r1:gigabitethernet0/0--transport:MPLS"
    out = _link(a, {"external": "Cloud", "interface": "Gi 0/1"})
    assert link_id(out, {}, {}) == (
        "external:Cloud:gigabitethernet0/1--r1:gigabitethernet0/0"
    )
    bare = _link(a, {"external": "Cloud"})
    assert link_id(bare, {}, {}) == "external:Cloud--r1:gigabitethernet0/0"


def test_a_port_channel_id_is_made_the_same_way() -> None:
    lag = Lag.model_validate(
        {
            "a": {"device": "r2", "interface": "Port-channel10"},
            "b": {"device": "r1", "interface": "Po10"},
        }
    )
    assert link_id(lag, {"r1": H1}, {}) == f"{H1}:port-channel10--r2:port-channel10"


def test_a_topology_ids_its_links_by_its_devices_keys(topology_data: dict) -> None:
    topology_data["devices"][0]["hid"] = H1
    topology = Topology.model_validate(topology_data)
    renamed = Topology.model_validate(_renamed(topology_data, "r1", "core-a"))
    assert topology.links[0].id == renamed.links[0].id
    assert (
        topology.links[0].id
        == f"{H1}:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/49"
    )


def _renamed(data: dict, old: str, new: str) -> dict:
    """A topology's data with a device renamed, as hirdir would rename it."""
    text = json.dumps(data).replace(f'"{old}"', f'"{new}"')
    return json.loads(text)


def test_a_devices_problems_are_named_by_its_key(topology_data: dict) -> None:
    topology_data["devices"][0]["hid"] = H1
    network = Network(Topology.model_validate(topology_data))
    assert network.keys == {"r1": H1, "r2": "r2"}


class TestSavedKeys:
    def test_a_record_is_saved_by_its_key_and_read_by_its_name(
        self, topology_data: dict
    ) -> None:
        topology_data["devices"][0]["hid"] = H1
        topology_data["sites"][0]["hid"] = H2
        keys = SavedKeys(Topology.model_validate(topology_data))
        assert keys.key("device", "r1") == H1
        assert keys.key("device", "r2") == "r2"
        assert keys.key("site", "DAL") == H2
        assert keys.key("tunnel", "t1") == "t1"
        assert keys.name("device", H1) == "r1"
        assert keys.name("site", H2) == "DAL"
        assert keys.name("device", "gone") == "gone"

    def test_a_rename_in_hirdir_keeps_what_was_saved(self, topology_data: dict) -> None:
        topology_data["devices"][0]["hid"] = H1
        before = SavedKeys(Topology.model_validate(topology_data))
        saved = before.key("device", "r1")
        after = SavedKeys(
            Topology.model_validate(_renamed(topology_data, "r1", "core-a"))
        )
        assert after.name("device", saved) == "core-a"

    def test_a_first_hid_moves_what_was_saved_by_name(
        self, topology_data: dict
    ) -> None:
        old = Topology.model_validate(topology_data)
        saved_link = old.links[0].id
        topology_data["devices"][0]["hid"] = H1
        topology = Topology.model_validate(topology_data)
        keys = SavedKeys(topology)
        assert keys.name("device", "r1") == "r1"
        assert keys.name("link", saved_link) == topology.links[0].id
        assert keys.problem("outage:r1") == f"outage:{H1}"
        assert keys.problem(f"down:{saved_link}") == f"down:{topology.links[0].id}"

    def test_a_link_saved_by_0_15_0_moves(self, topology_data: dict) -> None:
        topology = Topology.model_validate(topology_data)
        keys = SavedKeys(topology)
        assert keys.name("link", "r1:Te1/0/1--r2:Te1/0/49") == topology.links[0].id
        assert keys.problem("load:r1:Te1/0/1--r2:Te1/0/49") == (
            f"load:{topology.links[0].id}"
        )

    def test_a_replaced_device_takes_what_was_saved(self, topology_data: dict) -> None:
        topology_data["devices"][0]["hid"] = H1
        old = Topology.model_validate(topology_data)
        topology_data["devices"][0].update(hid=H2, replaces=[H1])
        new = Topology.model_validate(topology_data)
        keys = SavedKeys(new)
        assert keys.name("device", H1) == "r1"
        assert keys.name("link", old.links[0].id) == new.links[0].id
        assert keys.problem(f"outage:{H1}") == f"outage:{H2}"

    def test_a_key_a_record_holds_now_stays_its_own(self, topology_data: dict) -> None:
        topology_data["devices"][0]["hid"] = H1
        topology_data["devices"][1].update(hid=H2, replaces=[H1])
        for devices in (topology_data["devices"], topology_data["devices"][::-1]):
            keys = SavedKeys(
                Topology.model_validate({**topology_data, "devices": devices})
            )
            assert keys.name("device", H1) == "r1"
            assert keys.problem(f"outage:{H1}") == f"outage:{H1}"

    def test_a_finding_moves_its_link_only(self, topology_data: dict) -> None:
        topology_data["devices"][0]["hid"] = H1
        topology_data["links"].append(
            {
                "a": {"device": "r1", "interface": "Te1/0/2"},
                "b": {"device": "r2", "interface": "Te1/0/50"},
                "speed_mbps": 10000,
            }
        )
        topology = Topology.model_validate(topology_data)
        keys = SavedKeys(topology)
        one, two = (link.id for link in topology.links)
        assert keys.finding("not-seen:r1:Te1/0/1--r2:Te1/0/49") == f"not-seen:{one}"
        assert keys.finding("silent:r1") == "silent:r1"
        old = "leaf:r1:Te1/0/1--r2:Te1/0/49--r1:Te1/0/2--r2:Te1/0/50"
        assert keys.finding(old) == "leaf:" + "--".join(sorted([one, two]))

    def test_a_confirmed_match_moves_a_hand_written_name(
        self, topology_data: dict
    ) -> None:
        hand = Topology.model_validate(topology_data)
        data = _renamed(topology_data, "r1", "core-a")
        data["devices"][0]["hid"] = H1
        new = Topology.model_validate(data)
        keys = SavedKeys(new, {H1: "r1"})
        assert keys.name("device", "r1") == "core-a"
        assert keys.name("link", hand.links[0].id) == new.links[0].id
        assert keys.problem("outage:r1") == f"outage:{H1}"


def test_overrides_are_saved_by_key_and_read_by_name(
    topology_data: dict, tmp_path
) -> None:
    topology_data["devices"][0]["hid"] = H1
    topology = Topology.model_validate(topology_data)
    path = tmp_path / "overrides.json"
    made = new_override(
        OverrideIn.model_validate(
            {
                "target": {"kind": "device", "id": "r1"},
                "kind": "tag",
                "value": "lab",
                "by": "Ann",
            }
        ),
        datetime(2026, 1, 1, tzinfo=UTC),
    )
    OverrideStore(path, SavedKeys(topology)).save([made])
    assert json.loads(path.read_text())["overrides"][0]["target"]["id"] == H1
    renamed = Topology.model_validate(_renamed(topology_data, "r1", "core-a"))
    read = OverrideStore(path, SavedKeys(renamed)).overrides()
    assert read[0].target.id == "core-a"


def test_saved_operations_move_to_the_key_now(topology_data: dict, tmp_path) -> None:
    hand = Topology.model_validate(topology_data)
    path = tmp_path / "operations.json"
    window = {
        "title": "Swap",
        "start": "2026-01-01T00:00:00Z",
        "end": "2026-01-01T01:00:00Z",
        "targets": [
            {"kind": "device", "id": "r1"},
            {"kind": "links", "ids": ["r1:Te1/0/1--r2:Te1/0/49"]},
        ],
        "by": "Ann",
        "id": "w1",
        "saved_at": "2026-01-01T00:00:00Z",
    }
    ack = {"problem": "outage:r1", "by": "Ann", "at": "2026-01-01T00:00:00Z"}
    path.write_text(json.dumps({"windows": [window], "acks": [ack]}))
    data = _renamed(topology_data, "r1", "core-a")
    data["devices"][0]["hid"] = H1
    topology = Topology.model_validate(data)
    store = OperationsStore(path, Network(topology), SavedKeys(topology, {H1: "r1"}))
    assert store.acks()[0].problem == f"outage:{H1}"
    targets = store.windows()[0].targets
    assert targets == [
        DeviceCenter(kind="device", id="core-a"),
        LinksCenter(kind="links", ids=[topology.links[0].id]),
    ]
    assert hand.links[0].id != topology.links[0].id
    store.save_window(
        WindowIn.model_validate(
            {k: window[k] for k in ("title", "start", "end", "targets", "by")}
        )
    )
    assert json.loads(path.read_text())["windows"][0]["targets"][0]["id"] == H1


def test_a_fix_follows_a_device_renamed_in_hirdir(
    topology_data: dict, tmp_path
) -> None:
    topology_data["devices"][0]["hid"] = H1
    topology = Topology.model_validate(topology_data)
    link = topology.links[0]
    retire = Change(
        id="c1",
        finding=f"not-seen:{link.id}",
        title="Not seen",
        fix=Fix(kind="retire", summary="Retire it", before=link),
        note="",
        by="Ann",
        at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    path = tmp_path / "changes.json"
    ChangeStore(path, SavedKeys(topology)).save([retire])
    assert json.loads(path.read_text())["changes"][0]["fix"]["before"]["a"] == {
        "device": H1,
        "interface": "Te1/0/1",
        "lag": None,
    }
    renamed = Topology.model_validate(_renamed(topology_data, "r1", "core-a"))
    fixes = [c.fix for c in ChangeStore(path, SavedKeys(renamed)).changes()]
    assert applied(renamed, fixes).links == []


def test_a_finding_expected_in_0_15_0_stays_expected(
    topology_data: dict, tmp_path
) -> None:
    path = tmp_path / "changes.json"
    expect = {
        "id": "c1",
        "finding": "not-seen:r1:Te1/0/1--r2:Te1/0/49",
        "title": "Not seen",
        "fix": {"kind": "expect", "summary": "Expected"},
        "note": "Lab",
        "by": "Ann",
        "at": "2026-01-01T00:00:00Z",
    }
    path.write_text(json.dumps({"changes": [expect]}))
    topology = Topology.model_validate(topology_data)
    found = ChangeStore(path, SavedKeys(topology)).changes()
    assert found[0].finding == f"not-seen:{topology.links[0].id}"


def _incident(old: str) -> dict:
    """An open incident on link ``old``, as 0.15.0 saved it."""
    member = {
        "problem": f"link-down:{old}",
        "title": "Link down",
        "kind": "link-down",
        "target": {"kind": "links", "ids": [old]},
        "devices": ["r1"],
        "links": [old],
        "lost": 0,
        "exposed": 0,
        "began": None,
        "joined_at": "2026-01-01T00:00:00Z",
        "joined_by": "Ann",
    }
    return {
        "number": 1,
        "title": "Core link",
        "opened_by": "Ann",
        "opened_at": "2026-01-01T00:00:00Z",
        "problems": [member],
    }


def test_an_open_incident_from_0_15_0_keeps_its_problems(
    topology_data: dict, tmp_path
) -> None:
    old = "r1:Te1/0/1--r2:Te1/0/49"
    path = tmp_path / "incidents.json"
    path.write_text(json.dumps({"incidents": [_incident(old)]}))
    topology_data["devices"][0]["hid"] = H1
    topology = Topology.model_validate(topology_data)
    now = topology.links[0].id
    store = IncidentStore(path, SavedKeys(topology))
    at = datetime(2026, 1, 1, 1, tzinfo=UTC)
    assert store.clear({f"link-down:{now}"}, at) == []
    got = store.get(1)
    assert got is not None
    assert (got.problems[0].problem, got.problems[0].links) == (
        f"link-down:{now}",
        [now],
    )
    assert got.problems[0].target == LinksCenter(kind="links", ids=[now])
    assert got.problems[0].devices == ["r1"]
    store.clear(set(), at)
    assert json.loads(path.read_text())["incidents"][0]["problems"][0]["devices"] == [
        H1
    ]


def test_an_incidents_kept_timeline_follows_its_targets(
    topology_data: dict, tmp_path
) -> None:
    old = "r1:Te1/0/1--r2:Te1/0/49"
    at = "2026-01-01T00:00:00Z"
    kept = [
        {
            "at": at,
            "kind": "event",
            "text": "Link down",
            "target": {"kind": "links", "ids": [old]},
        },
        {
            "at": at,
            "kind": "ack",
            "text": "Ann is on it",
            "target": {"kind": "device", "id": "r1"},
        },
        {"at": at, "kind": "maintenance", "text": "Maintenance began: Swap"},
    ]
    path = tmp_path / "incidents.json"
    path.write_text(json.dumps({"incidents": [_incident(old)], "kept": {"1": kept}}))
    topology_data["devices"][0]["hid"] = H1
    topology = Topology.model_validate(topology_data)
    now = topology.links[0].id
    store = IncidentStore(path, SavedKeys(topology))
    assert [e.target for e in store.kept(1)] == [
        LinksCenter(kind="links", ids=[now]),
        DeviceCenter(kind="device", id="r1"),
        None,
    ]
    store.clear(set(), datetime(2026, 1, 1, 1, tzinfo=UTC))
    written = json.loads(path.read_text())["kept"]["1"]
    assert [e.get("target") for e in written[:3]] == [
        {"kind": "links", "ids": [now]},
        {"kind": "device", "id": H1},
        None,
    ]


def test_state_on_a_link_only_a_fix_documents_follows_it(
    topology_file: Path, clock
) -> None:
    """0.15.0 saved an override and a window on a link a fix had moved."""
    topology = Topology.model_validate(yaml.safe_load(topology_file.read_text()))
    before = topology.links[0]
    after = _link(
        {"device": "r1", "interface": "Te1/0/1"},
        {"device": "r2", "interface": "Te1/0/50"},
    )
    old = "r1:Te1/0/1--r2:Te1/0/50"  # the moved link's id, as 0.15.0 wrote it
    at = datetime(2026, 1, 1, tzinfo=UTC)
    move = Change(
        id="c1",
        finding=f"wrong-port:{before.id}",
        title="On another port",
        fix=Fix(kind="move", summary="Move the end", before=before, after=after),
        note="",
        by="Ann",
        at=at,
    )
    ChangeStore(topology_file.with_name("topology.changes.json")).save([move])
    tag = new_override(
        OverrideIn.model_validate(
            {
                "target": {"kind": "link", "id": old},
                "kind": "tag",
                "value": "lab",
                "by": "Ann",
            }
        ),
        at,
    )
    OverrideStore(topology_file.with_name("topology.overrides.json")).save([tag])
    window = {
        "title": "Swap",
        "start": "2026-01-01T00:00:00Z",
        "end": "2026-01-01T01:00:00Z",
        "targets": [{"kind": "links", "ids": [old]}],
        "by": "Ann",
        "id": "w1",
        "saved_at": "2026-01-01T00:00:00Z",
    }
    operations = topology_file.with_name("topology.operations.json")
    operations.write_text(json.dumps({"windows": [window]}))
    client = TestClient(create_app(topology_file, warm=False, now=clock))
    now = "r1:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/50"
    assert [ln["id"] for ln in client.get("/api/topology").json()["links"]] == [now]
    [listed] = client.get("/api/overrides").json()["overrides"]
    assert (listed["target"]["id"], listed["state"]) == (now, "active")
    [planned] = client.get("/api/maintenance").json()
    assert planned["targets"] == [{"kind": "links", "ids": [now]}]


def test_a_layout_is_saved_by_key(topology_data: dict, tmp_path) -> None:
    topology_data["devices"][0]["hid"] = H1
    topology_data["sites"][0]["hid"] = H2
    path = tmp_path / "layouts.json"
    layout = LayoutIn.model_validate(
        {
            "settings": {
                "scope": "path",
                "layout": "force",
                "grouped": True,
                "hops": 1,
                "center": {"kind": "device", "id": "r1"},
                "path": {"from": "r1", "to": "r2"},
                "expanded": ["DAL"],
            },
            "positions": {
                "r1": {"x": 1, "y": 2},
                "site:DAL": {"x": 3, "y": 4},
                "external:isp": {"x": 5, "y": 6},
            },
        }
    )
    topology = Topology.model_validate(topology_data)
    LayoutStore(path, SavedKeys(topology)).put("Mine", layout)
    saved = json.loads(path.read_text())[0]
    assert set(saved["positions"]) == {H1, f"site:{H2}", "external:isp"}
    assert saved["settings"]["path"] == {"from": H1, "to": "r2"}
    assert saved["settings"]["expanded"] == [H2]
    renamed = Topology.model_validate(_renamed(topology_data, "r1", "core-a"))
    got = LayoutStore(path, SavedKeys(renamed)).get("Mine")
    assert got is not None
    assert set(got.positions) == {"core-a", "site:DAL", "external:isp"}
    assert got.settings.center == DeviceCenter(kind="device", id="core-a")
    assert got.settings.path is not None
    assert (got.settings.path.start, got.settings.path.to) == ("core-a", "r2")
    assert got.settings.expanded == ["DAL"]


def test_a_device_from_hirdir_takes_a_lock_of_its_site(topology_data: dict) -> None:
    topology_data["sites"][0]["hid"] = H3
    topology_data["sites"].append(
        {
            "code": "AUS",
            "name": "Austin",
            "latitude": 30.3,
            "longitude": -97.7,
            "hid": H4,
        }
    )
    topology_data["devices"][0].update(hid=H1, site_hid=H3)
    lock = new_override(
        OverrideIn(
            target=Target(kind="device", id="r1"),
            kind="lock",
            key="site",
            value="AUS",
            by="Ann",
        ),
        datetime(2026, 1, 1, tzinfo=UTC),
    )
    done = apply(
        Topology.model_validate(topology_data), [lock], datetime(2026, 1, 2, tzinfo=UTC)
    )
    assert done.now[0].state == "active"
    r1 = done.topology.devices[0]
    assert (r1.site, r1.site_hid) == ("AUS", H4)
