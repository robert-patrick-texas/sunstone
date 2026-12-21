"""Generate the layered sample: transports, tunnels, and networks over them.

Two data centers and twenty branches on the Internet, a carrier's private
WAN, or both, a few point-to-point circuits, and networks stacked over them:

- **black**: every circuit and both transports, outside the boundary.
- **corp**: two DMVPN fabrics, one over each transport, with the data
  centers' WAN routers as hubs; and a direct interconnect to a cloud.
- **dci**: a GRE+IPsec+MPLS tunnel between the data centers' WAN routers,
  the same routers that are the DMVPN hubs.
- **blue**: point-to-point tunnels between outer routers, over black.
- **blue2**: a FlexVPN hub and spokes at sites blue does not reach.
- **grey**: tunnels between inner routers, riding blue where there is blue,
  blue2 where there is that, and black directly elsewhere.
- **red-alpha** and **red-bravo**: tenants' networks over grey, through
  their own encryptors at grey sites; two sites have both.
- **partners**: an IPsec tunnel to a partner who runs its own end.
- **metro**: the carrier's Ethernet services, outside the boundary: two
  E-Line circuits between the data centers, bundled into one port channel;
  an E-LAN joining Dallas to Fort Worth, Austin, and San Antonio, which
  three of them reach over the local exchange carrier's E-Access; and an
  E-Tree whose roots are the data centers and whose leaves are four
  branches. dci rides the E-Lines in MACsec, with LLDP and CDP inside it,
  so the far end shows though the carrier passes nothing of ours; corp
  rides the E-LAN in MACsec to each of the others it talks to, with LLDP
  and CDP alongside it in clear, so each port shows Mesa's NTU and every
  router on the service.

Houston has two WAN switches with two Internet circuits each, from three
providers, and a blue router trunked to both. Tampa has one switch carrying
grey and black in different VLANs, trunked to a router whose grey tunnel
rides black directly.

Each circuit has its roles at the edge, as routing policy would set them at
its site. Every one is transit, since tunnels to other sites ride it. The
data centers' Internet circuits are also the way out (egress, through the
central gateway) and the way in to what they publish (ingress, a DMZ).
Branches with both transports break out locally to the mail service
(egress); the others send everything through the data centers. A research
network joins the data centers to its other members: at IAD for peering
among them only, at DAL as open, carrying Internet routes too. Tampa's
Internet circuit has no roles yet (TBD). IAD is in a co-location facility
whose cross-connects join its two halls. Circuits say what LLDP and CDP
show on our port, the provider's NTU or nothing, by provider. The data
center interconnect's E-Lines and the data centers' Internet circuits are
high priority; five resources gather what the enterprise depends on beyond
its own networks: the ways out at the TIC gateways, the research network's
peering, the cloud, the partner's VPN, and the branches' fabrics. Three
branch circuits run at rates below their port's speed. The data centers'
WAN routers give their host and DNS names. Four branches give
an address in place of coordinates, and a new one, Annex, gives neither.
Everything is fictional.
"""

import random
import zlib
from collections import Counter

from sunstone.mockgen import CITIES, labeled, with_groups
from sunstone.model import (
    Carried,
    Circuit,
    CircuitCarrier,
    CircuitService,
    Device,
    Edge,
    Endpoint,
    External,
    ExternalEnd,
    Fabric,
    FabricMember,
    Link,
    NamedNetwork,
    Neighbors,
    Resource,
    Role,
    Secured,
    SegmentIds,
    Site,
    Tenant,
    Topology,
    Transport,
    TransportEnd,
    TreeRole,
    Tunnel,
    TunnelEnd,
    TunnelPeer,
)

