"""Generate mock topologies for the prototype.

Two hub data centers, each with a WAN edge, core, distribution, and access
tier, and branch sites dual-homed to both hubs over carrier circuits. Every
access switch uplinks to a distribution pair, and pairs are joined by
two-member LAGs, so the hierarchy and neighbor views have realistic shapes.

With ``--oncall``, it also writes an on-call directory for the topology:
a team for WAN circuits, one for the hub data centers, one per area of the
country, and a NOC team for everything else, each with fictional people on
a rotation, and contacts for the fictional carriers.

``--preset layers`` writes the layered sample instead: transports,
tunnels, fabrics, and networks stacked over them (see ``mocklayers``).

Usage::

    uv run python -m sunstone.mockgen --preset large -o ../data/sample/large.yaml \
        --oncall ../data/sample/large.oncall.yaml
"""

import argparse
import random
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from sunstone.model import (
    Circuit,
    Device,
    Endpoint,
    ExternalEnd,
    Fabric,
    FabricMember,
    Lag,
    LagEnd,
    Link,
    Location,
    NamedNetwork,
    Region,
    Role,
    Sides,
    Site,
    Topology,
    Transport,
    TransportEnd,
)
from sunstone.oncall import (
    DEFAULT_URGENCY,
    Carrier,
    Directory,
    HandoverTimes,
    Match,
    Person,
    Rotation,
    Route,
    Team,
)

