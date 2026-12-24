from datetime import UTC, datetime, timedelta

import pytest

from sunstone.impact import Failures, Network
from sunstone.layouts import DeviceCenter, LinksCenter, SiteCenter
from sunstone.live import (
    DeviceState,
    InterfaceState,
    NetworkState,
    Reachability,
    StateEvent,
)
from sunstone.model import Topology
from sunstone.problems import (
    LiveView,
    Onset,
    Past,
    Problem,
    Wrong,
    all_wrong,
    find_problems,
)

AT = datetime(2026, 10, 27, 15, 0, tzinfo=UTC)
WAN = {
    "kind": "wan",
    "circuit": {"carrier": "Mesa Carrier", "carrier_circuit_id": "ME-1"},
}
CIRCUIT_TO_A = "a-wan-01:gigabitethernet1/0/1--c-wan-01:gigabitethernet1/0/1"


def link(a: str, b: str, speed: int = 10_000, **extra: object) -> dict:
    (ad, ai), (bd, bi) = a.split(":"), b.split(":")
    ends = {"a": {"device": ad, "interface": ai}, "b": {"device": bd, "interface": bi}}
    return {**ends, "speed_mbps": speed, **extra}


@pytest.fixture
def network() -> Network:
    """Hubs A and B with a core each; a-acc-01 hangs off a-core-01 by a
    two-link LAG; branch C's one router links to both hubs and to its two
    access switches. The web UI's unit tests use the same network."""
    lag = [
        {
            "a": {"device": "a-core-01", "interface": f"Te1/0/{i}", "lag": "Po1"},
            "b": {"device": "a-acc-01", "interface": f"Te1/0/{48 + i}", "lag": "Po10"},
            "speed_mbps": 10_000,
        }
        for i in (1, 2)
    ]
    topology = Topology.model_validate(
        {
            "sites": [
                {"code": "A", "name": "Hub A", "latitude": 32.8, "longitude": -96.8},
                {"code": "B", "name": "Hub B", "latitude": 39.0, "longitude": -77.5},
                {"code": "C", "name": "Branch C", "latitude": 29.8, "longitude": -95.4},
            ],
            "devices": [
                {"name": "a-wan-01", "site": "A", "role": "wan-edge"},
                {"name": "a-core-01", "site": "A", "role": "core"},
                {"name": "a-acc-01", "site": "A", "role": "access"},
                {"name": "b-wan-01", "site": "B", "role": "wan-edge"},
                {"name": "b-core-01", "site": "B", "role": "core"},
                {"name": "c-wan-01", "site": "C", "role": "wan-edge"},
                {"name": "c-acc-01", "site": "C", "role": "access"},
                {"name": "c-acc-02", "site": "C", "role": "access"},
            ],
            "links": [
                link("a-wan-01:Hu1/0/1", "a-core-01:Hu1/0/1", 100_000),
                *lag,
                link("b-wan-01:Hu1/0/1", "b-core-01:Hu1/0/1", 100_000),
                link("a-wan-01:Hu1/0/2", "b-wan-01:Hu1/0/2", 100_000, **WAN),
                link("c-wan-01:Gi1/0/1", "a-wan-01:Gi1/0/1", 1_000, **WAN),
                link("c-wan-01:Gi1/0/2", "b-wan-01:Gi1/0/1", 1_000, **WAN),
                link("c-wan-01:Te1/0/1", "c-acc-01:Te1/0/49"),
                link("c-wan-01:Te1/0/2", "c-acc-02:Te1/0/49"),
            ],
        }
    )
    return Network(topology)


def device(name: str, **extra: object) -> DeviceState:
    reachability = [Reachability(position="west", rtt_ms=2, loss_pct=0)]
    fields = {"status": "up", "observed_at": AT, "stale": False}
    return DeviceState.model_validate(
        {"device": name, **fields, "reachability": reachability, **extra}
    )


def reading(dev: str, ifname: str, **extra: object) -> InterfaceState:
    fields = {"oper": "up", "in_pct": 10, "out_pct": 20, "observed_at": AT}
    return InterfaceState.model_validate(
        {"device": dev, "interface": ifname, **fields, "stale": False, **extra}
    )


def problems_for(
    network: Network, devices: list[DeviceState], interfaces: list[InterfaceState]
):
    state = NetworkState(
        source="test",
        generated_at=AT,
        positions=[],
        devices=devices,
        interfaces=interfaces,
    )
    return find_problems(network, LiveView(state))


