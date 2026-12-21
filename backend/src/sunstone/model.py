"""Topology data model: sites, devices, and interface-to-interface links, and
the named networks, tunnels, and fabrics layered over them.

Each link end is a device name plus an interface name. NetBox cables, LLDP/CDP
neighbor tables, and NMS exports all reduce to that shape, and it is the key
that other tools' interface references (vakr's, for one) will be matched on.
A link's B end can instead be a transport (the Internet, a carrier's private
WAN) or an external node beyond what Sunstone manages; its A end is always
one of the network's own devices.

Each connection also says what carries it and what it is for. ``medium`` is
what carries the bits at our port (fiber, copper, radio). A link with a
``circuit`` crosses a carrier's path: its service, or its cable such as a
co-location cross-connect; one without is our own cable, fiber, or radio.
``edges`` are its roles at the edge of the enterprise (access, transit,
interconnect, ingress, egress, peering, open), set by routing policy at each
site and so documented, never worked out from the transport; Sunstone
implies them only where the far end leaves no doubt (``link_roles``).
``neighbors`` says what LLDP and CDP should show on our port. Connections
carry the IDs operations staff quote, each one value: our own cable's
(``cable_id``); a port channel's, tunnel's, or fabric's own
(``enterprise_id``); and in a circuit, the enterprise's and the carriers'.
Sites, devices, and circuits take the field names hirdir and vakr use.

A named network is a slice of the whole: the links that carry it, the
tunnels and fabrics in it, and the transports whose circuits are in it.
Tunnels and fabrics each say which network they ride, so networks stack.
Names follow NetBox and Nautobot where they have the object: tenants,
provider networks (transports here), and tunnels with hub, spoke, and peer
terminations.
"""

from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from datetime import datetime
from decimal import Decimal
from functools import cached_property
from typing import Annotated, Any, Literal, NamedTuple, Self, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from sunstone.ports import name_key
from sunstone.zones import TimeZone

Role = Literal["wan-edge", "core", "distribution", "access"]
LinkKind = Literal["lan", "wan"]
Boundary = Literal["inside", "outside"]
TransportKind = Literal["internet", "private-wan", "research"]
ExternalKind = Literal["application", "partner", "tenant"]
Medium = Literal[
    "fiber", "copper", "twinax", "radio", "microwave", "cellular", "satellite"
]
CircuitType = Literal["carrier", "cross-connect"]
Edge = Literal[
    "access", "transit", "interconnect", "ingress", "egress", "peering", "open"
]
EDGES: tuple[Edge, ...] = get_args(Edge)
Priority = Literal["ignored", "low", "medium", "high"]
"""How far a cable's or circuit's outage climbs, and how urgent its problems
are. ``ignored``: it counts toward no status and raises no problem, as an
access port users come and go on. ``low``: down, it degrades its location
and site, never more. ``medium``: it climbs as far as the status rules take
it. ``high``: it climbs too, and its problems come first."""
PRIORITIES: tuple[Priority, ...] = get_args(Priority)
PriorityRole = Literal[
    "access",
    "transit",
    "interconnect",
    "ingress",
    "egress",
    "peering",
    "open",
    "internal",
    "tbd",
]
"""What a default priority is for: a role at the edge, a link between two of
our devices with none (``internal``), or one whose roles are to be
documented (``tbd``)."""
DEFAULT_PRIORITIES: dict[PriorityRole, Priority] = {
    # Someone downstream answers for these: a tenant, a partner, a carrier.
    "access": "low",
    "interconnect": "low",
    # The enterprise answers for the rest.
    "transit": "medium",
    "ingress": "medium",
    "egress": "medium",
    "peering": "medium",
    "open": "medium",
    "internal": "medium",
    "tbd": "medium",
}
Neighbors = Literal["far-end", "provider", "nothing"]
"""What LLDP and CDP show on our port: the device at the far end (ours or
someone else's; across a layer-2 transport, our devices on the same
service), the provider's own equipment (an NTU or PE), or nothing."""
Service = Literal["e-lan", "e-tree"]
"""A layer-2 transport's service: many to many (E-LAN: VPLS, EVPN), or one
to many (E-Tree: EVPN with root and leaf policies)."""
CircuitService = Literal["e-line", "e-access"]
"""A point-to-point layer-2 circuit's service: E-Line (VPWS, a pseudowire),
or E-Access (from a UNI to another operator's NNI)."""
TreeRole = Literal["root", "leaf"]
Secured = Literal["inside", "alongside", "none"]
"""How LLDP and CDP relate to a MACsec connection: they run ``inside`` it,
so its far end seen proves the encryption works; ``alongside`` it, in clear,
so its far end seen proves only the circuit; or they do not reach its far
end at all (``none``)."""
TunnelKind = Literal["ip", "macsec"]
"""``ip``: packets in packets (GRE, IPsec, WireGuard), on a tunnel interface
of its own. ``macsec``: frames encrypted on the physical port itself."""
FabricShape = Literal["hub-spoke", "hub-spoke-dynamic", "full-mesh", "group"]
MemberRole = Literal["hub", "spoke", "peer"]
PositionSource = Literal["coordinates", "postal_code", "city", "state"]
Side = Literal["a", "z"]
CarrierRole = Literal["local_exchange", "cross_connect", "last_mile", "other"]
"""Another carrier's part in a circuit, in netops-contract's words."""
Term = Literal[
    "network",
    "transport",
    "external",
    "application",
    "partner",
    "tenant",
    "tunnel",
    "fabric",
]


class _Record(BaseModel):
    # Unknown keys are rejected so a typo in a hand-edited file is an error,
    # not a silently missing value.
    model_config = ConfigDict(extra="forbid", frozen=True)


HID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
Hid = Annotated[str, Field(pattern=HID_PATTERN)]
"""A record's key in hirdir, its HID: a UUIDv7 in lower case (netops-contract's
``Hid``)."""


class _Keyed(_Record):
    """A record hirdir may hold (SI-01)."""

    hid: Hid | None = None
    """Its HID in hirdir; where it has one, it is the record's key
    (``record_key``)."""


class SitePosition(_Record):
    """Where a site goes on the map, and what that comes from."""

    latitude: float
    longitude: float
    source: PositionSource
    """``coordinates``: the site's own. Otherwise approximate, from its
    address: its ZIP code, its city and state, or its state alone."""
    detail: str | None
    """What it comes from, such as ``75201``, ``Austin, TX``, or ``TX``;
    None for the site's own coordinates."""


class Site(_Keyed):
    """A physical location: its address, and its map coordinates if known."""

    code: str
    name: str
    region: str | None = None
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    """Given with ``latitude``, or not at all."""
    address1: str | None = None
    address2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None
    """Blank, or a name for the US, for a US address."""
    time_zone: TimeZone | None = None
    """Its own zone, an IANA name, for its local time; information only, as
    every time is shown in the master zone."""

    @model_validator(mode="after")
    def _both_or_neither(self) -> Self:
        """Refuse a latitude without a longitude, or a longitude without one.

        Returns:
            The site, unchanged.

        Raises:
            ValueError: If it gives one coordinate and not the other.
        """
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("give both latitude and longitude, or neither")
        return self

    # Not cached: a copy made with new coordinates must not keep the old.
    @computed_field
    @property
    def position(self) -> SitePosition | None:
        """Where the site goes on the map.

        Returns:
            Its own coordinates, else an approximate position from its
            address; None when nothing gives one: it needs a location.
        """
        # places reads this module's types, so it is imported when first used.
        from sunstone import places

        return places.position(self)


class Region(_Keyed):
    """A region sites are in, inside another region or at the top."""

    name: str
    parent: str | None = None


class Location(_Keyed):
    """A part of a site, such as a building, floor, or data hall, inside
    another location of the site or at the top (a location, in NetBox)."""

    site: str
    name: str
    parent: str | None = None