INTERNET = [
    "Northwind Fiber",
    "Bluebonnet Telecom",
    "Crestline Networks",
    "Harbor Transit",
]
MPLS_PROVIDER = "Mesa Carrier"
INET, MPLS = "INET", "Mesa MPLS"
ELAN, ETREE = "Mesa E-LAN", "Harbor E-Tree"
ELAN_SITES = ["FTW", "AUS", "SAT"]
ETREE_LEAVES = ["OKC", "TUL", "LIT", "MEM"]
MACSEC = "GCM-AES-XPN-256"
REN, REN_PROVIDER = "Prairie REN", "Prairie Research Network"
COLO = "Granite Colo"
# Providers whose NTU shows on our port over LLDP or CDP; the rest show nothing.
SHOWS_NTU = {"Northwind Fiber", "Harbor Transit", MPLS_PROVIDER, REN_PROVIDER}
# The local exchange carrier that hands Mesa's circuits off at the branches.
LEC = "Pecos Bell"
HUBS = ["DAL", "IAD"]
BLACK_VLAN, GREY_VLAN = 30, 200
# Each part's model: its PID, its name, and its platform (operating system family).
MODEL = {
    "wan": ("ASR1001-X", "ASR 1001-X", "cisco_ios"),
    "wsw": ("C9300X-24Y", "Catalyst 9300X", "cisco_ios"),
    "core": ("N9K-C9364C", "Nexus 9364C", "cisco_nxos"),
    "dist": ("C9500-48Y4C", "Catalyst 9500", "cisco_ios"),
    "acc": ("C9300-48P", "Catalyst 9300", "cisco_ios"),
    "blu": ("ISR4451-X", "ISR 4451-X", "cisco_ios"),
    "bl2": ("ISR4451-X", "ISR 4451-X", "cisco_ios"),
    "gry": ("ISR4431", "ISR 4431", "cisco_ios"),
    "gsw": ("C9200-24T", "Catalyst 9200", "cisco_ios"),
}
ROLE: dict[str, Role] = {
    "wan": "wan-edge",
    "wsw": "wan-edge",
    "core": "core",
    "dist": "distribution",
    "acc": "access",
    "blu": "wan-edge",
    "bl2": "wan-edge",
    "gry": "distribution",
    "gsw": "access",
}
# Branches by what they have: the transports their WAN routers use, and
# whether they are blue, blue2, or grey over black.
BOTH = ["AUS", "SAT", "ELP", "LIT", "MSY", "BHM", "MCO", "MIA"]
INET_ONLY = ["TUL", "BTR", "JAX"]
MPLS_ONLY = ["FTW"]
BLUE = ["ATL", "OKC", "CLT"]  # and HOU, built on its own
BLUE2 = ["MEM", "BNA"]
GREY_OVER_BLACK = ["RDU"]  # and TPA, built on its own
ALPHA = ["DAL", "HOU", "ATL", "OKC", "TPA"]
BRAVO = ["IAD", "ATL", "CLT", "MEM", "TPA"]


# Branches that give an address in place of coordinates, so the map shows
# the approximate positions Sunstone works out from one: by ZIP code, by city
# and state, by state alone, and from a whole street address (by its ZIP).
ADDRESSED: dict[str, dict[str, str]] = {
    "BTR": {"postal_code": "70802"},
    "MSY": {"city": "New Orleans", "state": "LA"},
    "LIT": {"state": "AR"},
    "TUL": {
        "address1": "1 Example Plaza",
        "city": "Tulsa",
        "state": "OK",
        "postal_code": "74103",
    },
}
# A branch just opened, whose address no one has entered: it needs a location.
NEW_BRANCH = Site(code="ANX", name="Annex", region="South", time_zone="America/Chicago")


def _site(code: str, name: str, region: str, lat: float, lon: float, zone: str) -> Site:
    """A site at the coordinates the city list gives, or at its address alone
    if ``ADDRESSED`` names it."""
    where = ADDRESSED.get(code) or {"latitude": lat, "longitude": lon}
    return Site.model_validate(
        {"code": code, "name": name, "region": region, "time_zone": zone} | where
    )