# (code, name, region, lat, lon, time zone). The first two are the hubs.
CITIES = [
    ("DAL", "Dallas DC", "South", 32.7767, -96.7970, "America/Chicago"),
    ("IAD", "Ashburn DC", "Mid-Atlantic", 39.0438, -77.4874, "America/New_York"),
    ("HOU", "Houston", "South", 29.7604, -95.3698, "America/Chicago"),
    ("AUS", "Austin", "South", 30.2672, -97.7431, "America/Chicago"),
    ("SAT", "San Antonio", "South", 29.4241, -98.4936, "America/Chicago"),
    ("FTW", "Fort Worth", "South", 32.7555, -97.3308, "America/Chicago"),
    ("ELP", "El Paso", "South", 31.7619, -106.4850, "America/Denver"),
    ("OKC", "Oklahoma City", "South", 35.4676, -97.5164, "America/Chicago"),
    ("TUL", "Tulsa", "South", 36.1540, -95.9928, "America/Chicago"),
    ("LIT", "Little Rock", "South", 34.7465, -92.2896, "America/Chicago"),
    ("MSY", "New Orleans", "South", 29.9511, -90.0715, "America/Chicago"),
    ("BTR", "Baton Rouge", "South", 30.4515, -91.1871, "America/Chicago"),
    ("MEM", "Memphis", "Southeast", 35.1495, -90.0490, "America/Chicago"),
    ("BNA", "Nashville", "Southeast", 36.1627, -86.7816, "America/Chicago"),
    ("ATL", "Atlanta", "Southeast", 33.7490, -84.3880, "America/New_York"),
    ("BHM", "Birmingham", "Southeast", 33.5186, -86.8104, "America/Chicago"),
    ("JAX", "Jacksonville", "Southeast", 30.3322, -81.6557, "America/New_York"),
    ("MCO", "Orlando", "Southeast", 28.5383, -81.3792, "America/New_York"),
    ("TPA", "Tampa", "Southeast", 27.9506, -82.4572, "America/New_York"),
    ("MIA", "Miami", "Southeast", 25.7617, -80.1918, "America/New_York"),
    ("CLT", "Charlotte", "Southeast", 35.2271, -80.8431, "America/New_York"),
    ("RDU", "Raleigh", "Southeast", 35.7796, -78.6382, "America/New_York"),
    ("RIC", "Richmond", "Mid-Atlantic", 37.5407, -77.4360, "America/New_York"),
    ("DCA", "Washington", "Mid-Atlantic", 38.9072, -77.0369, "America/New_York"),
    ("BWI", "Baltimore", "Mid-Atlantic", 39.2904, -76.6122, "America/New_York"),
    ("PHL", "Philadelphia", "Mid-Atlantic", 39.9526, -75.1652, "America/New_York"),
    ("NYC", "New York", "Northeast", 40.7128, -74.0060, "America/New_York"),
    ("EWR", "Newark", "Northeast", 40.7357, -74.1724, "America/New_York"),
    ("BOS", "Boston", "Northeast", 42.3601, -71.0589, "America/New_York"),
    ("BDL", "Hartford", "Northeast", 41.7658, -72.6734, "America/New_York"),
    ("PVD", "Providence", "Northeast", 41.8240, -71.4128, "America/New_York"),
    ("ALB", "Albany", "Northeast", 42.6526, -73.7562, "America/New_York"),
    ("BUF", "Buffalo", "Northeast", 42.8864, -78.8784, "America/New_York"),
    ("PIT", "Pittsburgh", "Northeast", 40.4406, -79.9959, "America/New_York"),
    ("CLE", "Cleveland", "Midwest", 41.4993, -81.6944, "America/New_York"),
    ("CMH", "Columbus", "Midwest", 39.9612, -82.9988, "America/New_York"),
    ("CVG", "Cincinnati", "Midwest", 39.1031, -84.5120, "America/New_York"),
    ("DTW", "Detroit", "Midwest", 42.3314, -83.0458, "America/Detroit"),
    (
        "IND",
        "Indianapolis",
        "Midwest",
        39.7684,
        -86.1581,
        "America/Indiana/Indianapolis",
    ),
    ("SDF", "Louisville", "Midwest", 38.2527, -85.7585, "America/Kentucky/Louisville"),
    ("ORD", "Chicago", "Midwest", 41.8781, -87.6298, "America/Chicago"),
    ("MKE", "Milwaukee", "Midwest", 43.0389, -87.9065, "America/Chicago"),
    ("MSP", "Minneapolis", "Midwest", 44.9778, -93.2650, "America/Chicago"),
    ("DSM", "Des Moines", "Midwest", 41.5868, -93.6250, "America/Chicago"),
    ("STL", "St. Louis", "Midwest", 38.6270, -90.1994, "America/Chicago"),
    ("MCI", "Kansas City", "Midwest", 39.0997, -94.5786, "America/Chicago"),
    ("OMA", "Omaha", "Midwest", 41.2565, -95.9345, "America/Chicago"),
    ("ICT", "Wichita", "Midwest", 37.6872, -97.3301, "America/Chicago"),
    ("DEN", "Denver", "Mountain", 39.7392, -104.9903, "America/Denver"),
    ("ABQ", "Albuquerque", "Mountain", 35.0844, -106.6504, "America/Denver"),
    ("PHX", "Phoenix", "Mountain", 33.4484, -112.0740, "America/Phoenix"),
    ("TUS", "Tucson", "Mountain", 32.2226, -110.9747, "America/Phoenix"),
    ("LAS", "Las Vegas", "Mountain", 36.1699, -115.1398, "America/Los_Angeles"),
    ("SLC", "Salt Lake City", "Mountain", 40.7608, -111.8910, "America/Denver"),
    ("BOI", "Boise", "Mountain", 43.6150, -116.2023, "America/Boise"),
    ("LAX", "Los Angeles", "West", 34.0522, -118.2437, "America/Los_Angeles"),
    ("SAN", "San Diego", "West", 32.7157, -117.1611, "America/Los_Angeles"),
    ("SFO", "San Francisco", "West", 37.7749, -122.4194, "America/Los_Angeles"),
    ("SJC", "San Jose", "West", 37.3382, -121.8863, "America/Los_Angeles"),
    ("SMF", "Sacramento", "West", 38.5816, -121.4944, "America/Los_Angeles"),
    ("PDX", "Portland", "West", 45.5152, -122.6784, "America/Los_Angeles"),
    ("SEA", "Seattle", "West", 47.6062, -122.3321, "America/Los_Angeles"),
    ("GEG", "Spokane", "West", 47.6588, -117.4260, "America/Los_Angeles"),
]