class Device(_Keyed):
    """A network device at one site."""

    name: str
    hostname: str | None = None
    """Its configured host name, without a domain."""
    fqdn: str | None = None
    """Its fully qualified DNS name."""
    site: str
    site_hid: Hid | None = None
    """Its site's HID in hirdir: the same as that site's ``hid``."""
    replaces: list[Hid] = []
    """The HIDs of the hardware it took the place of (D-03): what was saved
    under them moves to its own."""
    role: Role
    pid: str | None = None
    """The maker's product ID for its model, such as ``C9300-48P``."""
    model_name: str | None = None
    """Its model's name for people, such as ``Catalyst 9300``."""
    platform: str | None = None
    """Its operating system family, such as ``cisco_ios``."""
    mgmt_ip: str | None = None
    location: str | None = None
    """The location at its site it is in, if the site has locations."""
    priority: Priority | None = None
    """The priority of its cables and circuits that have none of their own;
    ``high`` puts its own problems first too, and ``ignored`` keeps its own
    going down out of status and problems (what it cuts off still counts)."""
    ping_only: bool | None = None
    """True: watched by ping alone, with no SNMP polling (hirdir's ``ping``);
    its ports give no readings, and that is no fault."""


class Endpoint(_Record):
    """One end of a link: a device's interface, optionally a LAG member."""

    device: str
    interface: str
    lag: str | None = None


class TransportEnd(_Record):
    """The far end of a circuit into a transport."""

    transport: str
    role: TreeRole | None = None
    """Into an E-Tree: a root, or a leaf (the default), which reaches only
    the roots."""


class ExternalEnd(_Record):
    """The far end of a link to something someone else runs."""

    external: str
    interface: str | None = None
    """Its port, if known."""


def _two_decimals(value: float) -> float:
    """Refuse a rate with more than two decimals, as it is written.

    The shortest text of the number is what was written; binary arithmetic
    would refuse rates such as 4.35 (netops-contract D-18).

    Args:
        value: A rate in Mb/s.

    Returns:
        The rate, unchanged.

    Raises:
        ValueError: If it has a third decimal.
    """
    # The exponent, not rounding: rounding a rate of 1e26 or more needs more
    # digits than the decimal context gives, and raises.
    exponent = Decimal(repr(value)).as_tuple().exponent
    assert isinstance(exponent, int)  # Only a finite rate gets here.
    if exponent < -2:
        raise ValueError("give a rate with at most two decimals")
    return value


Mbps = Annotated[float, Field(ge=0, allow_inf_nan=False), AfterValidator(_two_decimals)]
"""A rate in megabits per second, up to two decimals: 1.54 for a T1."""


class CircuitCarrier(_Record):
    """A carrier on a circuit besides the primary one, with its own ID for it."""

    carrier: str
    carrier_hid: Hid | None = None
    """The carrier's HID in hirdir."""
    role: CarrierRole | None = None
    """Its part in the circuit, such as ``local_exchange``."""
    side: Side | None = None
    """The side its ID belongs to; None for the whole circuit."""
    carrier_circuit_id: str | None = None
    """Its ID for the circuit, as it writes it."""


class Circuit(_Record):
    """What a carrier supplies for a connection: a communications service,
    or its cable, such as a co-location cross-connect. Its fields are the
    ones hirdir and vakr use."""

    carrier: str
    """The primary carrier."""
    circuit_hid: Hid | None = None
    """The circuit's HID in hirdir."""
    carrier_hid: Hid | None = None
    """The primary carrier's HID in hirdir."""
    carrier_circuit_id: str | None = None
    """The primary carrier's ID for it, as the carrier writes it."""
    enterprise_circuit_id: str | None = None
    """The enterprise's own ID for it: one value for the whole circuit."""
    circuit_type: str | None = None
    """A type from hirdir's list, such as ``internet`` or ``mpls``."""
    carriers: list[CircuitCarrier] = []
    """The other carriers, such as a local exchange carrier at each side."""
    port_mbps: Mbps | None = None
    """The speed of the port it is delivered on."""
    down_mbps: Mbps | None = None
    """The rate it is held to into the port it lands on, at each end; None for
    the port's speed (netops-contract D-19)."""
    up_mbps: Mbps | None = None
    """The rate it is held to out of that port, at each end; None for the
    port's speed."""
    type: CircuitType = "carrier"
    """``carrier``: a communications service, whose path the carrier runs.
    ``cross-connect``: the carrier's cable, as between co-location cages."""
    service: CircuitService | None = None
    """For a point-to-point layer-2 circuit, its service; into a transport,
    the transport's service is the circuit's."""
    technology: str | None = None
    """A label, such as ``VPWS``, ``pseudowire``, or ``802.1Q-in-Q``."""


class SegmentIds(_Record):
    """What one end calls a network: its VLAN, VXLAN VNI, MPLS label, or VRF."""

    vlan: int | None = Field(None, ge=1, le=4094)
    vni: int | None = Field(None, ge=1, le=16_777_215)
    label: int | None = Field(None, ge=16, le=1_048_575)
    vrf: str | None = None


class Carried(_Record):
    """A network a link carries.

    Its numbers are the same at both ends unless ``a`` or ``b`` gives an end
    its own: VLAN 30 at one end can be VLAN 400 at the other.
    """

    network: str
    vlan: int | None = Field(None, ge=1, le=4094)
    vni: int | None = Field(None, ge=1, le=16_777_215)
    label: int | None = Field(None, ge=16, le=1_048_575)
    vrf: str | None = None
    a: SegmentIds | None = None
    b: SegmentIds | None = None


class Link(_Record):
    """A physical connection between two interfaces, or from an interface
    into a transport or to an external node."""

    a: Endpoint
    b: Endpoint | TransportEnd | ExternalEnd
    speed_mbps: int = Field(gt=0)
    kind: LinkKind = "lan"
    circuit: Circuit | None = None
    carries: list[Carried] = []
    """The named networks it carries; a circuit into a transport carries the
    transport's network whether or not it says so."""
    medium: Medium | None = None
    """What carries the bits at our port."""
    cable_id: str | None = None
    """Our own cable's ID."""
    edges: list[Edge] = []
    """Its roles at the edge of the enterprise, as routing policy sets them;
    without any, ``link_roles`` implies them where the far end leaves no doubt."""
    neighbors: list[Neighbors] = []
    """What LLDP and CDP show on our port, one or more (the provider's NTU
    over LLDP while CDP passes through to the far end); without it, the far
    end between two of our devices, and not said otherwise."""
    priority: Priority | None = None
    """Its own priority; without one, its devices' or its far end's, else
    the default for its roles (``link_priority``)."""

    @field_validator("neighbors", mode="before")
    @classmethod
    def _one_or_more(cls, value: Any) -> Any:
        """Read a single value as a list of one, and none as not said.

        Args:
            value: What was written.

        Returns:
            A list, or the value as it was for validation to judge.
        """
        if value is None:
            return []
        return [value] if isinstance(value, str) else value

    # Worked out once: links are frozen, and ids are looked up all the time.
    @computed_field
    @cached_property
    def id(self) -> str:
        """Stable identifier that does not depend on which end is listed first.

        Returns:
            ``link_id`` by the ends' names; a topology gives each of its
            links the id by its devices' and transports' keys.
        """
        return link_id(self, {}, {})


def end_key(end: TransportEnd | ExternalEnd) -> str:
    """The node a link's far end is, when it is not one of our devices.

    Args:
        end: A link's far end.

    Returns:
        ``transport:NAME``, or ``external:NAME`` with ``:interface`` after
        it when its port is known.
    """
    if isinstance(end, TransportEnd):
        return f"transport:{end.transport}"
    port = f":{end.interface}" if end.interface else ""
    return f"external:{end.external}{port}"