class _Layers:
    """Collects everything, handing out port names per device."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.sites = {city[0]: _site(*city) for city in CITIES[:22]}
        self.devices: list[Device] = []
        self.links: list[Link] = []
        self.tunnels: list[Tunnel] = []
        self.externals: list[External] = []
        self._ports: Counter[tuple[str, str]] = Counter()
        self._circuits: Counter[str] = Counter()

    def device(self, site: str, part: str, n: int = 1) -> str:
        """Add a device, named like ``hou-gry-01``."""
        name = f"{site.lower()}-{part}-{n:02d}"
        index = list(self.sites).index(site) + 1
        count = sum(d.site == site for d in self.devices) + 1
        pid, model_name, platform = MODEL[part]
        self.devices.append(
            Device(
                name=name,
                site=site,
                role=ROLE[part],
                pid=pid,
                model_name=model_name,
                platform=platform,
                mgmt_ip=f"10.{index}.0.{count}",
            )
        )
        return name

    def port(self, device: str, speed_mbps: int = 1_000) -> str:
        """The device's next free port of a speed."""
        slot = {1_000: "GigabitEthernet0/0/", 10_000: "TenGigabitEthernet0/1/"}
        if speed_mbps == 100_000:
            slot = {100_000: "HundredGigE1/0/"}
        self._ports[(device, slot[speed_mbps])] += 1
        return f"{slot[speed_mbps]}{self._ports[(device, slot[speed_mbps])] - 1}"

    def circuit(self, provider: str, lec: bool = False) -> Circuit:
        """A circuit from a provider, numbered like its others. Handed off by
        the local exchange carrier at our end, it lists the LEC with its own
        ID."""
        self._circuits[provider] += 1
        number = self.rng.randrange(100_000, 1_000_000)
        cid = f"{provider[:2].upper()}-{number}"
        carriers: list[CircuitCarrier] = []
        if lec:
            # The LEC's own number, made from the carrier's so the rest of
            # the sample's random numbers stay as they were.
            own = f"12/KXFU/{zlib.crc32(cid.encode()) % 900_000 + 100_000}"
            carriers.append(
                CircuitCarrier(
                    carrier=LEC,
                    role="local_exchange",
                    side="a",
                    carrier_circuit_id=own,
                )
            )
        return Circuit(carrier=provider, carrier_circuit_id=cid, carriers=carriers)

    def cable(
        self,
        a: str,
        b: str,
        speed_mbps: int = 1_000,
        carries: list[Carried] | None = None,
    ) -> tuple[str, str]:
        """Connect two devices on their next free ports."""
        pa, pb = self.port(a, speed_mbps), self.port(b, speed_mbps)
        self.links.append(
            Link(
                a=Endpoint(device=a, interface=pa),
                b=Endpoint(device=b, interface=pb),
                speed_mbps=speed_mbps,
                carries=carries or [],
            )
        )
        return pa, pb

    def into(
        self,
        device: str,
        transport: str,
        speed_mbps: int,
        provider: str,
        edges: list[Edge] | None,
    ) -> None:
        """A circuit from a device into a transport, with its roles at the
        edge (None: not given yet, TBD); it shows the provider's NTU if the
        provider leaves LLDP and CDP on, and else nothing."""
        vlan = BLACK_VLAN if device.split("-")[1] == "wsw" else None
        shown: Neighbors = "provider" if provider in SHOWS_NTU else "nothing"
        lec = provider == MPLS_PROVIDER and device.split("-")[0].upper() not in HUBS
        self.links.append(
            Link(
                a=Endpoint(device=device, interface=self.port(device)),
                b=TransportEnd(transport=transport),
                speed_mbps=speed_mbps,
                kind="wan",
                circuit=self.circuit(provider, lec=lec),
                carries=[Carried(network="black", vlan=vlan)] if vlan else [],
                edges=edges or [],
                neighbors=shown if edges is not None else None,
            )
        )

    def service(
        self,
        device: str,
        transport: str,
        provider: str,
        role: TreeRole | None = None,
        shown: list[Neighbors] | None = None,
    ) -> str:
        """A circuit for transit into a carrier's layer-2 service, on which
        our devices see each other; handed off by the local exchange
        carrier, it reaches the carrier over the LEC's E-Access. Returns its
        port."""
        port = self.port(device)
        lec = provider == MPLS_PROVIDER and device.split("-")[0].upper() not in HUBS
        circuit = self.circuit(provider, lec=lec)
        access: CircuitService | None = "e-access" if lec else None
        self.links.append(
            Link(
                a=Endpoint(device=device, interface=port),
                b=TransportEnd(transport=transport, role=role),
                speed_mbps=1_000,
                kind="wan",
                circuit=circuit.model_copy(update={"service": access}),
                carries=_carries("metro"),
                edges=["transit"],
                neighbors=shown or ["far-end"],
            )
        )
        return port

    def macsec(
        self,
        name: str,
        network: str,
        ends: tuple[tuple[str, str], tuple[str, str]],
        shown: Secured,
    ) -> None:
        """MACsec between two of our ports, carrying a network over metro,
        with LLDP and CDP inside it or alongside it."""
        a, b = ends
        self.tunnels.append(
            Tunnel(
                name=name,
                network=network,
                rides="metro",
                kind="macsec",
                technology=MACSEC,
                neighbors=shown,
                a=TunnelEnd(device=a[0], interface=a[1]),
                b=TunnelEnd(device=b[0], interface=b[1]),
            )
        )

    def internet(self, device: str, edges: list[Edge] | None) -> None:
        """An Internet circuit from a random provider."""
        self.into(
            device,
            INET,
            self.rng.choice([500, 1_000]),
            self.rng.choice(INTERNET),
            edges,
        )

    def mpls(self, device: str) -> None:
        """A circuit into the carrier's private WAN, for tunnels to other sites."""
        self.into(
            device,
            MPLS,
            self.rng.choice([100, 200, 500]),
            MPLS_PROVIDER,
            ["transit"],
        )

    def tunnel(
        self, name: str, network: str, rides: str, a: str, b: str, technology: str
    ) -> None:
        """A point-to-point tunnel between two devices' loopbacks."""
        number = {"blue": 10, "grey": 20, "dci": 30}[network]
        ends = [
            TunnelEnd(device=d, interface=f"Tunnel{number}{i}", source="Loopback0")
            for i, d in (
                (self._next_tunnel(a, number), a),
                (self._next_tunnel(b, number), b),
            )
        ]
        self.tunnels.append(
            Tunnel(
                name=name,
                network=network,
                rides=rides,
                technology=technology,
                a=ends[0],
                b=ends[1],
            )
        )

    def _next_tunnel(self, device: str, number: int) -> int:
        self._ports[(device, f"Tunnel{number}")] += 1
        return self._ports[(device, f"Tunnel{number}")]

    def encryptor(self, tenant: str, site: str, switch: str) -> None:
        """A tenant's encryptor, its outside port on a grey switch."""
        name = f"{tenant.lower()}-{site.lower()}-1"
        self.externals.append(
            External(
                name=name,
                kind="tenant",
                tenant=tenant,
                network=f"red-{tenant.lower()}",
                model_name="Inline encryptor",
            )
        )
        self.links.append(
            Link(
                a=Endpoint(device=switch, interface=self.port(switch)),
                b=ExternalEnd(external=name, interface="ciphertext"),
                speed_mbps=1_000,
                carries=[_grey()],
                # Inline encryptors do not run LLDP or CDP.
                neighbors="nothing",
            )
        )