# Fictional carriers: this is mock data and should not look like a real network.
PROVIDERS = [
    "Northwind Fiber",
    "Bluebonnet Telecom",
    "Crestline Networks",
    "Mesa Carrier",
    "Harbor Transit",
]
PLATFORMS: dict[Role, str] = {
    "wan-edge": "ASR1001-X",
    "core": "N9K-C9364C",
    "distribution": "C9500-48Y4C",
    "access": "C9300-48P",
}
NAME_PART: dict[Role, str] = {
    "wan-edge": "wan",
    "core": "core",
    "distribution": "dist",
    "access": "acc",
}
PORT_PREFIX = {
    100_000: "HundredGigE1/0/",
    10_000: "TenGigabitEthernet1/0/",
    1_000: "GigabitEthernet1/0/",
}


# Fictional people for the on-call directory.
FIRST_NAMES = [
    "Pat", "Sam", "Lee", "Robin", "Alex", "Jordan", "Casey", "Morgan", "Riley",
    "Quinn", "Avery", "Drew", "Jamie", "Kai", "Noel", "Reese", "Sage", "Rowan",
]  # fmt: skip
LAST_NAMES = [
    "Rivera", "Chen", "Okafor", "Novak", "Haddad", "Lindqvist", "Moreau", "Tanaka",
    "Ibarra", "Kowalski", "Mensah", "Varga", "Duarte", "Byrne", "Sato", "Abara",
]  # fmt: skip
# Area teams: (id, name, regions, time zone). Areas without sites are left out.
AREAS = [
    ("network-central", "Network Central", ["South", "Midwest"], "America/Chicago"),
    (
        "network-east",
        "Network East",
        ["Southeast", "Northeast", "Mid-Atlantic"],
        "America/New_York",
    ),
    ("network-west", "Network West", ["West", "Mountain"], "America/Denver"),
]
# Regions inside larger ones, for nested groups. Areas without sites are left out.
PARENT_REGIONS = {
    "South": "Central",
    "Midwest": "Central",
    "Southeast": "Eastern",
    "Northeast": "Eastern",
    "Mid-Atlantic": "Eastern",
    "West": "Western",
    "Mountain": "Western",
}
# Data center halls: the WAN edge and core in one, the rest in the other.
HALLS: dict[Role, str] = {
    "wan-edge": "Hall A",
    "core": "Hall A",
    "distribution": "Hall B",
    "access": "Hall B",
}
# A Monday, when every rotation's first turn began.
ROTATIONS_START = date(2026, 1, 5)


@dataclass(frozen=True)
class Preset:
    """Size of a generated topology."""

    sites: int
    hub_dist_pairs: int
    hub_access_per_pair: int
    branch_access: tuple[int, int]
    internet: bool = False
    """Also an Internet circuit at every site, and a DMVPN fabric over it."""


PRESETS = {
    "small": Preset(
        sites=5, hub_dist_pairs=1, hub_access_per_pair=6, branch_access=(4, 8)
    ),
    "large": Preset(
        sites=63,
        hub_dist_pairs=3,
        hub_access_per_pair=16,
        branch_access=(20, 66),
        internet=True,
    ),
}