def device_ends(link: Link) -> list[Endpoint]:
    """The ends of a link that are the network's own devices.

    Args:
        link: A link.

    Returns:
        Both ends, or only the A end for a link into a transport or to an
        external node.
    """
    return [link.a, link.b] if isinstance(link.b, Endpoint) else [link.a]


class Tenant(_Record):
    """An organization a network or node belongs to, as NetBox has them."""

    name: str
    description: str | None = None


class NamedNetwork(_Record):
    """A named slice of the network: black, blue, grey, a tenant's."""

    name: str
    boundary: Boundary = "inside"
    """Outside for networks that cross what others run, such as circuits
    and transports; traffic in a tunnel is inside."""
    tenant: str | None = None
    rides: list[str] = []
    """Networks it rides that are not said by tunnels or fabrics of its own,
    as for a tenant's network over one of ours."""
    anchors: list[str] = []
    """Sites it is reached from, such as its hubs; without any, its sites
    with core devices, or else the largest group of its sites that reach
    each other."""
    regions: dict[str, list[str]] = {}
    """Its own regions, each with its sites, when they are not the sites'
    own regions."""
    description: str | None = None
    tags: list[str] = []


class Transport(_Keyed):
    """A shared network someone else runs that circuits connect into: the
    Internet, or a carrier's private WAN (a provider network, in NetBox)."""

    name: str
    kind: TransportKind
    network: str | None = None
    """The named network its circuits are in."""
    carrier: str | None = None
    """The carrier that runs it; none for one no single carrier runs, such
    as the Internet."""
    service: Service | None = None
    """A layer-2 service, E-LAN or E-Tree; without one, it is routed."""
    technology: str | None = None
    """A label, such as ``VPLS``, ``MPLS EVPN``, or ``VXLAN EVPN``."""
    description: str | None = None
    tags: list[str] = []


class External(_Record):
    """A node beyond what Sunstone manages: an application someone else
    provides (a cloud, a SaaS), a partner's device, or a tenant's."""

    name: str
    kind: ExternalKind
    tenant: str | None = None
    network: str | None = None
    """The named network it is part of, such as a tenant's network."""
    reached_over: list[str] = []
    """Transports it is reached across, as a cloud is over the Internet."""
    pid: str | None = None
    """The maker's product ID for its model."""
    model_name: str | None = None
    """Its model's name for people, such as ``Inline encryptor``."""
    platform: str | None = None
    """Its operating system family."""
    description: str | None = None
    tags: list[str] = []
    priority: Priority | None = None
    """The priority of the cables and circuits to it that have none of
    their own."""


class TunnelEnd(_Record):
    """One of the network's own ends of a tunnel."""

    device: str
    interface: str
    """Its tunnel interface; for MACsec, the physical port it is on."""
    source: str | None = None
    """The interface its packets leave from, physical or a loopback; none
    for MACsec."""


class TunnelPeer(_Record):
    """A tunnel's far end that someone else runs: known by name, and its
    address if known."""

    external: str
    peer: str | None = None


class Tunnel(_Record):
    """A point-to-point tunnel: a link in one network that rides another.

    MACsec (``kind: macsec``) is a connection of its own too, though it is
    configured on the physical port: its ends are the ports of the link it
    rides, or of two circuits into one layer-2 transport, and it is up
    while they are. What the port shows is its link's to say (``neighbors``
    on the link); the MACsec connection says only how LLDP and CDP relate
    to it.
    """

    name: str
    network: str
    rides: str
    kind: TunnelKind = "ip"
    technology: str | None = None
    """A label, such as ``GRE+IPsec``, ``WireGuard``, or ``GCM-AES-XPN-256``."""
    neighbors: Secured | None = None
    """For MACsec, how LLDP and CDP relate to it; not said, discovery cannot
    vouch for it."""
    a: TunnelEnd
    b: TunnelEnd | TunnelPeer
    tags: list[str] = []
    enterprise_id: str | None = None
    """Its own ID, the enterprise's."""
    circuit: Circuit | None = None
    """The carrier whose service it is, and the circuit's IDs, if any."""
    edges: list[Edge] = []


class FabricMember(_Record):
    """A device's tunnel interface in a fabric."""

    device: str
    interface: str
    role: MemberRole
    source: str | None = None


class Fabric(_Record):
    """Tunnels of one network made from members rather than listed: a DMVPN
    cloud, FlexVPN, AutoVPN, SD-WAN, or a GETVPN group."""

    name: str
    network: str
    rides: str
    shape: FabricShape
    """``hub-spoke``: each spoke to each hub. ``hub-spoke-dynamic``: the same,
    and spokes build tunnels to each other on demand. ``full-mesh``: every
    pair. ``group``: no tunnels; members reach each other directly."""
    technology: str | None = None
    members: list[FabricMember]
    tags: list[str] = []
    enterprise_id: str | None = None
    """Its own ID, the enterprise's."""
    circuit: Circuit | None = None
    """The carrier whose service it is, and the circuit's IDs, if any."""
    edges: list[Edge] = []


class LagEnd(_Record):
    """A port channel on one of the network's devices."""

    device: str
    interface: str
    """The channel's own interface, such as ``Port-channel10``."""


class Lag(_Record):
    """A link aggregation between two of the network's devices: one or more
    member links, each with its own cable or circuit IDs, bundled into one
    channel with an ID of its own. Members name it with ``lag`` on their
    ends."""

    a: LagEnd
    b: LagEnd
    enterprise_id: str | None = None
    """The channel's own ID, the enterprise's."""
    circuit: Circuit | None = None
    """The carrier whose bundle it is, and the circuit's IDs, if any."""

    @computed_field
    @cached_property
    def id(self) -> str:
        """Stable identifier that does not depend on which end is listed first.

        Returns:
            ``link_id`` by the ends' names; a topology gives each of its
            port channels the id by its devices' keys.
        """
        return link_id(self, {}, {})


def record_key(record: Region | Site | Location | Device | Transport) -> str:
    """A record's key for saved state, problem ids, and link ids (SI-01).

    Args:
        record: A region, site, location, device, or transport.

    Returns:
        Its ``hid`` where it has one, else its ``record_name``.
    """
    return record.hid or record_name(type(record).__name__.lower(), vars(record))


def record_name(kind: str, fields: Mapping[str, Any]) -> str:
    """The key a record had before it had an HID, as saved state wrote it.

    Args:
        kind: The record's kind, such as ``site`` or ``device``.
        fields: Its fields: a record's, or a mapping read from YAML.

    Returns:
        A site's code, a location's site code and name as ``SITE/NAME``, or
        anything else's name.
    """
    if kind == "site":
        return str(fields.get("code") or "")
    if kind == "location":
        return f"{fields.get('site')}/{fields.get('name')}"
    return str(fields.get("name") or "")


def link_id(
    link: Link | Lag, devices: Mapping[str, str], transports: Mapping[str, str]
) -> str:
    """A link's or port channel's id from its ends' keys (D-12): a rename in
    hirdir keeps it.

    Args:
        link: A link or port channel.
        devices: Each device's key (``record_key``) by its name.
        transports: Each transport's key by its name.

    Returns:
        Both ends, sorted and joined with ``--``: ``KEY:port`` for a
        device's, ``transport:KEY``, or ``external:NAME`` with ``:port``
        when its port is known. Each port is in the one form for comparing
        (``name_key``). A name missing from the mappings stands for its key.
    """

    def end(e: Endpoint | LagEnd | TransportEnd | ExternalEnd) -> str:
        if isinstance(e, TransportEnd):
            return f"transport:{transports.get(e.transport, e.transport)}"
        if isinstance(e, ExternalEnd):
            port = f":{name_key(e.interface)}" if e.interface else ""
            return f"external:{e.external}{port}"
        return f"{devices.get(e.device, e.device)}:{name_key(e.interface)}"

    return "--".join(sorted(end(e) for e in (link.a, link.b)))