def _grey(b: int | None = None) -> Carried:
    return Carried(
        network="grey",
        vlan=GREY_VLAN,
        b=SegmentIds(vlan=b) if b is not None else None,
    )


def _carries(network: str, vlan: int | None = None) -> list[Carried]:
    return [Carried(network=network, vlan=vlan)]


def _datacenter(g: _Layers, site: str) -> dict[str, str]:
    """A data center: WAN routers, core, distribution, access, and the
    outer, inner, and grey-switch tiers."""
    wans = [g.device(site, "wan", i) for i in (1, 2)]
    cores = [g.device(site, "core", i) for i in (1, 2)]
    for w in wans:
        for c in cores:
            g.cable(w, c, 10_000)
    g.cable(cores[0], cores[1], 100_000)
    dists = [g.device(site, "dist", i) for i in (1, 2)]
    for d in dists:
        for c in cores:
            g.cable(c, d, 10_000)
    for n in (1, 2, 3):
        acc = g.device(site, "acc", n)
        for d in dists:
            g.cable(d, acc)
    # Tunnels to the branches, the central way out, and the DMZ.
    for _ in range(2):
        g.internet(wans[0], ["transit", "egress", "ingress"])
    g.mpls(wans[1])
    blue = g.device(site, "blu")
    g.cable(wans[0], blue, carries=_carries("black"))
    grey = g.device(site, "gry")
    g.cable(blue, grey, carries=_carries("blue"))
    # The inner router also reaches black itself, for grey over black.
    g.cable(wans[0], grey, carries=_carries("black"))
    gsw = g.device(site, "gsw")
    g.cable(grey, gsw, carries=[_grey()])
    found = {"wan1": wans[0], "wan2": wans[1], "blu": blue, "gry": grey, "gsw": gsw}
    if site == "DAL":
        blue2 = g.device(site, "bl2")
        g.cable(wans[1], blue2, carries=_carries("black"))
        g.cable(blue2, grey, carries=_carries("blue2"))
        found["bl2"] = blue2
    return found


def _branch(g: _Layers, site: str, inet: bool, mpls: bool) -> dict[str, str]:
    """A branch's WAN routers and access switches."""
    wans = [g.device(site, "wan", i + 1) for i in range(int(inet) + int(mpls))]
    if inet:
        # Branches with both transports break out locally to the mail service.
        g.internet(wans[0], ["transit", "egress"] if site in BOTH else ["transit"])
    if mpls:
        g.mpls(wans[-1])
    for n in range(1, g.rng.randint(2, 4)):
        acc = g.device(site, "acc", n)
        for w in wans:
            g.cable(w, acc)
    found = {"inet": wans[0] if inet else "", "mpls": wans[-1] if mpls else ""}
    return found


def _secure(g: _Layers, site: str, outer: str, under: str) -> dict[str, str]:
    """An outer router on a WAN router, an inner one behind it, and a grey switch."""
    found = {}
    upstream = under
    if outer:
        found[outer] = g.device(site, outer)
        g.cable(under, found[outer], carries=_carries("black"))
        upstream = found[outer]
    found["gry"] = g.device(site, "gry")
    network = {"blu": "blue", "bl2": "blue2", "": "black"}[outer]
    g.cable(upstream, found["gry"], carries=_carries(network))
    found["gsw"] = g.device(site, "gsw")
    g.cable(found["gry"], found["gsw"], carries=[_grey()])
    return found


def _houston(g: _Layers) -> dict[str, str]:
    """Two WAN switches with four Internet circuits from three providers,
    and a blue router trunked to both."""
    switches = [g.device("HOU", "wsw", i) for i in (1, 2)]
    for sw, providers in zip(
        switches, [INTERNET[0:3:2], [INTERNET[0], INTERNET[3]]], strict=True
    ):
        for provider in providers:
            g.into(sw, INET, 1_000, provider, ["transit", "egress"])
    blue = g.device("HOU", "blu")
    for sw in switches:
        g.cable(sw, blue, carries=_carries("black", BLACK_VLAN))
    grey = g.device("HOU", "gry")
    g.cable(blue, grey, carries=_carries("blue"))
    gsw = g.device("HOU", "gsw")
    # The grey switch calls grey VLAN 400; the router, VLAN 200.
    g.cable(grey, gsw, carries=[_grey(b=400)])
    return {"blu": blue, "gry": grey, "gsw": gsw}