class _Builder:
    """Collects devices and links, handing out interface and LAG names."""

    def __init__(self, rng: random.Random, sites: list[Site]) -> None:
        self.rng = rng
        self.devices: list[Device] = []
        self.links: list[Link] = []
        self._site_index = {s.code: i + 1 for i, s in enumerate(sites)}
        self._per_site: Counter[str] = Counter()
        self._ports: Counter[tuple[str, int]] = Counter()
        self._lags: Counter[str] = Counter()

    def device(self, site: Site, role: Role, n: int) -> str:
        """Add a device.

        Args:
            site: Where it is.
            role: Its tier.
            n: Its number within the site and role.

        Returns:
            The device name, such as ``dal-core-01``.

        Raises:
            None
        """
        self._per_site[site.code] += 1
        name = f"{site.code.lower()}-{NAME_PART[role]}-{n:02d}"
        mgmt_ip = f"10.{self._site_index[site.code]}.0.{self._per_site[site.code]}"
        self.devices.append(
            Device(
                name=name,
                site=site.code,
                role=role,
                platform=PLATFORMS[role],
                mgmt_ip=mgmt_ip,
            )
        )
        return name

    def link(
        self,
        a: str,
        b: str,
        speed_mbps: int,
        members: int = 1,
        circuit: Circuit | None = None,
    ) -> None:
        """Connect two devices, as a LAG when ``members`` is more than one.

        Args:
            a: First device name.
            b: Second device name.
            speed_mbps: Speed of each member link.
            members: Number of parallel links; more than one forms a LAG.
            circuit: Carrier circuit; makes the link a WAN link.

        Raises:
            None
        """
        lag_a = self._next_lag(a) if members > 1 else None
        lag_b = self._next_lag(b) if members > 1 else None
        for _ in range(members):
            port_a = self._next_port(a, speed_mbps)
            port_b = self._next_port(b, speed_mbps)
            self.links.append(
                Link(
                    a=Endpoint(device=a, interface=port_a, lag=lag_a),
                    b=Endpoint(device=b, interface=port_b, lag=lag_b),
                    speed_mbps=speed_mbps,
                    kind="wan" if circuit else "lan",
                    circuit=circuit,
                )
            )

    def circuit(self) -> Circuit:
        """Make up a carrier circuit.

        Returns:
            A circuit from a random fictional provider.

        Raises:
            None
        """
        provider = self.rng.choice(PROVIDERS)
        number = self.rng.randrange(100_000, 1_000_000)
        return Circuit(
            provider=provider, circuit_id=Sides(a=f"{provider[:2].upper()}-{number}")
        )

    def _next_port(self, device: str, speed_mbps: int) -> str:
        self._ports[(device, speed_mbps)] += 1
        return f"{PORT_PREFIX[speed_mbps]}{self._ports[(device, speed_mbps)]}"

    def _next_lag(self, device: str) -> str:
        self._lags[device] += 1
        return f"Port-channel{self._lags[device]}"


def _build_site(b: _Builder, site: Site, hub: bool, preset: Preset) -> list[str]:
    """Add one site's devices and internal links.

    Args:
        b: The builder to add to.
        site: The site.
        hub: True for a hub data center, False for a branch.
        preset: Sizes to use.

    Returns:
        The names of the site's two WAN edge routers.

    Raises:
        None
    """
    wans = [b.device(site, "wan-edge", i) for i in (1, 2)]
    if hub:
        cores = [b.device(site, "core", i) for i in (1, 2)]
        for w in wans:
            for c in cores:
                b.link(w, c, 100_000)
        b.link(cores[0], cores[1], 100_000, members=2)
        uplinks, uplink_speed = cores, 100_000
        pairs, per_pair = preset.hub_dist_pairs, preset.hub_access_per_pair
    else:
        uplinks, uplink_speed = wans, 10_000
        pairs, per_pair = 1, b.rng.randint(*preset.branch_access)
    access_n = 0
    for p in range(pairs):
        dists = [b.device(site, "distribution", 2 * p + i) for i in (1, 2)]
        for d in dists:
            for u in uplinks:
                b.link(u, d, uplink_speed)
        b.link(dists[0], dists[1], 10_000, members=2)
        for _ in range(per_pair):
            access_n += 1
            access = b.device(site, "access", access_n)
            for d in dists:
                b.link(d, access, 10_000)
    return wans


