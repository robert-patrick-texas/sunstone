import json
from collections import Counter
from collections.abc import Callable, Collection
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sunstone.api import Files, create_app
from sunstone.cabling import Cabling
from sunstone.changes import Change, ChangesError, ChangeStore, applied
from sunstone.discovery import (
    Discovery,
    Finding,
    Fix,
    Neighbor,
    NeighborTable,
    PortRule,
    SimulatedDiscovery,
    Visibility,
    compare,
    expecting,
)
from sunstone.discovery_log import DiscoveryLog
from sunstone.live import DeviceHistory, DeviceState, InterfaceState, NetworkState
from sunstone.mockgen import PRESETS, generate, to_yaml
from sunstone.model import Device, Link, Topology, device_b, device_ends
from sunstone.problems import short_interface

AT = datetime(2026, 10, 27, 15, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def topology() -> Topology:
    return generate(PRESETS["small"], seed=1)


class AllUp:
    """Live state with every device watched and up, and some links down."""

    retention = timedelta(hours=24)

    def __init__(self, topology: Topology, down: frozenset[str] = frozenset()) -> None:
        self.topology = topology
        self.down = down

    def snapshot(self, now: datetime) -> NetworkState:
        return NetworkState(
            source="test",
            generated_at=now,
            positions=[],
            devices=[
                DeviceState(
                    device=d.name,
                    status="up",
                    observed_at=now,
                    stale=False,
                    reachability=[],
                )
                for d in self.topology.devices
            ],
            interfaces=[
                InterfaceState(
                    device=end.device,
                    interface=end.interface,
                    oper="down" if ln.id in self.down else "up",
                    in_pct=1,
                    out_pct=1,
                    observed_at=now,
                    stale=False,
                )
                for ln in self.topology.links
                for end in device_ends(ln)
            ],
        )

    def events(self, since: datetime, until: datetime) -> list:
        return []

    def history(
        self, device: str, since: datetime, until: datetime
    ) -> DeviceHistory | None:
        return None


def tables(topology: Topology, skip: Collection[str] = ()) -> dict[str, list[Neighbor]]:
    """Every device's table, reporting exactly the documented links, spelled
    the different ways devices spell them."""
    found: dict[str, list[Neighbor]] = {d.name: [] for d in topology.devices}
    for ln in topology.links:
        if ln.id in skip:
            continue
        for here, there in ((ln.a, device_b(ln)), (device_b(ln), ln.a)):
            found[here.device].append(
                Neighbor(
                    interface=here.interface,
                    remote=there.device.upper() + ".net.example",
                    remote_port=short_interface(there.interface),
                    protocol="lldp",
                )
            )
    return found


def run(found: dict[str, list[Neighbor]]) -> Discovery:
    return Discovery(
        source="test",
        at=AT,
        tables=[NeighborTable(device=d, neighbors=n) for d, n in found.items()],
    )


def known_as(topology: Topology) -> Topology:
    """The topology with each device given a host name and a DNS name, both
    unlike its name."""
    return topology.model_copy(
        update={
            "devices": [
                d.model_copy(
                    update={
                        "hostname": f"h-{d.name}",
                        "fqdn": f"f-{d.name}.corp.example",
                    }
                )
                for d in topology.devices
            ]
        }
    )


def uplink(topology: Topology, n: int = 0) -> Link:
    roles = {d.name: d.role for d in topology.devices}
    return [
        ln
        for ln in topology.links
        if {roles[ln.a.device], roles[device_b(ln).device]}
        == {"access", "distribution"}
    ][n]


class TestCompare:
    def test_tables_matching_the_documentation_confirm_every_link(
        self, topology: Topology
    ) -> None:
        result = compare(topology, run(tables(topology)))
        assert result.confirmed == len(topology.links)
        assert result.links == {}
        assert result.findings == []

    def test_a_link_no_one_reports_is_not_seen_unless_it_is_down(
        self, topology: Topology
    ) -> None:
        link = uplink(topology)
        found = run(tables(topology, skip={link.id}))
        result = compare(topology, found, Visibility.of(AllUp(topology).snapshot(AT)))
        assert result.links == {link.id: "not-seen"}
        [finding] = result.findings
        assert (finding.kind, finding.link) == ("not-seen", link.id)
        assert "neither end reports it" in finding.detail
        down = Visibility.of(AllUp(topology, frozenset({link.id})).snapshot(AT))
        assert compare(topology, found, down).links == {link.id: "down"}
        assert compare(topology, found, down).findings == []

    def test_a_link_no_answering_device_can_see_is_unchecked(
        self, topology: Topology
    ) -> None:
        link = uplink(topology)
        found = tables(topology)
        for device in (link.a.device, device_b(link).device):
            del found[device]
        result = compare(topology, run(found))
        assert result.links[link.id] == "unchecked"
        assert all(f.kind != "not-seen" for f in result.findings)

    def test_a_cable_on_another_port_or_device_is_a_mismatch(
        self, topology: Topology
    ) -> None:
        moved, rewired = uplink(topology, 0), uplink(topology, 3)
        found = tables(topology, skip={moved.id, rewired.id})
        found[moved.a.device].append(
            Neighbor(
                interface=moved.a.interface,
                remote=device_b(moved).device,
                remote_port="TenGigabitEthernet1/0/99",
                protocol="cdp",
            )
        )
        found[rewired.a.device].append(
            Neighbor(
                interface=rewired.a.interface,
                remote="lab-sw-01",
                remote_port="Gi0/1",
                protocol="cdp",
                platform="WS-C2960X-24TS",
            )
        )
        result = compare(topology, run(found))
        assert result.links == {moved.id: "mismatch", rewired.id: "mismatch"}
        kinds = {f.link: f.kind for f in result.findings}
        assert kinds == {moved.id: "wrong-port", rewired.id: "wrong-neighbor"}
        wrong = next(f for f in result.findings if f.kind == "wrong-neighbor")
        assert "lab-sw-01 Gi0/1 (WS-C2960X-24TS, not in the topology)" in wrong.detail

    def test_cables_no_one_documented_are_found_once(self, topology: Topology) -> None:
        found = tables(topology)
        a, b = "dal-acc-01", "dal-acc-02"
        found[a].append(
            Neighbor(
                interface="Gi1/0/48", remote=b, remote_port="Gi1/0/48", protocol="lldp"
            )
        )
        found[b].append(
            Neighbor(
                interface="GigabitEthernet1/0/48",
                remote=a,
                remote_port="GigabitEthernet1/0/48",
                protocol="cdp",
            )
        )
        found[a].append(
            Neighbor(
                interface="Gi1/0/47",
                remote="lab-sw-02",
                remote_port="Gi0/1",
                protocol="cdp",
            )
        )
        result = compare(topology, run(found))
        assert [(f.kind, f.devices) for f in result.findings] == [
            ("undocumented", [a, b]),
            ("unknown-device", [a]),
        ]

    def test_a_device_that_sees_nothing_is_one_finding(
        self, topology: Topology
    ) -> None:
        found = tables(topology)
        device = "hou-acc-01"
        found[device] = []
        # It does not advertise either, so its neighbors do not see it.
        for name, rows in found.items():
            found[name] = [n for n in rows if not n.remote.lower().startswith(device)]
        result = compare(
            topology, run(found), Visibility.of(AllUp(topology).snapshot(AT))
        )
        assert [(f.kind, f.devices) for f in result.findings] == [
            ("no-neighbors", [device])
        ]
        theirs = {
            ln.id
            for ln in topology.links
            if device in (ln.a.device, device_b(ln).device)
        }
        assert result.links == dict.fromkeys(sorted(theirs), "not-seen")

    def test_a_neighbor_is_known_by_its_host_name_or_dns_name_in_any_case(
        self, topology: Topology
    ) -> None:
        named = known_as(topology)
        devices = {d.name: d for d in named.devices}

        def given(d: Device, i: int) -> str:
            return [
                f"{d.fqdn}".upper(),
                f"{d.hostname}".upper(),
                # Its host name with a domain, or with the serial NX-OS adds.
                f"{d.hostname}.lab.example",
                f"{d.hostname}(FDO2112X)",
            ][i % 4]

        found = {
            device: [
                n.model_copy(
                    update={
                        "remote": given(
                            devices[n.remote.removesuffix(".net.example").lower()], i
                        )
                    }
                )
                for i, n in enumerate(rows)
            ]
            for device, rows in tables(topology).items()
        }
        result = compare(named, run(found))
        assert (result.confirmed, result.findings) == (len(topology.links), [])
        # By their names alone, none of them is known.
        assert compare(topology, run(found)).confirmed == 0

    def test_a_neighbor_is_known_by_the_short_form_of_its_host_or_dns_name(
        self, topology: Topology
    ) -> None:
        # Neither is the device's name, and the host name has a domain.
        named = topology.model_copy(
            update={
                "devices": [
                    d.model_copy(
                        update={
                            "hostname": f"h-{d.name}.lab",
                            "fqdn": f"f-{d.name}.corp.example",
                        }
                    )
                    for d in topology.devices
                ]
            }
        )

        def given(name: str, i: int) -> str:
            # Short, with another domain, or with the serial NX-OS adds.
            return [f"H-{name}", f"f-{name}.other.example", f"F-{name}(FDO2112X)"][
                i % 3
            ]

        found = {
            device: [
                n.model_copy(
                    update={
                        "remote": given(
                            n.remote.removesuffix(".net.example").lower(), i
                        )
                    }
                )
                for i, n in enumerate(rows)
            ]
            for device, rows in tables(topology).items()
        }
        result = compare(named, run(found))
        assert (result.confirmed, result.findings) == (len(topology.links), [])
        assert compare(topology, run(found)).confirmed == 0

    def test_a_short_form_two_devices_share_names_neither(self) -> None:
        topology = Topology.model_validate(
            {
                "sites": [{"code": "DAL", "name": "Dallas"}],
                "devices": [
                    {
                        "name": "r1",
                        "fqdn": "core.dal.example",
                        "site": "DAL",
                        "role": "core",
                    },
                    {
                        "name": "r2",
                        "fqdn": "core.iad.example",
                        "site": "DAL",
                        "role": "core",
                    },
                ],
                "links": [
                    {
                        "a": {"device": "r1", "interface": "Gi0/1"},
                        "b": {"device": "r2", "interface": "Gi0/1"},
                        "speed_mbps": 1000,
                    }
                ],
            }
        )

        def seen(r1_sees: str, r2_sees: str) -> int:
            def row(remote: str) -> Neighbor:
                return Neighbor(
                    interface="Gi0/1",
                    remote=remote,
                    remote_port="Gi0/1",
                    protocol="lldp",
                )

            found = {"r1": [row(r1_sees)], "r2": [row(r2_sees)]}
            return compare(topology, run(found)).confirmed

        assert seen("CORE.IAD.example", "core.dal.example") == 1
        assert seen("core", "core(FDO2112X)") == 0

    def test_a_name_is_a_short_form_another_device_can_share(self) -> None:
        # One device is named core, and the other's DNS name is core's too
        # once its domain is off.
        topology = Topology.model_validate(
            {
                "sites": [{"code": "DAL", "name": "Dallas"}],
                "devices": [
                    {"name": "core", "site": "DAL", "role": "core"},
                    {
                        "name": "r2",
                        "fqdn": "core.iad.example",
                        "site": "DAL",
                        "role": "core",
                    },
                ],
                "links": [
                    {
                        "a": {"device": "core", "interface": "Gi0/1"},
                        "b": {"device": "r2", "interface": "Gi0/1"},
                        "speed_mbps": 1000,
                    }
                ],
            }
        )

        def seen(core_sees: str, r2_sees: str) -> int:
            def row(remote: str) -> Neighbor:
                return Neighbor(
                    interface="Gi0/1",
                    remote=remote,
                    remote_port="Gi0/1",
                    protocol="lldp",
                )

            found = {"core": [row(core_sees)], "r2": [row(r2_sees)]}
            return compare(topology, run(found)).confirmed

        # The whole name or DNS name still finds each.
        assert seen("CORE.IAD.example", "Core") == 1
        assert seen("core.dal.example", "core(FDO2112X)") == 0

    def test_ports_match_however_they_are_written(self) -> None:
        topology = Topology.model_validate(
            {
                "sites": [{"code": "DAL", "name": "Dallas"}],
                "devices": [
                    {"name": "r1", "site": "DAL", "role": "core"},
                    {"name": "r2", "site": "DAL", "role": "access"},
                ],
                "links": [
                    {
                        "a": {"device": "r1", "interface": "TwoGigabitEthernet1/0/5"},
                        "b": {"device": "r2", "interface": "Tw1/0/49"},
                        "speed_mbps": 2500,
                    },
                    {
                        "a": {"device": "r1", "interface": "FiveGigabitEthernet1/0/2"},
                        "b": {
                            "device": "r2",
                            "interface": "fivegigabitethernet 1/0/50",
                        },
                        "speed_mbps": 5000,
                    },
                ],
            }
        )

        def row(interface: str, remote: str, port: str) -> Neighbor:
            return Neighbor(
                interface=interface, remote=remote, remote_port=port, protocol="cdp"
            )

        found = {
            "r1": [
                row("Tw1/0/5", "r2", "twogigabitethernet 1/0/49"),
                row("Fi1/0/2", "r2", "Fi1/0/50"),
            ],
            "r2": [
                row("TwoGigabitEthernet1/0/49", "r1", "Tw1/0/5"),
                row("FiveGigabitEthernet1/0/50", "r1", "fivegigabitethernet 1/0/2"),
            ],
        }
        result = compare(topology, run(found))
        assert (result.confirmed, result.findings) == (2, [])

    def test_a_port_down_in_live_state_is_known_however_it_is_written(
        self, topology: Topology
    ) -> None:
        link = uplink(topology)
        found = run(tables(topology, skip={link.id}))
        state = Visibility(
            up=frozenset(d.name for d in topology.devices),
            down_devices=frozenset(),
            down_ports=frozenset(
                {(link.a.device, short_interface(link.a.interface).upper())}
            ),
        )
        result = compare(topology, found, state)
        assert result.links == {link.id: "down"}
        assert result.findings == []


def test_a_rule_matches_a_port_written_any_way() -> None:
    rule = PortRule(
        devices=frozenset({"r1"}), interfaces=("Tw1/0/*", "Gi1/0/48"), kind="one-device"
    )
    assert rule.on("r1", "TwoGigabitEthernet1/0/5")
    assert rule.on("r1", "GigabitEthernet 1/0/48")
    assert not rule.on("r1", "GigabitEthernet1/0/47")
    assert not rule.on("r2", "Tw1/0/5")
    # A short form not yet agreed is not read: Et is not Ethernet.
    proposed = PortRule(
        devices=frozenset({"r1"}), interfaces=("Et1/1",), kind="one-device"
    )
    assert not proposed.on("r1", "Ethernet1/1")


def drifted(topology: Topology) -> Cabling:
    """The topology cabled with drift, every device watched."""
    return Cabling(topology, watched={d.name for d in topology.devices})


def lab_in(cabling: Cabling) -> datetime:
    """A moment when the lab switch is plugged in."""
    [lab] = [c for c in cabling.extra if c.temporary]
    hours = (AT + timedelta(hours=3 * k) for k in range(16))
    return next(at for at in hours if cabling.in_place(lab.link.id, at))


class TestSimulated:
    def test_every_kind_of_disagreement_is_seeded_and_found(
        self, topology: Topology
    ) -> None:
        state = AllUp(topology)
        cabling = drifted(topology)
        at = lab_in(cabling)
        found = SimulatedDiscovery(topology, cabling, state).discover(at)
        result = compare(topology, found, Visibility.of(state.snapshot(at)))
        # Three of the devices on another's port are not in the topology:
        # the renamed switch's old hostname at both its uplinks, and a WAN
        # optimizer answering LLDP.
        assert Counter(f.kind for f in result.findings) == {
            "wrong-neighbor": 4,
            "wrong-port": 1,
            "not-seen": 1,
            "undocumented": 1,
            "unknown-device": 1,
            "no-neighbors": 1,
        }
        assert set(result.links.values()) == {"mismatch", "not-seen"}
        # The cables to draw: each one seen other than as documented.
        assert sorted(s.finding.split(":")[0] for s in result.seen) == [
            "undocumented",
            "unknown-device",
            # The WAN optimizer is seen from both of its ends.
            *["wrong-neighbor"] * 5,
            "wrong-port",
        ]
        lab = next(s for s in result.seen if s.b.device.startswith("lab-"))
        assert (lab.b.device, lab.platform) == ("lab-sw-01", "WS-C2960X-24TS")

    def test_the_lab_switch_comes_and_goes(self, topology: Topology) -> None:
        state = AllUp(topology)
        cabling = drifted(topology)
        discovery = SimulatedDiscovery(topology, cabling, state)
        [lab] = [c for c in cabling.extra if c.temporary]
        seen = []
        for k in range(16):
            at = AT + timedelta(hours=3 * k)
            found = compare(
                topology, discovery.discover(at), Visibility.of(state.snapshot(at))
            )
            unknown = any(f.kind == "unknown-device" for f in found.findings)
            assert unknown == cabling.in_place(lab.link.id, at)
            seen.append(unknown)
        assert True in seen and False in seen

    def test_the_same_seed_gives_the_same_disagreements(
        self, topology: Topology
    ) -> None:
        state = AllUp(topology)
        first = SimulatedDiscovery(topology, drifted(topology), state).discover(AT)
        again = SimulatedDiscovery(topology, drifted(topology), state).discover(
            AT + timedelta(minutes=15)
        )
        assert first.tables == again.tables

    def test_a_device_with_a_dns_name_gives_it_over_lldp(
        self, topology: Topology
    ) -> None:
        named = known_as(topology)
        state = AllUp(named)
        found = SimulatedDiscovery(named, drifted(named), state).discover(AT)
        domains = {
            n.remote.partition(".")[2]
            for t in found.tables
            for n in t.neighbors
            if n.remote.endswith(".example")
        }
        assert domains == {"corp.example"}
        # Known by it: the same findings as without it.
        plain = SimulatedDiscovery(topology, drifted(topology), AllUp(topology))
        seen = Visibility.of(state.snapshot(AT))
        assert (
            compare(named, found, seen).findings
            == compare(topology, plain.discover(AT), seen).findings
        )

    def test_down_links_and_devices_are_not_reported(self, topology: Topology) -> None:
        link = uplink(topology, 5)
        state = AllUp(topology, frozenset({link.id}))
        found = SimulatedDiscovery(topology, drifted(topology), state).discover(AT)
        result = compare(topology, found, Visibility.of(state.snapshot(AT)))
        assert result.links.get(link.id) == "down"
        assert all(f.link != link.id for f in result.findings)


@pytest.fixture(scope="module")
def log(topology: Topology) -> DiscoveryLog:
    state = AllUp(topology)
    log = DiscoveryLog(
        topology, SimulatedDiscovery(topology, drifted(topology), state), state
    )
    log.warm()
    return log


def day(log: DiscoveryLog, now: datetime) -> list[datetime]:
    """The day's runs, latest first."""
    return [log.run_of(now) - log.source.interval * k for k in range(96)]


class TestLog:
    def test_a_finding_seen_all_day_was_seen_before_history_and_still_is(
        self, log: DiscoveryLog
    ) -> None:
        now = datetime.now(UTC)
        result = log.comparison(now)
        wrong = next(f for f in result.findings if f.kind == "wrong-neighbor")
        assert (wrong.first_seen, wrong.last_seen) == (None, None)
        assert result.history_from is not None
        assert now - result.history_from >= timedelta(hours=23, minutes=45)
        assert result.history_complete

    def test_a_lab_switch_is_seen_for_a_while_then_gone(
        self, log: DiscoveryLog
    ) -> None:
        now = datetime.now(UTC)
        step = log.source.interval
        runs = [log.run_of(now) - step * k for k in range(95, -1, -1)]
        lab = [
            any(f.kind == "unknown-device" for f in log.comparison(r).findings)
            for r in runs
        ]
        # The last run that shows it, followed by one that does not.
        last = (
            next(i for i in range(len(runs) - 1, 0, -1) if lab[i - 1] and not lab[i])
            - 1
        )
        gone = log.comparison(runs[last + 1]).gone
        [unplugged] = [f for f in gone if f.kind == "unknown-device"]
        assert unplugged.last_seen == runs[last]
        shown = next(
            f for f in log.comparison(runs[last]).findings if f.kind == "unknown-device"
        )
        assert shown.last_seen == runs[last]
        # Plugged in at a three-hour block's start, or before history.
        assert shown.first_seen is None or shown.first_seen.hour % 3 == 0

    def test_without_history_everything_was_seen_before_it(
        self, topology: Topology
    ) -> None:
        state = AllUp(topology)
        log = DiscoveryLog(
            topology, SimulatedDiscovery(topology, drifted(topology), state), state
        )
        now = datetime.now(UTC)
        result = log.comparison(now)
        assert result.history_from == log.run_of(now)
        assert all(
            f.first_seen is None and f.last_seen is None for f in result.findings
        )
        assert result.gone == []
        assert not result.history_complete
        log.forget()
        assert log.comparison(now).history_from == log.run_of(now)

    def test_a_comparison_says_when_its_history_is_not_complete(
        self, topology: Topology, clock: Callable[[], datetime]
    ) -> None:
        state = AllUp(topology)
        log = DiscoveryLog(
            topology,
            SimulatedDiscovery(topology, drifted(topology), state),
            state,
            now=clock,
        )
        log.warm()
        run = next(r for r in day(log, clock()) if log.comparison(r).gone)
        whole = log.comparison(run)
        assert whole.history_complete
        # Planned work changed: the day is compared again, the latest run first.
        log.forget()
        assert log.comparison(clock()).history_complete is False
        partial = log.comparison(run)
        assert (partial.history_complete, partial.gone) == (False, [])
        log.warm()
        assert log.comparison(run) == whole


def test_the_api_compares_the_latest_run_once(
    topology: Topology, tmp_path: Path
) -> None:
    path = tmp_path / "small.yaml"
    path.write_text(to_yaml(topology, "test"), encoding="utf-8")
    files = Files(operations=tmp_path / "ops.json", layouts=tmp_path / "l.json")
    client = TestClient(create_app(path, files=files, warm=False))
    first = client.get("/api/discovery").json()
    assert first["source"] == "simulated"
    assert first["confirmed"] > 0
    assert first["polled"]
    assert client.get("/api/discovery").json() == first
    hour_ago = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    earlier = client.get("/api/discovery", params={"at": hour_ago}).json()
    assert earlier["at"] < first["at"]
    too_old = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    assert client.get("/api/discovery", params={"at": too_old}).status_code == 422


def test_after_a_change_the_api_says_its_history_is_not_complete(
    topology: Topology, tmp_path: Path, clock: Callable[[], datetime]
) -> None:
    path = tmp_path / "small.yaml"
    path.write_text(to_yaml(topology, "test"), encoding="utf-8")
    files = Files(
        operations=tmp_path / "ops.json",
        layouts=tmp_path / "l.json",
        changes=tmp_path / "changes.json",
        overrides=tmp_path / "overrides.json",
    )
    app = create_app(
        path, files=files, state_source=AllUp(topology), warm=False, now=clock
    )
    client = TestClient(app)
    device = topology.devices[0].name

    def complete() -> bool:
        return client.get("/api/discovery").json()["history_complete"]

    def every_run() -> None:
        """Ask for each run of the day, so the server compares them all."""
        for k in range(96):
            at = clock() - timedelta(minutes=15 * k)
            client.get("/api/discovery", params={"at": at.isoformat()})

    every_run()
    assert complete()
    later = clock() + timedelta(days=1)
    window = {
        "title": "Replace line card",
        "start": later.isoformat(),
        "end": (later + timedelta(hours=1)).isoformat(),
        "targets": [{"kind": "device", "id": device}],
        "by": "Pat",
    }
    assert client.post("/api/maintenance", json=window).status_code == 201
    assert complete() is False
    every_run()
    assert complete()
    target = {"kind": "device", "id": device}
    alias = {"target": target, "kind": "alias", "value": "old-name", "by": "Pat"}
    assert client.post("/api/overrides", json=alias).status_code == 201
    assert complete() is False
    every_run()
    assert complete()


def fixable(topology: Topology) -> tuple[Cabling, list[Finding]]:
    """Every disagreement seeded, and the findings discovery makes of them."""
    state = AllUp(topology)
    cabling = drifted(topology)
    at = lab_in(cabling)
    found = SimulatedDiscovery(topology, cabling, state).discover(at)
    return cabling, compare(topology, found, Visibility.of(state.snapshot(at))).findings


class TestFixes:
    def test_findings_the_documentation_can_settle_offer_a_fix(
        self, topology: Topology
    ) -> None:
        _, findings = fixable(topology)
        offered = Counter((f.kind, f.fix.kind if f.fix else None) for f in findings)
        assert offered == {
            ("wrong-neighbor", "move"): 1,
            # A device not in the topology: the renamed switch, the optimizer.
            ("wrong-neighbor", None): 3,
            ("wrong-port", "move"): 1,
            ("not-seen", "retire"): 1,
            ("undocumented", "add"): 1,
            ("unknown-device", None): 1,
            ("no-neighbors", None): 1,
        }
        documented = {
            f"{e.device}:{e.interface}"
            for ln in topology.links
            for e in (ln.a, device_b(ln))
        }
        for f in findings:
            if f.fix and f.fix.after:
                ends = [f.fix.after.a, device_b(f.fix.after)]
                # Spelled out, as the documentation spells ports.
                assert all(
                    e.interface.startswith(("Gigabit", "TenGigabit")) for e in ends
                )
                if f.fix.before:
                    assert f.fix.after.speed_mbps == f.fix.before.speed_mbps
                    moved = [
                        e for e in ends if f"{e.device}:{e.interface}" not in documented
                    ]
                    assert len(moved) == 1
        added = next(f.fix for f in findings if f.kind == "undocumented" and f.fix)
        assert added.after is not None
        assert (added.after.speed_mbps, added.after.kind) == (1_000, "lan")

    def test_with_every_fix_but_retiring_only_what_people_must_settle_is_left(
        self, topology: Topology
    ) -> None:
        cabling, findings = fixable(topology)
        fixes = [f.fix for f in findings if f.fix and f.fix.kind != "retire"]
        fixed = applied(topology, fixes)
        assert len(fixed.links) == len(topology.links) + 1
        state = AllUp(fixed)
        real = cabling.documenting(fixed)
        at = lab_in(cabling)
        again = compare(
            fixed,
            SimulatedDiscovery(fixed, real, state).discover(at),
            Visibility.of(state.snapshot(at)),
        )
        assert [f.kind for f in again.findings] == [
            *["wrong-neighbor"] * 3,
            "not-seen",
            "unknown-device",
            "no-neighbors",
        ]

    def test_a_port_documented_on_another_link_is_not_moved_to(
        self, topology: Topology
    ) -> None:
        one, two = uplink(topology, 0), uplink(topology, 2)
        found = tables(topology, skip={one.id, two.id})
        # The two cables swapped at their B ends.
        for here, there in ((one.a, device_b(two)), (two.a, device_b(one))):
            found[here.device].append(
                Neighbor(
                    interface=here.interface,
                    remote=there.device,
                    remote_port=there.interface,
                    protocol="cdp",
                )
            )
        result = compare(topology, run(found))
        assert {f.link for f in result.findings} == {one.id, two.id}
        assert all(f.fix is None for f in result.findings)


def changes_client(
    topology: Topology, tmp_path: Path, state: AllUp | None = None
) -> TestClient:
    """The API on a copy of the topology, with every device up."""
    path = tmp_path / "small.yaml"
    path.write_text(to_yaml(topology, "test"), encoding="utf-8")
    files = Files(
        operations=tmp_path / "ops.json",
        layouts=tmp_path / "l.json",
        changes=tmp_path / "changes.json",
    )
    app = create_app(
        path, files=files, state_source=state or AllUp(topology), warm=False
    )
    return TestClient(app)


class TestChangesApi:
    def test_a_finding_is_marked_expected_with_a_note_and_withdrawn(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        client = changes_client(topology, tmp_path)
        finding = next(
            f
            for f in client.get("/api/discovery").json()["findings"]
            if f["kind"] == "not-seen"
        )
        review = client.get(
            "/api/review", params={"finding": finding["id"], "expect": True}
        ).json()
        assert [p["reading"]["oper"] for p in review["involved"]] == ["up", "up"]
        assert (review["removes"], review["adds"]) == ([], [])
        mark = {"finding": finding["id"], "by": "Pat", "expect": True}
        assert client.post("/api/changes", json=mark).status_code == 422
        marked = client.post(
            "/api/changes", json={**mark, "note": "Media converter, rack 4"}
        )
        assert marked.status_code == 201
        assert marked.json()["fix"]["kind"] == "expect"
        assert len(client.get("/api/topology").json()["links"]) == len(topology.links)
        comparison = client.get("/api/discovery").json()
        assert finding["id"] not in {f["id"] for f in comparison["findings"]}
        assert [f["id"] for f in comparison["expected"]] == [finding["id"]]
        assert comparison["links"][finding["link"]] == "expected"
        # No longer offered for retiring.
        offered = client.get("/api/review", params={"finding": finding["id"]})
        assert offered.status_code == 404
        change = marked.json()["id"]
        assert client.delete(f"/api/changes/{change}").status_code == 204
        comparison = client.get("/api/discovery").json()
        assert finding["id"] in {f["id"] for f in comparison["findings"]}
        assert comparison["expected"] == []

    def test_a_link_on_the_wrong_port_is_fixed_not_expected(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        client = changes_client(topology, tmp_path)
        wrong = next(
            f
            for f in client.get("/api/discovery").json()["findings"]
            if f["kind"] == "wrong-port"
        )
        refused = client.post(
            "/api/changes",
            json={"finding": wrong["id"], "by": "Pat", "note": "x", "expect": True},
        )
        assert refused.status_code == 409
        assert "so fix it" in refused.json()["detail"]

    def test_a_review_reads_ports_the_source_spells_otherwise(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        class Shouting(AllUp):
            """Live state that writes every port name in capitals."""

            def snapshot(self, now: datetime) -> NetworkState:
                state = super().snapshot(now)
                loud = [
                    i.model_copy(update={"interface": i.interface.upper()})
                    for i in state.interfaces
                ]
                return state.model_copy(update={"interfaces": loud})

        client = changes_client(topology, tmp_path, Shouting(topology))
        finding = next(
            f
            for f in client.get("/api/discovery").json()["findings"]
            if f["kind"] == "not-seen"
        )
        review = client.get(
            "/api/review", params={"finding": finding["id"], "expect": True}
        ).json()
        assert [p["reading"]["oper"] for p in review["involved"]] == ["up", "up"]

    def test_a_fix_is_reviewed_accepted_kept_and_reverted(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        client = changes_client(topology, tmp_path)
        finding = next(
            f
            for f in client.get("/api/discovery").json()["findings"]
            if f["kind"] == "wrong-port"
        )
        review = client.get("/api/review", params={"finding": finding["id"]}).json()
        before, after = finding["fix"]["before"], finding["fix"]["after"]
        assert [p["interface"] for p in review["removes"]] != [
            p["interface"] for p in review["adds"]
        ]
        assert review["removes"][0]["reading"]["oper"] == "up"
        # Not a port this test's live state watches.
        assert review["adds"][0]["reading"] is None
        assert (review["cleared"], review["raised"]) == ([], [])
        accepted = client.post(
            "/api/changes",
            json={"finding": finding["id"], "by": "Pat", "note": "On site"},
        )
        assert accepted.status_code == 201
        change = accepted.json()
        assert (change["by"], change["title"]) == ("Pat", finding["title"])
        ids = {ln["id"] for ln in client.get("/api/topology").json()["links"]}
        assert after["id"] in ids and before["id"] not in ids
        kinds = [f["kind"] for f in client.get("/api/discovery").json()["findings"]]
        assert "wrong-port" not in kinds
        assert client.get("/api/changes").json()["changes"] == [change]
        # Kept beside the topology, for the next start.
        restarted = changes_client(topology, tmp_path)
        assert after["id"] in {
            ln["id"] for ln in restarted.get("/api/topology").json()["links"]
        }
        assert client.delete(f"/api/changes/{change['id']}").status_code == 204
        ids = {ln["id"] for ln in client.get("/api/topology").json()["links"]}
        assert before["id"] in ids and after["id"] not in ids
        assert client.get("/api/changes").json()["changes"] == []
        assert client.delete(f"/api/changes/{change['id']}").status_code == 404

    def test_a_review_says_what_the_fix_does_to_redundancy(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        client = changes_client(topology, tmp_path)
        findings = client.get("/api/discovery").json()["findings"]
        rewired = next(f for f in findings if f["kind"] == "wrong-neighbor")
        review = client.get("/api/review", params={"finding": rewired["id"]}).json()
        # Both of its uplinks really go to the same switch.
        [(device, via)] = review["exposed"].items()
        assert device in rewired["devices"] and len(via) == 1
        retired = next(f for f in findings if f["kind"] == "not-seen")
        review = client.get("/api/review", params={"finding": retired["id"]}).json()
        assert len(review["removes"]) == 2 and review["adds"] == []
        assert len(review["exposed"]) == 1

    def test_only_fixes_the_latest_run_offers_are_accepted(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        client = changes_client(topology, tmp_path)
        findings = client.get("/api/discovery").json()["findings"]
        silent = next(f for f in findings if f["kind"] == "no-neighbors")
        assert client.get("/api/review", params={"finding": "nope"}).status_code == 404
        refused = client.post(
            "/api/changes", json={"finding": silent["id"], "by": "Pat"}
        )
        assert refused.status_code == 409
        assert "offers no fix" in refused.json()["detail"]
        unsigned = client.post("/api/changes", json={"finding": findings[0]["id"]})
        assert unsigned.status_code == 422

    def test_a_change_a_later_one_depends_on_is_reverted_last(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        client = changes_client(topology, tmp_path)
        finding = next(
            f
            for f in client.get("/api/discovery").json()["findings"]
            if f["kind"] == "wrong-port"
        )
        first = client.post(
            "/api/changes", json={"finding": finding["id"], "by": "Pat"}
        ).json()
        # Then someone retires the link as fixed.
        moved = Link.model_validate(
            {k: v for k, v in first["fix"]["after"].items() if k != "id"}
        )
        later = Change.model_validate(
            {
                **first,
                "id": "later",
                "fix": {"kind": "retire", "summary": "Retire it", "before": moved},
            }
        )
        store = ChangeStore(tmp_path / "changes.json")
        store.save([*store.changes(), later])
        client = changes_client(topology, tmp_path)
        refused = client.delete(f"/api/changes/{first['id']}")
        assert refused.status_code == 409
        assert "revert that first" in refused.json()["detail"]
        assert client.delete("/api/changes/later").status_code == 204
        assert client.delete(f"/api/changes/{first['id']}").status_code == 204

    def test_an_accepted_fix_follows_a_device_renamed_in_hirdir(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        data = topology.model_dump(mode="json", exclude_computed_fields=True)
        for i, device in enumerate(data["devices"]):
            device["hid"] = f"0193a8e2-6c1f-7a10-8b2c-{i:012x}"
        keyed = Topology.model_validate(data)
        client = changes_client(keyed, tmp_path)
        finding = next(
            f
            for f in client.get("/api/discovery").json()["findings"]
            if f["kind"] == "not-seen"
        )
        accepted = client.post(
            "/api/changes", json={"finding": finding["id"], "by": "Pat", "note": "Gone"}
        )
        assert accepted.status_code == 201
        old = finding["devices"][0]
        text = json.dumps(data).replace(f'"{old}"', f'"{old}-new"')
        renamed = Topology.model_validate(json.loads(text))
        links = changes_client(renamed, tmp_path).get("/api/topology").json()["links"]
        assert len(links) == len(renamed.links) - 1

    def test_changes_that_no_longer_apply_stop_the_server_starting(
        self, topology: Topology, tmp_path: Path
    ) -> None:
        gone = Link.model_validate(
            {
                "a": {"device": "dal-core-01", "interface": "Gi9/9"},
                "b": {"device": "dal-core-02", "interface": "Gi9/9"},
                "speed_mbps": 1000,
            }
        )
        change = Change(
            id="x",
            finding="not-seen:x",
            title="Not seen",
            fix=Fix(kind="retire", summary="Retire it", before=gone),
            note="",
            by="Pat",
            at=AT,
        )
        ChangeStore(tmp_path / "changes.json").save([change])
        with pytest.raises(ChangesError, match="no longer applies"):
            changes_client(topology, tmp_path)


class TestExpected:
    def test_findings_marked_expected_are_set_aside(self, topology: Topology) -> None:
        state = AllUp(topology)
        cabling = drifted(topology)
        at = lab_in(cabling)
        found = SimulatedDiscovery(topology, cabling, state).discover(at)
        result = compare(topology, found, Visibility.of(state.snapshot(at)))
        aside = {
            f.id
            for f in result.findings
            if f.kind in ("not-seen", "unknown-device", "no-neighbors")
        }
        shown = expecting(result, aside, topology)
        assert [f.kind for f in shown.findings] == [
            *["wrong-neighbor"] * 4,
            "wrong-port",
            "undocumented",
        ]
        assert {f.id for f in shown.expected} == aside
        # The link across the media converter, and the silent switch's links.
        assert Counter(shown.links.values())["expected"] == 3
        assert "not-seen" not in shown.links.values()
        # Left unknown: what the renamed switch's LLDP and the WAN
        # optimizer say they are, on documented ports.
        [old] = cabling.renamed.values()
        [(inline, _)] = cabling.inline.values()
        assert {s.b.device for s in shown.seen if not s.known} == {old, inline}
        assert shown.confirmed == result.confirmed
        assert expecting(result, set(), topology).findings == result.findings

    def test_a_switch_expected_silent_covers_its_links_while_it_does_not_answer(
        self, topology: Topology
    ) -> None:
        device = "hou-acc-01"
        found = tables(topology)
        # LLDP off: it does not advertise, and now it does not answer either.
        del found[device]
        for name, rows in found.items():
            found[name] = [n for n in rows if not n.remote.lower().startswith(device)]
        result = compare(
            topology, run(found), Visibility.of(AllUp(topology).snapshot(AT))
        )
        assert {f.kind for f in result.findings} == {"not-seen"}
        shown = expecting(result, {f"no-neighbors:{device}"}, topology)
        assert shown.findings == []
        assert {f.covered_by for f in shown.expected} == {f"no-neighbors:{device}"}
        assert set(shown.links.values()) == {"expected"}