HUBS = ["a-core-01", "b-core-01", "a-wan-01", "b-wan-01"]


def test_reach_finds_where_redundancy_already_ends(network: Network) -> None:
    reach = network.reach(Failures())
    assert reach.reached == set(network.names)
    assert dict(reach.fragile) == {
        "a-acc-01": ("a-core-01",),
        "c-acc-01": ("c-wan-01",),
        "c-acc-02": ("c-wan-01",),
    }


def test_a_parallel_link_is_a_second_link_but_not_a_second_way(
    network: Network,
) -> None:
    member = next(i for i, ln in network.links.items() if ln.a.lag == "Po1")
    reach = network.reach(Failures(links=frozenset([member])))
    assert reach.fragile["a-acc-01"] == ("a-core-01",)


def test_a_failed_device_cuts_off_what_hangs_on_it_only(network: Network) -> None:
    impact = network.impact(Failures(devices=frozenset(["c-wan-01"])))
    assert impact.cut_off == ["c-acc-01", "c-acc-02"]
    assert impact.exposed == {}


def test_devices_that_lose_their_second_way_are_named_with_what_they_now_depend_on(
    network: Network,
) -> None:
    impact = network.impact(Failures(links=frozenset([CIRCUIT_TO_A])))
    assert impact.cut_off == []
    # The access switches had no redundancy to lose, so only the router counts.
    assert impact.exposed == {"c-wan-01": ["b-wan-01"]}


def test_a_whole_site_fails(network: Network) -> None:
    failures = network.failures_of([SiteCenter(kind="site", id="A")])
    impact = network.impact(failures)
    assert impact.failed.devices == ["a-acc-01", "a-core-01", "a-wan-01"]
    # One core device is left, so everything now depends on it.
    assert impact.exposed == {
        "b-wan-01": ["b-core-01"],
        "c-wan-01": ["b-core-01", "b-wan-01"],
    }


def test_earlier_failures_are_not_counted_again(network: Network) -> None:
    before = Failures(links=frozenset([CIRCUIT_TO_A]))
    impact = network.impact(Failures(devices=frozenset(["b-wan-01"])), before)
    assert impact.cut_off == ["c-acc-01", "c-acc-02", "c-wan-01"]
    assert impact.exposed == {"a-wan-01": ["a-core-01"]}


def test_what_if_says_when_everything_named_is_already_gone(network: Network) -> None:
    before = Failures(devices=frozenset(["c-wan-01"]))
    behind = network.failures_of([DeviceCenter(kind="device", id="c-acc-01")])
    assert network.what_if(behind, before).already
    hub = network.failures_of([DeviceCenter(kind="device", id="a-wan-01")])
    assert not network.what_if(hub, before).already
    assert not network.what_if(behind).already


def test_a_branch_whose_router_is_unreachable_is_one_outage(network: Network) -> None:
    problems = problems_for(
        network,
        [*(device(d) for d in HUBS), device("c-wan-01", status="down")],
        [
            reading("a-wan-01", "Gi1/0/1", oper="down"),
            reading("b-wan-01", "Gi1/0/1", oper="down"),
        ],
    )
    assert len(problems) == 1
    outage = problems[0]
    assert (outage.kind, outage.title, outage.detail) == (
        "outage",
        "C cut off",
        "3 devices · 2 circuits ME-1, ME-1 down",
    )
    assert outage.target == SiteCenter(kind="site", id="C")
    assert (outage.lost, outage.exposed) == (3, 0)
    # The router is where reach stops; its unmonitored switches are cut off behind it.
    assert outage.impact is not None
    assert outage.impact.failed.devices == ["c-wan-01"]
    assert outage.impact.cut_off == ["c-acc-01", "c-acc-02"]
    assert len(outage.impact.failed.links) == 2