def generate(preset: Preset, seed: int) -> Topology:
    """Generate a topology.

    Args:
        preset: Sizes to use.
        seed: Random seed; the same seed and preset give the same topology.

    Returns:
        The generated, validated topology.

    Raises:
        ValueError: If the preset asks for fewer than 2 or more sites than
            there are cities.
    """
    if not 2 <= preset.sites <= len(CITIES):
        raise ValueError(f"sites must be between 2 and {len(CITIES)}")
    rng = random.Random(seed)
    sites = [
        Site(code=code, name=name, region=region, lat=lat, lon=lon, time_zone=zone)
        for code, name, region, lat, lon, zone in CITIES[: preset.sites]
    ]
    b = _Builder(rng, sites)
    hub_wans = [_build_site(b, s, True, preset) for s in sites[:2]]
    for i in range(2):
        b.link(hub_wans[0][i], hub_wans[1][i], 100_000, circuit=b.circuit())
    spokes = []
    for site in sites[2:]:
        wans = _build_site(b, site, False, preset)
        # Dual-homed: wan-01 to the first hub, wan-02 to the second.
        for i in range(2):
            speed = rng.choice([1_000, 10_000])
            b.link(wans[i], hub_wans[i][i], speed, circuit=b.circuit())
        spokes.append(wans[0])
    if not preset.internet:
        return labeled(
            with_groups(Topology(sites=sites, devices=b.devices, links=b.links))
        )
    return labeled(
        with_groups(_with_internet(b, sites, ([w[0] for w in hub_wans], spokes), seed))
    )


def with_groups(topology: Topology) -> Topology:
    """Name the whole network, nest its regions, and put the hubs' devices
    in halls.

    Args:
        topology: A generated topology, its first two sites the hubs.

    Returns:
        The same network as Enterprise, with each region inside a larger
        one and two halls at each hub.

    Raises:
        None
    """
    used = sorted({s.region for s in topology.sites if s.region})
    parents = sorted({PARENT_REGIONS[r] for r in used})
    hubs = [s.code for s in topology.sites[:2]]
    return Topology.model_validate(
        {
            **dict(topology),
            "name": "Enterprise",
            "regions": [Region(name=p) for p in parents]
            + [Region(name=r, parent=PARENT_REGIONS[r]) for r in used],
            "locations": [
                Location(site=h, name=hall)
                for h in hubs
                for hall in ("Hall A", "Hall B")
            ],
            "devices": [
                d.model_copy(update={"location": HALLS[d.role]})
                if d.site in hubs
                else d
                for d in topology.devices
            ],
        }
    )


# What a circuit into each kind of transport is called in its CID.
CID_TAGS = {
    "internet": "INET",
    "private-wan": "MPLS",
    "research": "REN",
    "e-lan": "ELAN",
    "e-tree": "ETREE",
}