class Resource(_Record):
    """Something the enterprise depends on, with a status of its own from
    its members': a way out to the world, a cloud, a partner. Its members
    are circuits (links, by their circuit's ``enterprise_circuit_id``),
    tunnels, fabrics, and other resources, each listed by name."""

    name: str
    description: str | None = None
    tags: list[str] = []
    circuits: list[str] = []
    tunnels: list[str] = []
    fabrics: list[str] = []
    resources: list[str] = []


class Bundle(_Record):
    """The bundle a topology's generated part was imported from (SI-09)."""

    producer: str
    """The system that wrote it, such as ``hirdir``."""
    version: str | None = None
    """That system's release."""
    contract_version: str
    generated_at: datetime | None = None
    time_zone: str | None = None
    """The zone the producer shows every time in, its ``time_zone`` setting."""


class Topology(_Record):
    """A whole network: every site, device, and link, and what is layered
    over them."""

    bundle: Bundle | None = None
    """Where the generated part came from, if the topology has one."""
    name: str | None = None
    """The whole network's name, such as Enterprise, Global, or Nationwide."""
    sites: list[Site]
    devices: list[Device]
    links: list[Link]
    regions: list[Region] = []
    """Regions with their parents; without any, regions are just the names
    sites give."""
    locations: list[Location] = []
    networks: list[NamedNetwork] = []
    transports: list[Transport] = []
    externals: list[External] = []
    tenants: list[Tenant] = []
    tunnels: list[Tunnel] = []
    fabrics: list[Fabric] = []
    lags: list[Lag] = []
    terms: dict[Term, str] = {}
    """The organization's own words for Sunstone's, such as ``tenant: Customer``."""
    priorities: dict[PriorityRole, Priority] = {}
    """Default priorities by role, in place of ``DEFAULT_PRIORITIES``'."""
    resources: list[Resource] = []

    # Properties, not cached: a cached value would go into ``dict(topology)``,
    # which the loader refuses as an unknown key.
    @property
    def device_keys(self) -> dict[str, str]:
        """Each device's key (``record_key``), by its name."""
        return {d.name: record_key(d) for d in self.devices}

    @property
    def transport_keys(self) -> dict[str, str]:
        """Each transport's key (``record_key``), by its name."""
        return {t.name: record_key(t) for t in self.transports}

    @model_validator(mode="after")
    def _key_links(self) -> Self:
        """Give each link and port channel its id by the keys of its ends.

        Returns:
            The topology, its links' ids worked out.
        """
        devices, transports = self.device_keys, self.transport_keys
        for link in [*self.links, *self.lags]:
            # Where the link's own id is kept (``cached_property``).
            link.__dict__["id"] = link_id(link, devices, transports)
        return self

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        """Reject duplicates and references to things that do not exist.

        Returns:
            The topology, unchanged.

        Raises:
            ValueError: Listing every problem found, one per line.
        """
        problems = [
            f"duplicate site code {code!r}"
            for code, n in Counter(s.code for s in self.sites).items()
            if n > 1
        ]
        problems += _shared_names(self.devices)
        site_codes = {s.code for s in self.sites}
        problems += [
            f"device {d.name!r} is at unknown site {d.site!r}"
            for d in self.devices
            if d.site not in site_codes
        ]
        keyed = [*self.regions, *self.sites, *self.locations, *self.devices]
        hids = Counter(r.hid for r in keyed + self.transports if r.hid)
        problems += [f"hid {h} is on {n} records" for h, n in hids.items() if n > 1]
        site_hids = {s.code: s.hid for s in self.sites}
        problems += [
            f"device {d.name!r} has site_hid {d.site_hid}, which is not the hid "
            f"of site {d.site!r}"
            for d in self.devices
            if d.site_hid and d.site in site_hids and d.site_hid != site_hids[d.site]
        ]
        device_names = {d.name for d in self.devices}
        transports = {t.name: t for t in self.transports}
        externals = {e.name for e in self.externals}
        used: list[tuple[str, str]] = []
        at_port: dict[tuple[str, str], Link] = {}
        for link in self.links:
            b = link.b
            if isinstance(b, Endpoint) and link.a.device == b.device:
                problems.append(f"link {link.id} connects a device to itself")
            if isinstance(b, TransportEnd):
                if b.transport not in transports:
                    problems.append(
                        f"link {link.id} goes into unknown transport {b.transport!r}"
                    )
                if link.kind != "wan":
                    problems.append(f"link {link.id} into a transport is not kind wan")
            if isinstance(b, ExternalEnd) and b.external not in externals:
                problems.append(
                    f"link {link.id} goes to unknown external {b.external!r}"
                )
            for end in device_ends(link):
                used.append((end.device, end.interface))
                at_port[(end.device, end.interface)] = link
                if end.device not in device_names:
                    problems.append(
                        f"link {link.id} references unknown device {end.device!r}"
                    )
        problems += [
            f"interface {port} is used by {n} links" for port, n in _repeated(used)
        ]
        problems += self._layer_problems(device_names, at_port)
        problems += self._lag_problems(device_names)
        problems += self._group_problems()
        problems += self._resource_problems()
        if problems:
            raise ValueError("\n".join(problems))
        return self

    def _layer_problems(
        self, device_names: set[str], at_port: dict[tuple[str, str], Link]
    ) -> list[str]:
        """Problems with the named networks and what is layered over the links.

        Args:
            device_names: Every device.
            at_port: The link at each device interface a link uses.

        Returns:
            One message per problem found.
        """
        problems = [
            f"duplicate {kind} name {name!r}"
            for kind, names in (
                ("network", [n.name for n in self.networks]),
                ("transport", [t.name for t in self.transports]),
                ("external", [e.name for e in self.externals]),
                ("tenant", [t.name for t in self.tenants]),
                ("tunnel", [t.name for t in self.tunnels]),
                ("fabric", [f.name for f in self.fabrics]),
            )
            for name, n in Counter(names).items()
            if n > 1
        ]
        networks = {n.name for n in self.networks}
        tenants = {t.name for t in self.tenants}
        transports = {t.name: t for t in self.transports}
        externals = {e.name for e in self.externals}

        def unknown(
            what: str, kind: str, names: Iterable[str | None], known: set[str]
        ) -> list[str]:
            return [
                f"{what} names unknown {kind} {name!r}"
                for name in names
                if name is not None and name not in known
            ]

        for n in self.networks:
            what = f"network {n.name!r}"
            problems += unknown(what, "tenant", [n.tenant], tenants)
            problems += unknown(what, "network", n.rides, networks)
        for t in self.transports:
            problems += unknown(
                f"transport {t.name!r}", "network", [t.network], networks
            )
        for e in self.externals:
            what = f"external {e.name!r}"
            problems += unknown(what, "tenant", [e.tenant], tenants)
            problems += unknown(what, "network", [e.network], networks)
            problems += unknown(what, "transport", e.reached_over, set(transports))
            if e.kind == "tenant" and e.tenant is None:
                problems.append(f"{what} is a tenant's but names no tenant")
        for link in self.links:
            problems += unknown(
                f"link {link.id}",
                "network",
                [c.network for c in link.carries],
                networks,
            )
            if isinstance(link.b, TransportEnd) and link.b.transport in transports:
                own = transports[link.b.transport].network
                problems += [
                    f"link {link.id} into {link.b.transport!r} carries {c.network!r}, "
                    f"not the transport's network"
                    for c in link.carries
                    if c.network != own
                ]
        for link in self.links:
            problems += _connection_problems(link, transports)
        problems += _tree_problems(self.links, transports)
        for what, edges in (
            *((f"tunnel {t.name!r}", t.edges) for t in self.tunnels),
            *((f"fabric {f.name!r}", f.edges) for f in self.fabrics),
        ):
            problems += [
                f"{what} names edge {e!r} twice"
                for e, n in Counter(edges).items()
                if n > 1
            ]
        carried = _carried_at(self.links, transports)
        # Each port a link uses, as the link writes it.
        cabled = {(device, name_key(ifname)): ifname for device, ifname in at_port}
        tunnel_ends: list[tuple[str, str]] = []
        for what, net, rides, ends, macsec in self._tunnel_ends():
            problems += unknown(what, "network", [net, rides], networks)
            if net == rides:
                problems.append(f"{what} rides its own network {net!r}")
            for end in ends:
                if isinstance(end, TunnelPeer):
                    problems += unknown(what, "external", [end.external], externals)
                    continue
                if end.device not in device_names:
                    problems.append(f"{what} references unknown device {end.device!r}")
                port = (end.device, end.interface)
                if macsec:
                    # On the physical port itself, which its link leaves from.
                    if port not in at_port:
                        written = cabled.get((end.device, name_key(end.interface)))
                        why = (
                            f"its link writes {written}" if written else "no link uses"
                        )
                        problems.append(
                            f"{what} is MACsec on {end.device}:{end.interface}, "
                            f"which {why}"
                        )
                    if end.source is not None:
                        problems.append(
                            f"{what} is MACsec, on the port itself: it has no source"
                        )
                    source = port
                else:
                    tunnel_ends.append(port)
                    if (end.device, name_key(end.interface)) in cabled:
                        problems.append(
                            f"{what} uses {end.device}:{end.interface}, which is cabled"
                        )
                    source = (end.device, end.source or "")
                if source in carried and rides not in carried[source]:
                    problems.append(
                        f"{what} leaves {end.device}:{source[1]}, which does not "
                        f"carry {rides!r}"
                    )
        problems += [
            f"tunnel interface {port} is used {n} times"
            for port, n in _repeated(tunnel_ends)
        ]
        problems += _macsec_problems(self.tunnels, at_port, transports)
        problems += self._fabric_problems()
        problems += _cycles(self._rides())
        return problems

    def _resource_problems(self) -> list[str]:
        """Problems with resources: duplicates, members that do not exist,
        none at all, and resources inside themselves.

        Returns:
            One message per problem found.
        """
        problems = [
            f"duplicate resource name {name!r}"
            for name, n in Counter(r.name for r in self.resources).items()
            if n > 1
        ]
        by_cid = circuits_by_cid(self.links)
        known = {
            "tunnel": {t.name for t in self.tunnels},
            "fabric": {f.name for f in self.fabrics},
            "resource": {r.name for r in self.resources},
        }
        for r in self.resources:
            what = f"resource {r.name!r}"
            if not (r.circuits or r.tunnels or r.fabrics or r.resources):
                problems.append(f"{what} has no members")
            for c in r.circuits:
                found = by_cid.get(c, [])
                if not found:
                    problems.append(f"{what} names unknown circuit {c!r}")
                elif len(found) > 1:
                    problems.append(
                        f"{what} names circuit {c!r}, which {len(found)} links have"
                    )
            for kind, names in (
                ("tunnel", r.tunnels),
                ("fabric", r.fabrics),
                ("resource", r.resources),
            ):
                problems += [
                    f"{what} names unknown {kind} {name!r}"
                    for name in names
                    if name not in known[kind]
                ]
                problems += [
                    f"{what} names {kind} {name!r} twice"
                    for name, n in Counter(names).items()
                    if n > 1
                ]
            problems += [
                f"{what} names circuit {c!r} twice"
                for c, n in Counter(r.circuits).items()
                if n > 1
            ]
        inside = {r.name: set(r.resources) for r in self.resources}
        problems += _cycles(inside, "resource", "is inside")
        return problems

    def _group_problems(self) -> list[str]:
        """Problems with regions, locations, and networks' own groups.

        Returns:
            One message per problem found.
        """
        problems = [
            f"duplicate region name {name!r}"
            for name, n in Counter(r.name for r in self.regions).items()
            if n > 1
        ]
        regions = {r.name: r.parent for r in self.regions}
        problems += [
            f"region {name!r} is in unknown region {parent!r}"
            for name, parent in regions.items()
            if parent is not None and parent not in regions
        ]
        problems += [
            f"region {name!r} is inside itself" for name in _inside_themselves(regions)
        ]
        if regions:
            problems += [
                f"site {s.code!r} is in unknown region {s.region!r}"
                for s in self.sites
                if s.region is not None and s.region not in regions
            ]
        problems += [
            f"duplicate location {name!r} at {site!r}"
            for (site, name), n in Counter(
                (x.site, x.name) for x in self.locations
            ).items()
            if n > 1
        ]
        site_codes = {s.code for s in self.sites}
        located = {(x.site, x.name): x.parent for x in self.locations}
        for x in self.locations:
            if x.site not in site_codes:
                problems.append(f"location {x.name!r} is at unknown site {x.site!r}")
            if x.parent is not None and (x.site, x.parent) not in located:
                problems.append(
                    f"location {x.name!r} at {x.site} is in unknown location "
                    f"{x.parent!r}"
                )
        for site in sorted({x.site for x in self.locations}):
            tree = {n: p for (s, n), p in located.items() if s == site}
            problems += [
                f"location {name!r} at {site} is inside itself"
                for name in _inside_themselves(tree)
            ]
        problems += [
            f"device {d.name!r} is in unknown location {d.location!r} at {d.site}"
            for d in self.devices
            if d.location is not None and (d.site, d.location) not in located
        ]
        for n in self.networks:
            problems += [
                f"network {n.name!r} names unknown anchor site {code!r}"
                for code in n.anchors
                if code not in site_codes
            ]
            listed = [code for sites in n.regions.values() for code in sites]
            problems += [
                f"network {n.name!r} puts unknown site {code!r} in a region"
                for code in sorted(set(listed) - site_codes)
            ]
            problems += [
                f"network {n.name!r} puts site {code!r} in {k} regions"
                for code, k in Counter(listed).items()
                if k > 1
            ]
        return problems

    def _tunnel_ends(
        self,
    ) -> Iterator[tuple[str, str, str, list[TunnelEnd | TunnelPeer], bool]]:
        """Each tunnel and fabric, with its network, what it rides, its ends,
        and whether it is MACsec."""
        for t in self.tunnels:
            macsec = t.kind == "macsec"
            yield f"tunnel {t.name!r}", t.network, t.rides, [t.a, t.b], macsec
        for f in self.fabrics:
            ends: list[TunnelEnd | TunnelPeer] = [
                TunnelEnd(device=m.device, interface=m.interface, source=m.source)
                for m in f.members
            ]
            yield f"fabric {f.name!r}", f.network, f.rides, ends, False

    def _lag_problems(self, device_names: set[str]) -> list[str]:
        """Port channels that are listed twice, name unknown devices, have no
        members, or have members ending elsewhere than the channel's far end.

        Args:
            device_names: Every device.

        Returns:
            One message per problem found.
        """
        problems = []
        ends: list[tuple[str, str]] = []
        in_lag = lag_members(self.links)
        # Each channel as its members write it.
        channels = {(device, name_key(lag)): lag for device, lag in in_lag}
        for lag in self.lags:
            what = f"lag {lag.id}"
            for end in (lag.a, lag.b):
                ends.append((end.device, end.interface))
                if end.device not in device_names:
                    problems.append(f"{what} references unknown device {end.device!r}")
            if lag.a.device == lag.b.device:
                problems.append(f"{what} joins a device to itself")
            members = in_lag.get((lag.a.device, lag.a.interface), [])
            if not members:
                written = channels.get((lag.a.device, name_key(lag.a.interface)))
                problems.append(
                    f"{what} is on {lag.a.device}:{lag.a.interface}, "
                    f"which its member links write {written}"
                    if written
                    else f"{what} has no member links"
                )
            for link in members:
                if not isinstance(link.b, Endpoint):
                    problems.append(
                        f"{what} has {link.id}, which does not end at a device"
                    )
                    continue
                far = link.b if link.a.device == lag.a.device else link.a
                if (far.device, far.lag) != (lag.b.device, lag.b.interface):
                    where = f"{lag.b.device}:{lag.b.interface}"
                    same = (far.device, name_key(far.lag or "")) == (
                        lag.b.device,
                        name_key(lag.b.interface),
                    )
                    problems.append(
                        f"{what} has {link.id}, which writes {where} as {far.lag}"
                        if same
                        else f"{what} has {link.id}, whose far end is not in {where}"
                    )
        problems += [
            f"port channel {port} is listed {n} times" for port, n in _repeated(ends)
        ]
        return problems

    def _fabric_problems(self) -> list[str]:
        """Fabrics whose members do not fit their shape."""
        problems = []
        for f in self.fabrics:
            roles = Counter(m.role for m in f.members)
            if f.shape in ("hub-spoke", "hub-spoke-dynamic"):
                if roles["peer"] or not roles["hub"]:
                    problems.append(
                        f"fabric {f.name!r} is {f.shape}: its members must be hubs "
                        f"and spokes, with at least one hub"
                    )
            elif roles["hub"] or roles["spoke"]:
                problems.append(
                    f"fabric {f.name!r} is {f.shape}: its members are peers"
                )
            problems += [
                f"fabric {f.name!r} has {device!r} {n} times"
                for device, n in Counter(m.device for m in f.members).items()
                if n > 1
            ]
        return problems

    def _rides(self) -> dict[str, set[str]]:
        """Which networks each network rides, from every place that says so."""
        rides: dict[str, set[str]] = {n.name: set(n.rides) for n in self.networks}
        for t in [*self.tunnels, *self.fabrics]:
            rides.setdefault(t.network, set()).add(t.rides)
        return rides