def test_problems_are_ranked_and_described(network: Network) -> None:
    problems = problems_for(
        network,
        [
            *(device(d) for d in HUBS if d != "b-wan-01"),
            device(
                "b-wan-01",
                reachability=[Reachability(position="west", rtt_ms=30, loss_pct=2.5)],
            ),
            device("c-wan-01"),
            device("c-acc-01", stale=True, observed_at=AT - timedelta(minutes=10)),
        ],
        [
            reading("a-wan-01", "Gi1/0/1", oper="down"),
            reading("c-wan-01", "Gi1/0/1", oper="down"),
            reading("a-wan-01", "Hu1/0/2", out_pct=97, in_pct=12),
        ],
    )
    assert [(p.kind, p.title, p.detail) for p in problems] == [
        (
            "link-down",
            "Circuit ME-1 down",
            "c-wan-01 Gi1/0/1 ↔ a-wan-01 Gi1/0/1 · 1 device left without redundancy",
        ),
        ("congested", "Circuit ME-1 at 97%", "a-wan-01 Hu1/0/2 → b-wan-01 · 100G link"),
        ("loss", "b-wan-01", "2.5% from west"),
        ("nodata", "c-acc-01", "last reading 10 min before this snapshot"),
    ]
    assert problems[0].target == LinksCenter(kind="links", ids=[CIRCUIT_TO_A])
    assert problems[0].impact is not None
    assert problems[0].impact.exposed == {"c-wan-01": ["b-wan-01"]}


def test_a_link_keeps_its_id_whether_busy_or_congested(network: Network) -> None:
    hubs = [device(d) for d in HUBS]
    busy = problems_for(network, hubs, [reading("a-wan-01", "Hu1/0/2", out_pct=85)])
    hot = problems_for(network, hubs, [reading("a-wan-01", "Hu1/0/2", out_pct=99)])
    assert (busy[0].kind, hot[0].kind) == ("busy", "congested")
    assert busy[0].id == hot[0].id


def test_nothing_is_wrong_when_everything_is_up(network: Network) -> None:
    assert problems_for(network, [device(d) for d in HUBS], []) == []


def saw(minute: int, kind: str, name: str) -> StateEvent:
    """An event so many minutes into the hour before ``AT``."""
    of = "link" if "--" in name else "device"
    at = AT - timedelta(minutes=60 - minute)
    return StateEvent.model_validate({"at": at, "kind": kind, of: name})