def labeled(topology: Topology) -> Topology:
    """Give every connection the enterprise's own ID, and say what carries
    the bits at each port where the generator has not.

    Circuits are numbered by where they go: ``DAL-INET-01`` into the
    Internet, ``DAL-IAD-01`` between two sites, ``IAD-NIMBUS-01`` to an
    external node over a circuit; cables, cross-connects and cables to
    someone else's device among them, by site (``DAL-C0001``, a cable ID);
    tunnels and fabrics in turn (``TUN-0001``, ``FAB-01``); port channels by
    where they go (``DAL-PO01`` inside a site, ``DAL-IAD-PO01`` between
    two), each listed once from its members.
    Links of 10 Gbps and more, and circuits, are fiber; the rest copper.

    Args:
        topology: A generated topology.

    Returns:
        The same topology, with those set where they were not.

    Raises:
        None
    """
    site = {d.name: d.site for d in topology.devices}
    kinds = {t.name: t.service or t.kind for t in topology.transports}
    counts: Counter[str] = Counter()

    def numbered(prefix: str, width: int = 2, sep: str = "-") -> str:
        counts[prefix] += 1
        return f"{prefix}{sep}{counts[prefix]:0{width}d}"

    links = []
    for ln in topology.links:
        here, b = site[ln.a.device], ln.b
        update: dict[str, object] = {}
        if ln.enterprise_cid is None:
            if isinstance(b, TransportEnd):
                name = numbered(f"{here}-{CID_TAGS[kinds[b.transport]]}")
                update["enterprise_cid"] = Sides(a=name, z=None)
            elif isinstance(b, ExternalEnd) and ln.circuit:
                tag = b.external.split()[0].upper()
                update["enterprise_cid"] = Sides(a=numbered(f"{here}-{tag}"))
            elif (
                isinstance(b, Endpoint) and ln.circuit and ln.circuit.type == "carrier"
            ):
                pair = f"{here}-{site[b.device]}"
                update["enterprise_cid"] = Sides(a=numbered(pair))
            else:
                update["enterprise_cid"] = Sides(a=numbered(f"{here}-C", 4, ""))
        if ln.medium is None:
            fast = ln.speed_mbps >= 10_000 or ln.circuit is not None
            update["medium"] = "fiber" if fast else "copper"
        links.append(ln.model_copy(update=update))
    tunnels = [
        t
        if t.enterprise_cid
        else t.model_copy(update={"enterprise_cid": Sides(a=numbered("TUN", 4))})
        for t in topology.tunnels
    ]
    fabrics = [
        f
        if f.enterprise_cid
        else f.model_copy(update={"enterprise_cid": Sides(a=numbered("FAB"))})
        for f in topology.fabrics
    ]
    lags = list(topology.lags)
    listed = {(e.device, e.interface) for lag in lags for e in (lag.a, lag.b)}
    for ln in links:
        a, b = ln.a, ln.b
        if not (isinstance(b, Endpoint) and a.lag and b.lag):
            continue
        if (a.device, a.lag) in listed:
            continue
        here, there = site[a.device], site[b.device]
        prefix = f"{here}-PO" if here == there else f"{here}-{there}-PO"
        lags.append(
            Lag(
                a=LagEnd(device=a.device, interface=a.lag),
                b=LagEnd(device=b.device, interface=b.lag),
                enterprise_cid=Sides(a=numbered(prefix, 2, "")),
            )
        )
        listed |= {(a.device, a.lag), (b.device, b.lag)}
    return Topology.model_validate(
        {
            **dict(topology),
            "links": links,
            "tunnels": tunnels,
            "fabrics": fabrics,
            "lags": lags,
        }
    )


def _with_internet(
    b: _Builder, sites: list[Site], routers: tuple[list[str], list[str]], seed: int
) -> Topology:
    """Add an Internet circuit to each site's first WAN router, and a DMVPN
    fabric over the Internet with the hubs' routers as its hubs.

    Args:
        b: The builder, with every site built.
        sites: Every site.
        routers: The hubs' first WAN routers, then the branches'.
        seed: Random seed.

    Returns:
        The topology, with the Internet as a transport.

    Raises:
        None
    """
    # Its own random numbers, so the rest of the topology stays as it was.
    rng = random.Random(seed + 1)
    hubs, spokes = routers
    port = "GigabitEthernet0/0/0"
    for device in hubs + spokes:
        provider = rng.choice(PROVIDERS)
        number = rng.randrange(100_000, 1_000_000)
        b.links.append(
            Link(
                a=Endpoint(device=device, interface=port),
                b=TransportEnd(transport="INET"),
                speed_mbps=rng.choice([500, 1_000]),
                kind="wan",
                circuit=Circuit(
                    provider=provider,
                    circuit_id=Sides(a=f"{provider[:2].upper()}-{number}", z=None),
                ),
                # Tunnels to the other sites ride it, and it is the site's way out.
                edges=["transit", "egress"],
                neighbors="provider",
            )
        )
    members = [
        FabricMember(device=d, interface="Tunnel100", role=role, source=port)
        for role, devices in (("hub", hubs), ("spoke", spokes))
        for d in devices
    ]
    return Topology(
        sites=sites,
        devices=b.devices,
        links=b.links,
        networks=[
            NamedNetwork(name="black", boundary="outside", description="Circuits"),
            NamedNetwork(name="corp", description="Offices and data centers"),
        ],
        transports=[Transport(name="INET", kind="internet", network="black")],
        fabrics=[
            Fabric(
                name="DMVPN-INET",
                network="corp",
                rides="black",
                shape="hub-spoke-dynamic",
                technology="DMVPN phase 3",
                members=members,
            )
        ],
    )