def _tampa(g: _Layers) -> dict[str, str]:
    """One switch carrying grey and black in VLANs 200 and 30, trunked to a
    router whose grey tunnel rides black directly."""
    sw = g.device("TPA", "wsw")
    gsw = g.device("TPA", "gsw")
    grey = g.device("TPA", "gry")
    # Gi0/0/0: access port in grey VLAN 200, to the grey switch.
    g.cable(sw, gsw, carries=[_grey()])
    # Gi0/0/1: access port in black VLAN 30, to the Internet circuit, whose
    # roles and what it shows are still to be documented.
    g.into(sw, INET, 1_000, INTERNET[1], None)
    # Gi0/0/2: trunk to the router with both.
    g.cable(sw, grey, carries=[_grey(), *_carries("black", BLACK_VLAN)])
    return {"gry": grey, "gsw": gsw}


def generate_layers(seed: int) -> Topology:
    """Generate the layered sample.

    Args:
        seed: Random seed; the same seed gives the same topology.

    Returns:
        The validated topology.

    Raises:
        None
    """
    g = _Layers(random.Random(seed))
    dc = {code: _datacenter(g, code) for code in ("DAL", "IAD")}
    # Two E-Lines between the data centers, bundled into one port channel,
    # each member with MACsec end to end; the carrier passes nothing of ours.
    elines = []
    for _ in range(2):
        circuit = g.circuit(MPLS_PROVIDER)
        ends = [
            Endpoint(
                device=dc[code]["wan2"],
                interface=g.port(dc[code]["wan2"], 100_000),
                lag="Port-channel1",
            )
            for code in ("DAL", "IAD")
        ]
        g.links.append(
            Link(
                a=ends[0],
                b=ends[1],
                speed_mbps=100_000,
                kind="wan",
                circuit=circuit.model_copy(
                    update={"service": "e-line", "technology": "VPWS"}
                ),
                carries=_carries("metro"),
                # The carrier passes nothing of ours, but LLDP and CDP run
                # inside the MACsec on each member.
                neighbors="far-end",
            )
        )
        elines.append(ends)
    branches: dict[str, dict[str, str]] = {}
    for code in BOTH + BLUE:
        branches[code] = _branch(g, code, inet=True, mpls=True)
    for code in INET_ONLY + GREY_OVER_BLACK:
        branches[code] = _branch(g, code, inet=True, mpls=False)
    for code in MPLS_ONLY + BLUE2:
        branches[code] = _branch(g, code, inet=False, mpls=True)
    secure = {"HOU": _houston(g), "TPA": _tampa(g)}
    for code in BLUE:
        secure[code] = _secure(g, code, "blu", branches[code]["inet"])
    for code in BLUE2:
        secure[code] = _secure(g, code, "bl2", branches[code]["mpls"])
    for code in GREY_OVER_BLACK:
        secure[code] = _secure(g, code, "", branches[code]["inet"])
    secure |= {code: dc[code] for code in ("DAL", "IAD")}

    # Point-to-point circuits, beside the transports: a licensed microwave
    # service, and a circuit with a local exchange carrier at each side.
    for a, b in (("DAL", "FTW"), ("AUS", "SAT")):
        near = dc["DAL"]["wan2"] if a == "DAL" else branches[a]["inet"]
        far = branches[b]["mpls"] or branches[b]["inet"]
        circuit = g.circuit(MPLS_PROVIDER)
        # AUS-SAT is an 802.1Q-in-Q E-Line, a port channel of one member so
        # far: Mesa's NTU answers LLDP, and CDP passes through to the far end.
        # Each side's local exchange carrier has its own ID for it.
        lag = "Port-channel10" if a == "AUS" else None
        if a == "AUS":
            circuit = circuit.model_copy(
                update={
                    "enterprise_circuit_id": "AUS-SAT-01",
                    "carriers": [
                        CircuitCarrier(
                            carrier=LEC,
                            role="local_exchange",
                            side="a",
                            carrier_circuit_id="12/KXFU/204411",
                        ),
                        CircuitCarrier(
                            carrier="Gulf Coast Bell",
                            role="local_exchange",
                            side="z",
                            carrier_circuit_id="31/KQGS/558120",
                        ),
                    ],
                    "service": "e-line",
                    "technology": "802.1Q-in-Q",
                }
            )
        g.links.append(
            Link(
                a=Endpoint(device=near, interface=g.port(near, 10_000), lag=lag),
                b=Endpoint(device=far, interface=g.port(far, 10_000), lag=lag),
                speed_mbps=10_000,
                kind="wan",
                circuit=circuit,
                medium="microwave" if a == "DAL" else None,
                neighbors=["provider", "far-end"] if a == "AUS" else [],
            )
        )
    # dci: between the data centers, on the routers that are DMVPN hubs.
    g.tunnel(
        "DCI-1", "dci", "black", dc["DAL"]["wan1"], dc["IAD"]["wan1"], "GRE+IPsec+MPLS"
    )
    # blue: each blue site to both data centers, and between them.
    blue_dual_stack = "IPsec+GRE, IPv4 and IPv6"
    g.tunnel(
        "BLUE-DAL-IAD",
        "blue",
        "black",
        dc["DAL"]["blu"],
        dc["IAD"]["blu"],
        blue_dual_stack,
    )
    for code in ["HOU", *BLUE]:
        for hub in ("DAL", "IAD"):
            g.tunnel(
                f"BLUE-{code}-{hub}",
                "blue",
                "black",
                secure[code]["blu"],
                dc[hub]["blu"],
                blue_dual_stack,
            )
    # grey: over blue where both ends have it, blue2 where that, else black.
    g.tunnel(
        "GREY-DAL-IAD", "grey", "blue", dc["DAL"]["gry"], dc["IAD"]["gry"], "GRE+IPsec"
    )
    for code in ["HOU", *BLUE]:
        for hub in ("DAL", "IAD"):
            g.tunnel(
                f"GREY-{code}-{hub}",
                "grey",
                "blue",
                secure[code]["gry"],
                dc[hub]["gry"],
                "GRE+IPsec",
            )
    for code in BLUE2:
        g.tunnel(
            f"GREY-{code}-DAL",
            "grey",
            "blue2",
            secure[code]["gry"],
            dc["DAL"]["gry"],
            "GRE+IPsec",
        )
    for code in ["TPA", *GREY_OVER_BLACK]:
        for hub in ("DAL", "IAD"):
            g.tunnel(
                f"GREY-{code}-{hub}",
                "grey",
                "black",
                secure[code]["gry"],
                dc[hub]["gry"],
                "GRE+IPsec",
            )
    # partners: Acme runs its own end.
    g.tunnels.append(
        Tunnel(
            name="Acme VPN",
            network="partners",
            rides="black",
            technology="IPsec",
            a=TunnelEnd(
                device=dc["DAL"]["wan1"], interface="Tunnel50", source="Loopback0"
            ),
            b=TunnelPeer(external="Acme Logistics", peer="198.51.100.7"),
        )
    )

    inet_spokes = [
        branches[c]["inet"] for c in BOTH + BLUE + INET_ONLY + GREY_OVER_BLACK
    ]
    mpls_spokes = [branches[c]["mpls"] for c in BOTH + BLUE + MPLS_ONLY + BLUE2]
    fabrics = [
        _fabric(
            "DMVPN-INET",
            "corp",
            "hub-spoke-dynamic",
            "DMVPN phase 3",
            [dc[s]["wan1"] for s in ("DAL", "IAD")],
            inet_spokes,
            100,
        ),
        _fabric(
            "DMVPN-MPLS",
            "corp",
            "hub-spoke",
            "DMVPN phase 2",
            [dc[s]["wan2"] for s in ("DAL", "IAD")],
            mpls_spokes,
            200,
        ),
        _fabric(
            "BLUE2",
            "blue2",
            "hub-spoke",
            "FlexVPN",
            [dc["DAL"]["bl2"]],
            [secure[c]["bl2"] for c in BLUE2],
            300,
        ),
    ]

    # A cloud reached over the Internet and by a direct interconnect, and a
    # mail application reached over the Internet only.
    iad_wan2 = dc["IAD"]["wan2"]
    g.links.append(
        Link(
            a=Endpoint(device=iad_wan2, interface=g.port(iad_wan2, 10_000)),
            b=ExternalEnd(external="Nimbus Cloud"),
            speed_mbps=10_000,
            kind="wan",
            circuit=g.circuit("Nimbus Cloud"),
            carries=_carries("corp"),
            # A cloud region joined directly, its edge router seen on our port.
            edges=["interconnect"],
            neighbors="far-end",
        )
    )
    g.externals += [
        External(
            name="Nimbus Cloud",
            kind="application",
            reached_over=[INET],
            description="Cloud provider",
        ),
        External(
            name="Stratus Mail",
            kind="application",
            reached_over=[INET],
            description="Email and calendars",
        ),
        External(
            name="Acme Logistics",
            kind="partner",
            description="Freight partner; runs its own VPN gateway",
        ),
    ]
    for tenant, sites in (("Alpha", ALPHA), ("Bravo", BRAVO)):
        for code in sites:
            g.encryptor(tenant, code, secure[code]["gsw"])

    # The research network, at each data center's Internet router.
    research: list[tuple[str, list[Edge]]] = [("IAD", ["peering"]), ("DAL", ["open"])]
    for code, edges in research:
        router = dc[code]["wan1"]
        g.links.append(
            Link(
                a=Endpoint(device=router, interface=g.port(router, 10_000)),
                b=TransportEnd(transport=REN),
                speed_mbps=10_000,
                kind="wan",
                circuit=g.circuit(REN_PROVIDER),
                edges=edges,
                neighbors="provider",
            )
        )

    # Carrier Ethernet, added last so the rest of the sample stays as it was.
    for i, (here, there) in enumerate(elines, 1):
        g.macsec(
            f"DCI-MACSEC-{i}",
            "dci",
            ((here.device, here.interface), (there.device, there.interface)),
            "inside",
        )
    # The E-LAN: MACsec from Dallas to each, and between Austin and San Antonio.
    # Mesa's NTU answers LLDP, and the routers' LLDP and CDP run in clear.
    clear: list[Neighbors] = ["provider", "far-end"]
    dal = dc["DAL"]["wan2"]
    elan = {"DAL": (dal, g.service(dal, ELAN, MPLS_PROVIDER, shown=clear))}
    for code in ELAN_SITES:
        router = branches[code]["mpls"]
        elan[code] = (router, g.service(router, ELAN, MPLS_PROVIDER, shown=clear))
    for a, b in (("DAL", "FTW"), ("DAL", "AUS"), ("DAL", "SAT"), ("AUS", "SAT")):
        g.macsec(f"MACSEC-{a}-{b}", "corp", (elan[a], elan[b]), "alongside")
    # The E-Tree: the data centers its roots, four branches its leaves.
    for code in HUBS:
        g.service(dc[code]["wan2"], ETREE, INTERNET[3], role="root")
    for code in ETREE_LEAVES:
        g.service(branches[code]["mpls"] or branches[code]["inet"], ETREE, INTERNET[3])
    # The new branch: one router on the Internet, with no tunnels yet. Its
    # carrier's NTU shows, so discovery's choices elsewhere stay as they were.
    g.sites[NEW_BRANCH.code] = NEW_BRANCH
    g.into(g.device(NEW_BRANCH.code, "wan"), INET, 500, INTERNET[3], ["transit"])

    # The data centers' WAN routers give the host and DNS names they are
    # configured with; discovery knows a neighbor by either.
    devices = [
        d.model_copy(
            update={
                "hostname": d.name.upper(),
                "fqdn": f"{d.name}.{d.site.lower()}.example.net",
            }
        )
        if d.site in HUBS and "-wan-" in d.name
        else d
        for d in g.devices
    ]
    topology = Topology(
        sites=list(g.sites.values()),
        devices=devices,
        links=g.links,
        networks=[
            NamedNetwork(
                name="black", boundary="outside", description="Circuits and transports"
            ),
            NamedNetwork(
                name="corp", anchors=HUBS, description="Offices and data centers"
            ),
            NamedNetwork(
                name="dci", anchors=HUBS, description="Data center interconnect"
            ),
            NamedNetwork(
                name="blue", anchors=HUBS, description="Outer encryption, first fabric"
            ),
            NamedNetwork(
                name="blue2",
                anchors=["DAL"],
                description="Outer encryption where blue does not reach",
            ),
            NamedNetwork(
                name="grey",
                anchors=HUBS,
                # Its own regions, rather than the sites'.
                regions={
                    "grey-west": ["DAL", "HOU", "OKC", "TPA"],
                    "grey-east": ["IAD", "ATL", "CLT", "MEM", "BNA", "RDU"],
                },
                description="Inner encryption, second fabric",
            ),
            NamedNetwork(
                name="red-alpha",
                tenant="Alpha",
                rides=["grey"],
                description="Alpha's own network",
            ),
            NamedNetwork(
                name="red-bravo",
                tenant="Bravo",
                rides=["grey"],
                description="Bravo's own network",
            ),
            NamedNetwork(name="partners", description="Tunnels to partners"),
            NamedNetwork(
                name="metro",
                boundary="outside",
                anchors=HUBS,
                description="Carrier Ethernet: E-Line, E-LAN, and E-Tree",
            ),
        ],
        transports=[
            Transport(
                name=INET, kind="internet", network="black", description="The Internet"
            ),
            Transport(
                name=MPLS,
                kind="private-wan",
                network="black",
                carrier=MPLS_PROVIDER,
                description="Carrier MPLS VPN",
            ),
            Transport(
                name=REN,
                kind="research",
                network="black",
                carrier=REN_PROVIDER,
                description="Research and education network",
            ),
            Transport(
                name=ELAN,
                kind="private-wan",
                network="metro",
                carrier=MPLS_PROVIDER,
                service="e-lan",
                technology="VPLS",
                description="Metro Ethernet across North and Central Texas",
            ),
            Transport(
                name=ETREE,
                kind="private-wan",
                network="metro",
                carrier=INTERNET[3],
                service="e-tree",
                technology="MPLS EVPN",
                description="Rooted at the data centers",
            ),
        ],
        externals=g.externals,
        tenants=[
            Tenant(name="Alpha", description="Tenant with its own encryptors"),
            Tenant(name="Bravo", description="Tenant with its own encryptors"),
        ],
        tunnels=g.tunnels,
        fabrics=fabrics,
    )
    return _with_resources(
        _rated(labeled(_cross_connected(with_groups(topology), "IAD")))
    )