def _repeated(ports: Iterable[tuple[str, str]]) -> list[tuple[str, int]]:
    """Ports listed more than once, however their names are written: one
    port written two ways is still one port (``name_key``).

    Args:
        ports: Each port listed, as (device, interface), in order.

    Returns:
        Each port listed more than once, as first written, with the other
        ways it is written, such as ``r1:Gi1/0/1`` or ``r1:Gi1/0/1 (also
        GigabitEthernet1/0/1)``; and how many times it is listed.
    """
    found: dict[tuple[str, str], list[str]] = {}
    for device, interface in ports:
        found.setdefault((device, name_key(interface)), []).append(interface)
    repeated = []
    for (device, _), written in found.items():
        if len(written) > 1:
            first, *others = dict.fromkeys(written)
            also = f" (also {', '.join(others)})" if others else ""
            repeated.append((f"{device}:{first}{also}", len(written)))
    return repeated


def _shared_names(devices: list[Device]) -> list[str]:
    """Names, host names, and FQDNs that two or more devices use, ignoring
    case: discovery could not tell those devices apart. A device may repeat
    its own value.

    Args:
        devices: Every device.

    Returns:
        One message per value two or more devices use.
    """
    used: dict[str, list[str]] = {}
    for d in devices:
        own: dict[str, str] = {}
        for field, value in (
            ("name", d.name),
            ("hostname", d.hostname),
            ("fqdn", d.fqdn),
        ):
            if value:
                own.setdefault(value.lower(), f"the {field} of {d.name!r}")
        for value, what in own.items():
            used.setdefault(value, []).append(what)
    return [
        f"devices share {value!r}: {', '.join(whats)}"
        for value, whats in used.items()
        if len(whats) > 1
    ]