def generate_directory(topology: Topology, seed: int) -> Directory:
    """Generate an on-call directory for a topology.

    Args:
        topology: The topology the teams own.
        seed: Random seed; the same seed and topology give the same directory.

    Returns:
        Teams for WAN circuits, the hub data centers, each area with branch
        sites, and everything else, in that order of routes; fictional people with
        phone numbers from the range kept for fiction (555-0100 to 555-0199);
        a contact for each carrier; and the NOC's two 12-hour shifts, changing
        at 07:00 and 19:00 in Dallas.

    Raises:
        None
    """
    rng = random.Random(seed)
    names = rng.sample([f"{f} {last}" for f in FIRST_NAMES for last in LAST_NAMES], 60)
    people: list[Person] = []

    def hire(count: int) -> list[str]:
        hired = []
        for _ in range(count):
            name = names.pop()
            person_id = name.lower().replace(" ", "-")
            phone = f"+1 214 555 01{len(people):02d}"
            people.append(Person(id=person_id, name=name, phone=phone))
            hired.append(person_id)
        return hired

    def team(head: tuple[str, str], rotation: dict, size: int) -> Team:
        team_id, name = head
        return Team(
            id=team_id,
            name=name,
            rotation=Rotation(people=hire(size), starts=ROTATIONS_START, **rotation),
            manager=hire(1)[0],
        )

    weekly = {"every_days": 7, "handoff": "09:00"}
    daily = {"every_days": 1, "handoff": "08:00", "time_zone": "America/Chicago"}
    teams = [
        team(("wan", "WAN and carriers"), daily, 3),
        team(
            ("datacenter", "Data centers"), weekly | {"time_zone": "America/Chicago"}, 4
        ),
    ]
    routes = [
        Route(match=Match(kinds=["wan"]), team="wan"),
        Route(
            match=Match(sites=[s.code for s in topology.sites[:2]]), team="datacenter"
        ),
    ]
    # The hubs are the data centers' whatever their region.
    regions = {s.region for s in topology.sites[2:] if s.region}
    for team_id, name, area, zone in AREAS:
        present = [r for r in area if r in regions]
        if present:
            teams.append(team((team_id, name), weekly | {"time_zone": zone}, 4))
            routes.append(Route(match=Match(regions=present), team=team_id))
    teams.append(team(("noc", "NOC"), daily | {"handoff": "07:00"}, 3))
    routes.append(Route(team="noc"))
    providers = sorted({ln.circuit.provider for ln in topology.links if ln.circuit})
    carriers = [
        Carrier(
            provider=p,
            phone=f"+1 800 555 01{i:02d}",
            portal=f"https://noc.{p.split()[0].lower()}.example",
        )
        for i, p in enumerate(providers)
    ]
    return Directory(
        people=people,
        teams=teams,
        routes=routes,
        carriers=carriers,
        urgency=dict(DEFAULT_URGENCY),
        handovers=HandoverTimes(at=["07:00", "19:00"], time_zone="America/Chicago"),
    )