# The data center interconnect, and the ways out at the TIC gateways,
# support mission essential functions.
HIGH = (
    "DAL-IAD-01",
    "DAL-IAD-02",
    "DAL-INET-01",
    "DAL-INET-02",
    "IAD-INET-01",
    "IAD-INET-02",
)


def _with_resources(topology: Topology) -> Topology:
    """Rate the circuits mission essential functions rely on high, and
    gather what the enterprise depends on beyond its own networks into
    resources, once every link has its CID."""
    links = [
        link.model_copy(update={"priority": "high"})
        if link.circuit and link.circuit.enterprise_circuit_id in HIGH
        else link
        for link in topology.links
    ]
    resources = [
        Resource(
            name="Global Access",
            description="Ways out to the world at the TIC gateways",
            tags=["tic"],
            circuits=[
                "DAL-INET-01",
                "DAL-INET-02",
                "DAL-REN-01",
                "IAD-INET-01",
                "IAD-INET-02",
            ],
        ),
        Resource(
            name="Research Peering",
            description="Prairie REN's community, at IAD",
            circuits=["IAD-REN-01"],
        ),
        Resource(
            name="Nimbus Cloud access",
            description="Directly at IAD, and over the Internet",
            circuits=["IAD-NIMBUS-01"],
            resources=["Global Access"],
        ),
        Resource(
            name="Acme Logistics",
            description="The freight partner's VPN",
            tunnels=["Acme VPN"],
        ),
        Resource(
            name="Branch VPN",
            description="Corp's fabrics to the branches",
            fabrics=["DMVPN-INET", "DMVPN-MPLS"],
        ),
    ]
    return topology.model_copy(update={"links": links, "resources": resources})