def _connection_problems(link: Link, transports: Mapping[str, Transport]) -> list[str]:
    """Problems with what a link says carries it and what it shows.

    Args:
        link: A link.
        transports: Transports by name.

    Returns:
        One message per problem found.
    """
    problems = [
        f"link {link.id} names {what} {e!r} twice"
        for what, values in (("edge", link.edges), ("neighbors", link.neighbors))
        for e, n in Counter(values).items()
        if n > 1
    ]
    if "nothing" in link.neighbors and len(set(link.neighbors)) > 1:
        problems.append(f"link {link.id} shows nothing, and something besides")
    if "provider" in link.neighbors and link.circuit is None:
        problems.append(
            f"link {link.id} shows the provider's equipment, but has no circuit"
        )
    b = link.b
    if not isinstance(b, TransportEnd):
        return problems
    transport = transports.get(b.transport)
    if transport is None:
        return problems
    if "far-end" in link.neighbors and transport.service is None:
        problems.append(
            f"link {link.id} into {b.transport!r} shows the far end, but a "
            "routed transport's far end is the provider's network: say provider "
            "or nothing"
        )
    if b.role is not None and transport.service != "e-tree":
        problems.append(
            f"link {link.id} into {b.transport!r} is a {b.role}, but "
            f"{b.transport!r} is not an E-Tree"
        )
    if link.circuit is not None and link.circuit.service == "e-line":
        problems.append(
            f"link {link.id} into {b.transport!r} is an E-Line, which is point to point"
        )
    return problems


def _tree_problems(links: list[Link], transports: Mapping[str, Transport]) -> list[str]:
    """E-Trees without a root: their leaves would reach nothing.

    Args:
        links: Every link.
        transports: Transports by name.

    Returns:
        One message per E-Tree with circuits into it and no root.
    """
    rooted: dict[str, bool] = {}
    for ln in links:
        if isinstance(ln.b, TransportEnd):
            name = ln.b.transport
            rooted[name] = rooted.get(name, False) or ln.b.role == "root"
    return [
        f"transport {name!r} is an E-Tree with no root"
        for name, has in sorted(rooted.items())
        if not has and name in transports and transports[name].service == "e-tree"
    ]


def _macsec_problems(
    tunnels: list[Tunnel],
    at_port: Mapping[tuple[str, str], Link],
    transports: Mapping[str, Transport],
) -> list[str]:
    """MACsec connections whose ends no one link or layer-2 service joins,
    and ports with MACsec to one far end twice.

    Args:
        tunnels: Every tunnel.
        at_port: The link at each device interface a link uses.
        transports: Transports by name.

    Returns:
        One message per problem found.
    """
    problems = []
    pairs: Counter[frozenset[str]] = Counter()
    for t in tunnels:
        what = f"tunnel {t.name!r}"
        if t.kind != "macsec":
            if t.neighbors is not None:
                problems.append(
                    f"{what} says how LLDP and CDP relate to it, which only MACsec does"
                )
            continue
        here = at_port.get((t.a.device, t.a.interface))
        if here is None:
            continue
        b = t.b
        far = (
            f"{b.device}:{b.interface}"
            if isinstance(b, TunnelEnd)
            else f"external:{b.external}"
        )
        pairs[frozenset({f"{t.a.device}:{t.a.interface}", far})] += 1
        if isinstance(b, TunnelPeer):
            if not (isinstance(here.b, ExternalEnd) and here.b.external == b.external):
                problems.append(
                    f"{what} is MACsec to {b.external!r}, but {here.id} does not "
                    "go there"
                )
            continue
        there = at_port.get((b.device, b.interface))
        if there is None or there is here:
            continue
        if not (
            isinstance(here.b, TransportEnd)
            and isinstance(there.b, TransportEnd)
            and here.b.transport == there.b.transport
            and here.b.transport in transports
            and transports[here.b.transport].service is not None
        ):
            problems.append(
                f"{what} is MACsec, but neither one link nor one layer-2 "
                "transport joins its ends"
            )
        elif "root" not in (here.b.role, there.b.role) and (
            transports[here.b.transport].service == "e-tree"
        ):
            problems.append(
                f"{what} is MACsec between two leaves of {here.b.transport!r}, "
                "which reach only the roots"
            )
    problems += [
        f"MACsec between {' and '.join(sorted(pair))} is listed {n} times"
        for pair, n in pairs.items()
        if n > 1
    ]
    return problems