def directory_yaml(directory: Directory, header: str) -> str:
    """Render an on-call directory as the YAML the loader reads.

    Args:
        directory: The directory.
        header: Comment placed at the top of the file.

    Returns:
        YAML text that spells out rotations and escalation, but leaves out
        empty conditions.

    Raises:
        None
    """
    data = directory.model_dump(mode="json", exclude_none=True)
    for route in data["routes"]:
        match = {k: v for k, v in route.pop("match").items() if v}
        if match:
            route["match"] = match
    body = yaml.safe_dump(data, sort_keys=False, default_flow_style=None, width=120)
    return f"# {header}\n{body}"


def to_yaml(topology: Topology, header: str) -> str:
    """Render a topology as the YAML the loader reads.

    Args:
        topology: The topology.
        header: Comment placed at the top of the file.

    Returns:
        YAML text without computed fields, defaults, or empty values.

    Raises:
        None
    """
    data = topology.model_dump(
        mode="json",
        exclude_none=True,
        exclude_defaults=True,
        exclude={"links": {"__all__": {"id"}}, "lags": {"__all__": {"id"}}},
    )
    for link in data["links"]:
        shared = "transport" in link["b"]
        if len(link.get("neighbors", [])) == 1:
            # One value is written as it reads: neighbors: provider.
            link["neighbors"] = link["neighbors"][0]
        if "enterprise_cid" in link:
            link["enterprise_cid"] = _written(link["enterprise_cid"], shared)
        if "circuit" in link:
            link["circuit"]["circuit_id"] = _written(
                link["circuit"]["circuit_id"], shared
            )
    for kind in ("tunnels", "fabrics", "lags"):
        for item in data.get(kind, []):
            for at, ids in (
                (item, "enterprise_cid"),
                (item.get("circuit", {}), "circuit_id"),
            ):
                if ids in at:
                    at[ids] = _written(at[ids], False)
    body = yaml.safe_dump(data, sort_keys=False, default_flow_style=None, width=120)
    return f"# {header}\n{body}"


def _written(sides: dict[str, str], shared: bool) -> str | dict[str, str]:
    """An ID's sides as a hand-written file would have them.

    Args:
        sides: ``a``, and ``z`` unless it is blank.
        shared: It is a circuit into a shared transport, where a plain value
            is the A side's only.

    Returns:
        A plain value where that reads back the same; else both sides, with
        ``z: ''`` for a blank Z side.
    """
    z = sides.get("z")
    if z == sides["a"] or (z is None and shared):
        return sides["a"]
    return {"a": sides["a"], "z": z or ""}


def main() -> None:
    """Write a generated topology to a file.

    Raises:
        SystemExit: On invalid arguments.
    """
    parser = argparse.ArgumentParser(description="Generate a mock Sunstone topology.")
    parser.add_argument(
        "--preset", choices=[*sorted(PRESETS), "layers"], default="small"
    )
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--oncall", type=Path, help="also write an on-call directory")
    args = parser.parse_args()

    if args.preset == "layers":
        # Imported here: the layered sample builds on this module's cities.
        from sunstone.mocklayers import generate_layers

        topology = generate_layers(args.seed)
    else:
        topology = generate(PRESETS[args.preset], args.seed)
    header = (
        f"Mock data, not a real network. Generated by: "
        f"sunstone.mockgen --preset {args.preset} --seed {args.seed}"
    )
    args.output.write_text(to_yaml(topology, header), encoding="utf-8")
    print(
        f"{args.output}: {len(topology.sites)} sites, {len(topology.devices)} devices, "
        f"{len(topology.links)} links"
    )
    if args.oncall:
        directory = generate_directory(topology, args.seed)
        args.oncall.write_text(directory_yaml(directory, header), encoding="utf-8")
        print(
            f"{args.oncall}: {len(directory.teams)} teams, "
            f"{len(directory.people)} people"
        )


if __name__ == "__main__":
    main()