def began(problem: Problem, events: list[StateEvent]) -> int | None:
    """The minute a problem began, or None if before the events do."""
    onset = Past(events).problem(problem)
    assert not onset.just_began
    if onset.began is None:
        return None
    return 60 - int((AT - onset.began).total_seconds() // 60)


JUST = Onset(just_began=True)


def test_a_site_is_cut_off_when_the_last_of_its_routers_goes() -> None:
    topology = Topology.model_validate(
        {
            "sites": [
                {"code": "HUB", "name": "Hub", "latitude": 32.8, "longitude": -96.8},
                {"code": "SAT", "name": "Branch", "latitude": 29.4, "longitude": -98.5},
            ],
            "devices": [
                {"name": "hub-core-01", "site": "HUB", "role": "core"},
                {"name": "sat-wan-01", "site": "SAT", "role": "wan-edge"},
                {"name": "sat-wan-02", "site": "SAT", "role": "wan-edge"},
                {"name": "sat-acc-01", "site": "SAT", "role": "access"},
            ],
            "links": [
                link("sat-wan-01:Gi1", "hub-core-01:Gi1", 1_000, **WAN),
                link("sat-wan-02:Gi1", "hub-core-01:Gi2", 1_000, **WAN),
                link("sat-acc-01:Gi1", "sat-wan-01:Gi2"),
                link("sat-acc-01:Gi2", "sat-wan-02:Gi2"),
            ],
        }
    )
    routers = [device(d, status="down") for d in ("sat-wan-01", "sat-wan-02")]
    [outage] = problems_for(Network(topology), routers, [])
    assert outage.title == "SAT cut off"
    # The first to go left the site with one way out, which is not cut off.
    events = [saw(10, "down", "sat-wan-02"), saw(45, "down", "sat-wan-01")]
    assert began(outage, events) == 45
    # Down since before the events begin, it is older than the other.
    assert began(outage, events[1:]) == 45
    # One that came back in the last step and is down again now.
    assert Past([*events, saw(50, "up", "sat-wan-01")]).problem(outage) == JUST


def test_an_outage_began_when_the_device_at_its_edge_went_down(
    network: Network,
) -> None:
    [outage] = problems_for(network, [device("c-wan-01", status="down")], [])
    assert outage.impact is not None
    assert outage.impact.cut_off == ["c-acc-01", "c-acc-02"]
    # Down and back, then down for good; the branch behind it goes a step later.
    events = [
        saw(1, "down", "c-wan-01"),
        saw(2, "up", "c-wan-01"),
        saw(5, "link-down", CIRCUIT_TO_A),
        saw(10, "down", "c-wan-01"),
        saw(15, "down", "c-acc-01"),
    ]
    assert began(outage, events) == 10
    # Reported down with no event that says so: down before the events begin,
    # whatever happened behind it since.
    assert began(outage, events[-1:]) is None
    assert began(outage, []) is None


def test_each_kind_of_problem_counts_from_its_own_events(network: Network) -> None:
    [down] = problems_for(
        network,
        [device("a-wan-01"), device("c-wan-01")],
        [reading("c-wan-01", "Gi1/0/1", oper="down", in_pct=None, out_pct=None)],
    )
    assert down.kind == "link-down"
    # Busy for a while before it went down is not down.
    events = [saw(5, "busy", CIRCUIT_TO_A), saw(20, "link-down", CIRCUIT_TO_A)]
    assert began(down, events) == 20

    [busy] = problems_for(
        network,
        [device("a-wan-01"), device("c-wan-01")],
        [reading("c-wan-01", "Gi1/0/1", out_pct=90)],
    )
    assert busy.kind == "busy"
    # Passing 95% does not start it again; coming back from down does, and the
    # source gives no event for a load that stayed as it was.
    events = [saw(5, "busy", CIRCUIT_TO_A), saw(9, "congested", CIRCUIT_TO_A)]
    assert began(busy, events) == 5
    events += [saw(20, "link-down", CIRCUIT_TO_A), saw(30, "link-up", CIRCUIT_TO_A)]
    assert began(busy, events) == 30
    assert began(busy, events[-1:]) == 30
    # Events come in steps. Normal at the last one and busy now, it began since:
    # it is not older than the events, though none says when it began.
    ended = [saw(5, "busy", CIRCUIT_TO_A), saw(9, "load-normal", CIRCUIT_TO_A)]
    assert Past(ended).problem(busy) == JUST
    assert Past([*events, saw(40, "load-normal", CIRCUIT_TO_A)]).problem(busy) == JUST
    assert began(busy, []) is None

    lossy = Reachability(position="west", rtt_ms=9, loss_pct=4)
    [loss] = problems_for(network, [device("a-core-01", reachability=[lossy])], [])
    assert loss.kind == "loss"
    # Going down ended the first loss, with no event of its own.
    events = [
        saw(5, "loss", "a-core-01"),
        saw(10, "down", "a-core-01"),
        saw(20, "up", "a-core-01"),
        saw(40, "loss", "a-core-01"),
    ]
    assert began(loss, events) == 40


def test_what_is_wrong_takes_in_what_has_no_problem_of_its_own(
    network: Network,
) -> None:
    lossy = Reachability(position="west", rtt_ms=9, loss_pct=4)
    state = NetworkState(
        source="test",
        generated_at=AT,
        positions=[],
        devices=[
            device("a-wan-01"),
            device("b-core-01"),
            device("a-core-01", reachability=[lossy]),
            device("b-wan-01", stale=True),
            # The branch: its router is down, and what hangs off it with it.
            device("c-wan-01", status="down"),
            device("c-acc-01", status="down"),
        ],
        interfaces=[reading("a-wan-01", "Hu1/0/1", out_pct=97)],
    )
    wrong = all_wrong(network, LiveView(state))
    kinds = {name: w.kind for name, w in wrong.items() if "--" not in name}
    assert kinds == {
        "a-core-01": "loss",
        "b-wan-01": "nodata",
        "c-wan-01": "outage",
        "c-acc-01": "outage",
    }
    assert wrong[CIRCUIT_TO_A] == Wrong("link-down", ("c-wan-01",))
    [hot] = [w for w in wrong.values() if w.kind == "congested"]
    assert hot.ends == ()
    # Its reading would come from the end that stopped reporting.
    silent = {w.ends for w in wrong.values() if w.kind == "nodata" and w.ends}
    assert silent == {("b-wan-01",)}


def test_a_link_is_down_since_it_or_a_device_at_its_end_went_down() -> None:
    def since(events: list[StateEvent], *ends: str) -> Onset:
        return Past(events).wrong(CIRCUIT_TO_A, Wrong("link-down", ends))

    at = {m: AT - timedelta(minutes=60 - m) for m in (10, 20)}
    cut = saw(10, "link-down", CIRCUIT_TO_A)
    down = saw(20, "down", "c-wan-01")
    assert since([cut]).began == at[10]
    assert since([cut, down], "c-wan-01").began == at[10]
    assert since([down], "c-wan-01").began == at[20]
    # Down before the events begin, whatever its circuit did since.
    assert since([cut], "c-wan-01") == Onset()