def _carried_at(
    links: list[Link], transports: dict[str, Transport]
) -> dict[tuple[str, str], set[str]]:
    """The networks each cabled device interface carries.

    Args:
        links: Every link.
        transports: Transports by name.

    Returns:
        For each device end of a link, by device and interface, the networks
        its link carries.
    """
    carried: dict[tuple[str, str], set[str]] = {}
    for link in links:
        nets = {c.network for c in link.carries}
        if isinstance(link.b, TransportEnd) and link.b.transport in transports:
            own = transports[link.b.transport].network
            if own:
                nets.add(own)
        for end in device_ends(link):
            carried[(end.device, end.interface)] = nets
    return carried


def _inside_themselves(parents: dict[str, str | None]) -> list[str]:
    """Names whose chain of parents comes back to them.

    Args:
        parents: Each name's parent, or None at the top.

    Returns:
        The names in a loop, sorted.
    """
    looped = []
    for start in sorted(parents):
        seen = {start}
        at = parents.get(start)
        while at is not None and at in parents:
            if at == start:
                looped.append(start)
                break
            if at in seen:
                break
            seen.add(at)
            at = parents.get(at)
    return looped


def _cycles(
    rides: dict[str, set[str]], kind: str = "network", relation: str = "rides"
) -> list[str]:
    """Networks that ride themselves, through any number of others, or
    anything else that can be inside itself.

    Args:
        rides: The networks each network rides.
        kind: What they are, for the message.
        relation: What each does to the next, for the message.

    Returns:
        One message per network found riding itself.
    """
    problems = []
    for start in sorted(rides):
        seen: set[str] = set()
        stack = list(rides[start])
        while stack:
            n = stack.pop()
            if n == start:
                problems.append(f"{kind} {start!r} {relation} itself")
                break
            if n not in seen:
                seen.add(n)
                stack.extend(rides.get(n, ()))
    return problems


def device_b(link: Link) -> Endpoint:
    """The B end of a link between two devices.

    For code that works on cables between devices only, such as simulated
    cabling and discovery, given links from :func:`cabled`.

    Args:
        link: A link between two devices.

    Returns:
        Its B end.

    Raises:
        TypeError: If the link goes into a transport or to an external node.
    """
    if not isinstance(link.b, Endpoint):
        raise TypeError(f"link {link.id} does not end at a device")
    return link.b


def cabled(topology: Topology) -> Topology:
    """A topology with only its links between two of its devices.

    They are the only links discovery compares so far (what LLDP and CDP
    show across a circuit into a transport depends on the service, and is not
    documented yet), and the only cables simulated cabling moves.

    Args:
        topology: A topology.

    Returns:
        The same topology without its links into transports or to
        external nodes; the topology itself if it has none.
    """
    cables = [ln for ln in topology.links if isinstance(ln.b, Endpoint)]
    if len(cables) == len(topology.links):
        return topology
    return topology.model_copy(update={"links": cables})


def end_name(end: Endpoint | TransportEnd | ExternalEnd) -> str:
    """What a link end is called: its device, transport, or external node.

    Args:
        end: A link end.

    Returns:
        The name, without any interface.
    """
    if isinstance(end, Endpoint):
        return end.device
    if isinstance(end, TransportEnd):
        return end.transport
    return end.external


RoleSource = Literal["declared", "implied", "tbd"]


class Roles(NamedTuple):
    """A connection's roles at the edge of the enterprise, and where they come from."""

    edges: tuple[Edge, ...]
    """Empty and implied for a link between two of our devices: internal."""
    source: RoleSource
    """``declared`` in the topology; ``implied`` by what is at the far end;
    ``tbd`` where only routing policy could say, as for a circuit into a
    transport no one has given roles yet."""


_BY_KIND: dict[ExternalKind, Edge] = {
    "tenant": "access",
    "partner": "interconnect",
    "application": "egress",
}


def link_roles(link: Link, externals: Mapping[str, External]) -> Roles:
    """A link's roles at the edge: as documented, or implied by its far end.

    A link between two of our devices is internal, with no role, unless a
    carrier's circuit or cable joins them, which makes it transit. A tenant's
    device is let in (access), a partner's network is joined (interconnect),
    and an application is used (egress). What a circuit into a transport is
    for depends on routing policy at its site, so it is TBD until documented.

    Args:
        link: The link.
        externals: External nodes by name, for what kind each is.

    Returns:
        Its roles, and where they come from.

    Raises:
        None
    """
    if link.edges:
        return Roles(tuple(link.edges), "declared")
    b = link.b
    if isinstance(b, Endpoint):
        return Roles(("transit",) if link.circuit else (), "implied")
    if isinstance(b, ExternalEnd) and b.external in externals:
        return Roles((_BY_KIND[externals[b.external].kind],), "implied")
    return Roles((), "tbd")


def tunnel_roles(tunnel: Tunnel, externals: Mapping[str, External]) -> Roles:
    """A tunnel's roles at the edge: as documented, or implied by its far end.

    Args:
        tunnel: The tunnel.
        externals: External nodes by name.

    Returns:
        Transit between two of our devices; to an external node, by its kind.

    Raises:
        None
    """
    if tunnel.edges:
        return Roles(tuple(tunnel.edges), "declared")
    b = tunnel.b
    if isinstance(b, TunnelEnd):
        return Roles(("transit",), "implied")
    if b.external in externals:
        return Roles((_BY_KIND[externals[b.external].kind],), "implied")
    return Roles((), "tbd")


def fabric_roles(fabric: Fabric) -> Roles:
    """A fabric's roles at the edge: as documented, else transit, since its
    members are all ours.

    Args:
        fabric: The fabric.

    Returns:
        Its roles.

    Raises:
        None
    """
    if fabric.edges:
        return Roles(tuple(fabric.edges), "declared")
    return Roles(("transit",), "implied")


def joins(link: Link) -> bool:
    """Whether a link joins its far end to the rest of the network, for
    reach, paths, and the tunnels riding it.

    A circuit into a transport carries our traffic to our other sites
    across it only when it is for transit, or its roles are still to be
    documented: routing policy keeps it off one only for peering, open,
    ingress, or egress. Every other link joins its ends.

    Args:
        link: The link.

    Returns:
        False for a circuit into a transport whose documented roles leave
        out transit; else True.

    Raises:
        None
    """
    return not (
        isinstance(link.b, TransportEnd) and link.edges and "transit" not in link.edges
    )


def shows(link: Link) -> tuple[Neighbors, ...]:
    """What LLDP and CDP should show on a link's port at our end.

    Args:
        link: The link.

    Returns:
        As documented, one or more; else the far end between two of our
        devices, which is how they have always been compared; else nothing
        at all: not said.

    Raises:
        None
    """
    if link.neighbors:
        return tuple(link.neighbors)
    return ("far-end",) if isinstance(link.b, Endpoint) else ()


def lag_members(links: Iterable[Link]) -> dict[tuple[str, str], list[Link]]:
    """Every port channel's member links.

    Args:
        links: Every link.

    Returns:
        By device and channel, the links with an end in that channel, in
        order. A channel's members are those of the channel at its A end.

    Raises:
        None
    """
    found: dict[tuple[str, str], list[Link]] = {}
    for ln in links:
        for device, lag in dict.fromkeys((e.device, e.lag) for e in device_ends(ln)):
            if lag is not None:
                found.setdefault((device, lag), []).append(ln)
    return found


def layer2(transport: Transport | None) -> bool:
    """Whether a transport is a layer-2 service, across which our devices
    see each other.

    Args:
        transport: The transport, or None if there is none.

    Returns:
        True for an E-LAN or an E-Tree.

    Raises:
        None
    """
    return transport is not None and transport.service is not None