# Circuits held to rates below their port's speed: each one's type, then
# its rate toward the A side (down) and away from it (up), in Mb/s.
RATED = {
    "JAX-INET-01": ("internet", 500, 100),
    "MIA-INET-01": ("internet", 300, 300),
    "MCO-MPLS-01": ("mpls", 200, 200),
}


def _rated(topology: Topology) -> Topology:
    """Give the circuits ``RATED`` names their type and rates, once every
    link has its CID; the port's speed is the link's."""
    links = []
    for link in topology.links:
        circuit = link.circuit
        if circuit and (rated := RATED.get(circuit.enterprise_circuit_id or "")):
            kind, down, up = rated
            circuit = circuit.model_copy(
                update={
                    "circuit_type": kind,
                    "port_mbps": link.speed_mbps,
                    "down_mbps": down,
                    "up_mbps": up,
                }
            )
            link = link.model_copy(update={"circuit": circuit})
        links.append(link)
    return topology.model_copy(update={"links": links})


def _cross_connected(topology: Topology, code: str) -> Topology:
    """Make the links between a site's halls the co-location provider's
    cross-connects, each with the provider's order number."""
    hall = {d.name: d.location for d in topology.devices if d.site == code}
    links = []
    n = 0
    for ln in topology.links:
        b = ln.b
        if (
            isinstance(b, Endpoint)
            and ln.a.device in hall
            and b.device in hall
            and hall[ln.a.device] != hall[b.device]
        ):
            n += 1
            order = f"XC-{40_000 + n * 17}"
            ln = ln.model_copy(
                update={
                    "circuit": Circuit(
                        carrier=COLO, carrier_circuit_id=order, type="cross-connect"
                    )
                }
            )
        links.append(ln)
    return topology.model_copy(update={"links": links})


def _fabric(
    name: str,
    network: str,
    shape: str,
    technology: str,
    hubs: list[str],
    spokes: list[str],
    number: int,
) -> Fabric:
    """A hub-and-spoke fabric on each member's Tunnel interface of a number."""
    members = [
        FabricMember(
            device=d, interface=f"Tunnel{number}", role=role, source="Loopback0"
        )
        for role, devices in (("hub", hubs), ("spoke", spokes))
        for d in devices
    ]
    return Fabric.model_validate(
        {
            "name": name,
            "network": network,
            "rides": "black",
            "shape": shape,
            "technology": technology,
            "members": members,
        }
    )