def sees_across(here: Link, there: Link, transports: Mapping[str, Transport]) -> bool:
    """Whether two circuits into one layer-2 transport reach each other
    across it: on an E-LAN every pair does, and on an E-Tree every pair but
    two leaves.

    Args:
        here: A circuit.
        there: Another circuit.
        transports: Transports by name.

    Returns:
        True if both go into the same layer-2 transport and its service lets
        them reach each other.

    Raises:
        None
    """
    a, b = here.b, there.b
    if here is there:
        return False
    if not (isinstance(a, TransportEnd) and isinstance(b, TransportEnd)):
        return False
    transport = transports.get(a.transport)
    if a.transport != b.transport or not layer2(transport):
        return False
    return transport is not None and (
        transport.service != "e-tree" or "root" in (a.role, b.role)
    )


def macsec_links(
    tunnel: Tunnel, at_port: Mapping[tuple[str, str], Link]
) -> tuple[Link, ...]:
    """The links a MACsec connection is carried on.

    Args:
        tunnel: A MACsec connection.
        at_port: The link at each device interface.

    Returns:
        The link at its A end, and at its B end when that is another
        circuit into the same layer-2 transport.

    Raises:
        None
    """
    here = at_port.get((tunnel.a.device, tunnel.a.interface))
    b = tunnel.b
    there = at_port.get((b.device, b.interface)) if isinstance(b, TunnelEnd) else None
    if here is None:
        return ()
    return (here,) if there is None or there is here else (here, there)


def ports(topology: Topology) -> dict[tuple[str, str], Link]:
    """The link at each device interface a link uses.

    Args:
        topology: A topology.

    Returns:
        Each link by its device ends' (device, interface).

    Raises:
        None
    """
    return {
        (e.device, e.interface): ln for ln in topology.links for e in device_ends(ln)
    }


def leaf_key(link: Link) -> str:
    """The node an E-Tree leaf's circuit leads to: its own corner of the
    transport, which only the roots' circuits reach.

    Args:
        link: A circuit into a transport.

    Returns:
        ``transport:NAME~`` and the circuit's id.

    Raises:
        None
    """
    assert isinstance(link.b, TransportEnd)
    return f"{end_key(link.b)}~{link.id}"


def transport_hops(
    links: Iterable[Link], transports: Iterable[Transport]
) -> dict[str, list[tuple[str, str]]]:
    """How each circuit into a transport joins nodes, for reach and paths.

    A circuit for transit (or still TBD) leads to its transport's node, as
    to a device. Into an E-Tree, a leaf's circuit leads to a node of its
    own, which each root's circuit reaches too: so leaves reach the roots,
    and each other only through a root's router, and are cut off from the
    E-Tree when no root is reached. Circuits for something else join nothing.

    Args:
        links: Every link.
        transports: Every transport.

    Returns:
        The node pairs each joining circuit into a transport makes, by link
        id, each from its device.

    Raises:
        None
    """
    trees = {t.name for t in transports if t.service == "e-tree"}
    into = [ln for ln in links if isinstance(ln.b, TransportEnd) and joins(ln)]
    leaves: dict[str, list[Link]] = {}
    for ln in into:
        b = ln.b
        if isinstance(b, TransportEnd) and b.transport in trees and b.role != "root":
            leaves.setdefault(b.transport, []).append(ln)
    found: dict[str, list[tuple[str, str]]] = {}
    for ln in into:
        b = ln.b
        if not isinstance(b, TransportEnd):
            continue
        device, cloud = ln.a.device, end_key(b)
        if b.transport not in trees:
            found[ln.id] = [(device, cloud)]
        elif b.role == "root":
            found[ln.id] = [(device, cloud)] + [
                (device, leaf_key(leaf)) for leaf in leaves.get(b.transport, [])
            ]
        else:
            found[ln.id] = [(device, leaf_key(ln))]
    return found


def cid(link: Link) -> str | None:
    """The ID a connection is named by: the enterprise's own, for its
    circuit or its cable, else the primary carrier's.

    Args:
        link: The link.

    Returns:
        The ID, or None if it has none.

    Raises:
        None
    """
    c = link.circuit
    if c is None:
        return link.cable_id
    return c.enterprise_circuit_id or link.cable_id or c.carrier_circuit_id


def circuits_by_cid(links: Iterable[Link]) -> dict[str, list[Link]]:
    """The links each enterprise circuit ID names.

    Args:
        links: Every link.

    Returns:
        Each ``enterprise_circuit_id``'s links, one unless the ID is used
        twice.

    Raises:
        None
    """
    found: dict[str, list[Link]] = {}
    for link in links:
        if link.circuit and link.circuit.enterprise_circuit_id:
            found.setdefault(link.circuit.enterprise_circuit_id, []).append(link)
    return found


RatingSource = Literal["link", "device", "default"]


class Rating(NamedTuple):
    """A cable's or circuit's priority, where it comes from, and who answers
    for it."""

    priority: Priority
    source: RatingSource
    """``link``: its own; ``device``: one of its devices', or its far end's
    (the higher where they differ); ``default``: for its roles."""
    by: str | None
    """The device or external node that sets it, or the role whose default
    it is: an edge role, ``internal``, or ``tbd``; None for its own."""
    responsible: str | None
    """Who answers for it first when it is down: the tenant, partner,
    application, or carrier at its far end for access and interconnect
    alone; None for the enterprise."""


DOWNSTREAM: frozenset[Edge] = frozenset({"access", "interconnect"})
"""Roles the party at the far end answers for first."""


def ratings(topology: Topology) -> dict[str, Rating]:
    """Every link's priority, by link id.

    A link's own priority comes first; then one its devices or its far end
    give (the higher where both ends give one); then the default for its
    roles, the highest of them: low for access and interconnect, which the
    party downstream answers for first, and medium for the rest, unless
    ``priorities`` says otherwise.

    Args:
        topology: The network.

    Returns:
        Each link's rating.

    Raises:
        None
    """
    defaults = {**DEFAULT_PRIORITIES, **topology.priorities}
    devices = {d.name: d.priority for d in topology.devices}
    externals = {e.name: e for e in topology.externals}
    transports = {t.name: t for t in topology.transports}
    rank = PRIORITIES.index
    found: dict[str, Rating] = {}
    for link in topology.links:
        roles = link_roles(link, externals)
        responsible = _downstream(link, roles, externals, transports)
        if link.priority is not None:
            found[link.id] = Rating(link.priority, "link", None, responsible)
            continue
        given = [
            (p, name)
            for name, p in _end_priorities(link, devices, externals)
            if p is not None
        ]
        if given:
            p, name = max(given, key=lambda x: rank(x[0]))
            found[link.id] = Rating(p, "device", name, responsible)
            continue
        keys: list[PriorityRole] = (
            list(roles.edges)
            if roles.edges
            else ["tbd" if roles.source == "tbd" else "internal"]
        )
        key = max(keys, key=lambda k: rank(defaults[k]))
        found[link.id] = Rating(defaults[key], "default", key, responsible)
    return found


def _end_priorities(
    link: Link,
    devices: Mapping[str, Priority | None],
    externals: Mapping[str, External],
) -> list[tuple[str, Priority | None]]:
    """The priority each end of a link gives, by the end's name."""
    found = [(e.device, devices.get(e.device)) for e in device_ends(link)]
    b = link.b
    if isinstance(b, ExternalEnd) and b.external in externals:
        found.append((b.external, externals[b.external].priority))
    return found


def _downstream(
    link: Link,
    roles: Roles,
    externals: Mapping[str, External],
    transports: Mapping[str, Transport],
) -> str | None:
    """Who answers first for a link for access or interconnect alone: the
    tenant, partner, or application at its far end, or the transport's
    carrier; None for the enterprise."""
    if not roles.edges or not set(roles.edges) <= DOWNSTREAM:
        return None
    b = link.b
    if isinstance(b, ExternalEnd):
        e = externals.get(b.external)
        if e is not None and e.kind == "tenant" and e.tenant:
            return e.tenant
        return b.external
    if isinstance(b, TransportEnd):
        t = transports.get(b.transport)
        return (t.carrier or t.name) if t else b.transport
    return None
