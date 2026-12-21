"""Import a bundle of hirdir's (netops-contract) as the generated part of a
topology (SI-09).

``sunstone import`` reads a bundle and writes ``NAME.source.yaml`` beside the
topology ``NAME.yaml``. The loader joins the two parts: the generated part
holds hirdir's records, and the topology file holds Sunstone's own. Each
import replaces the generated part, and the server takes it at its next start.

What the import writes:

- regions, sites with a code (D-13), their locations, and devices, each with
  its ``hid``; a device's ``role`` comes from hirdir's ``function``, and its
  ``pid``, ``model_name`` and ``platform`` are hirdir's;
- hirdir's carrier networks, as transports;
- each circuit, as a WAN link from each device on its A side: to the device
  on its Z side, into the carrier network it ends in, or to an external node
  named by the Z side's note.

A device in ``maintenance`` or ``disabled`` takes ``priority: ignored``; one in
``ping`` counts as usual, and is ``ping_only``. Drafts are left out. Only a
tombstone or a retired record ends a record: one the last import wrote that
this bundle leaves out is kept, and the import names it. A device takes the
HIDs it ``replaces`` (D-03). The first import proposes the first matches
(D-07): each device and site written by hand, and the record it matches.
Each file it writes takes the topology file's group and mode, so the
service reads it as it reads that file.
"""

import grp
import json
import math
import os
import re
import stat
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from sunstone.keys import matches_path, unconfirmed
from sunstone.loader import NAMES, TopologyError, read_yaml, source_path, topology_of
from sunstone.model import HID_PATTERN, record_name

CONTRACT = "netops/exchange/1"
ROLES = {
    "core": "core",
    "aggregation": "distribution",
    "edge": "wan-edge",
    "wan": "wan-edge",
}
"""hirdir's functions and the roles they make (SI-04); any other is access."""
DEFAULT_SPEED_MBPS = 1000
"""A circuit's speed when it gives neither a port speed nor a rate."""
SPEEDS = ("port_mbps", "down_mbps", "up_mbps")
"""A circuit's port speed and rates: what its link's speed comes from."""
SERVICE_GROUP = "sunstone"
"""The group the package's service reads its topology as."""
HEADER = (
    "# Written by sunstone import from a bundle. The next import replaces it:\n"
    "# put Sunstone's own records in the topology file beside it.\n"
)
MATCHED_BY = {
    "devices": {
        "name": "name",
        "hostname": "host name",
        "fqdn": "FQDN",
        "mgmt_ip": "address",
    },
    "sites": {"code": "site code"},
}
"""What a first match compares (D-07), and how the matches file names it."""

Record = dict[str, Any]


class _Dumper(yaml.SafeDumper):
    """Writes a record each time it is used: no YAML anchors to read past."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


class BundleError(Exception):
    """A file is not a bundle Sunstone can read, or what an import makes of
    it cannot be written."""


@dataclass(frozen=True)
class Imported:
    """What an import made of a bundle."""

    part: Record
    """The generated part, as it is written."""
    notes: list[str]
    """Each record left out or kept, and why, one line each."""


def import_bundle(bundle_path: Path, topology_path: Path) -> Imported:
    """Write the generated part of a topology from a bundle.

    The new part is loaded with Sunstone's own part first, as the server
    would load it, and written only if it loads. While no matches file is
    beside the topology file, the import first proposes the first matches of
    its devices and sites written by hand (D-07), and writes them there.

    Args:
        bundle_path: A bundle, in netops-contract's format, any 1.x.
        topology_path: The topology file, Sunstone's own part; it need not
            exist yet. The generated part goes beside it.

    Returns:
        The generated part, and the notes on it.

    Raises:
        BundleError: If the file is not such a bundle, or a file cannot be
            written.
        TopologyError: If the topology made from it does not load, or its
            matches file is not valid.
    """
    bundle = read_bundle(bundle_path)
    source = source_path(topology_path)
    last = read_yaml(source) if source.exists() else None
    try:
        imported = generate(bundle, last if isinstance(last, dict) else None)
    except (KeyError, TypeError, AttributeError, RecursionError) as e:
        raise BundleError(
            f"{bundle_path}: a record is not as the contract has it: {e}"
        ) from e
    own = read_yaml(topology_path) if topology_path.exists() else None
    if matches_path(topology_path).exists():
        waiting = unconfirmed(topology_path)
    else:
        waiting = _propose(own, imported.part, topology_path)
    if waiting:
        imported.notes.append(waiting)
    try:
        topology_of(topology_path, own, imported.part)
    except TopologyError as e:
        if waiting:
            e.add_note(waiting)
        raise
    text = HEADER + yaml.dump(
        imported.part, Dumper=_Dumper, sort_keys=False, allow_unicode=True
    )
    _write(source, text, topology_path)
    return imported


def _write(path: Path, text: str, like: Path) -> None:
    """Write a file whole, then move it in place: a server starting never
    reads half.

    It takes the group and mode of ``like``, the topology file; without one,
    the package's: group sunstone, mode 0640. Only root sets the group.

    Raises:
        BundleError: If it cannot be written.
    """
    draft = path.with_name(path.name + ".new")
    try:
        draft.write_text(text, encoding="utf-8")
        if like.exists():
            info = like.stat()
            group, mode = info.st_gid, stat.S_IMODE(info.st_mode) & 0o666
        else:
            try:
                group = grp.getgrnam(SERVICE_GROUP).gr_gid
            except KeyError:
                group = None
            mode = 0o640
        draft.chmod(mode)
        if group is not None and os.geteuid() == 0:
            os.chown(draft, -1, group)
        os.replace(draft, path)
    except OSError as e:
        raise BundleError(f"cannot write {path}: {e.strerror}") from e


def read_bundle(path: Path) -> Record:
    """Read a bundle and check that it is one Sunstone can read.

    Args:
        path: A JSON file.

    Returns:
        The bundle.

    Raises:
        BundleError: If the file cannot be read, is not JSON, or is not a
            bundle of netops-contract 1.x.
    """
    try:
        bundle = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise BundleError(f"{path}: {e}") from e
    if not isinstance(bundle, dict) or bundle.get("contract") != CONTRACT:
        raise BundleError(f"{path}: not a bundle: its contract is not {CONTRACT}")
    version = str(bundle.get("contract_version"))
    if not re.fullmatch(r"1\.\d+\.\d+", version):
        raise BundleError(f"{path}: contract version {version}: Sunstone reads 1.x")
    if bundle.get("mode") != "full":
        raise BundleError(f"{path}: a bundle of changes: Sunstone reads full bundles")
    return bundle


def generate(bundle: Record, last: Record | None = None) -> Imported:
    """Make the generated part of a topology from a bundle.

    Args:
        bundle: A bundle, as ``read_bundle`` gives it.
        last: The generated part the last import wrote, if any.

    Returns:
        The generated part, and the notes on it.
    """
    notes: list[str] = []
    ended = {t.get("id") for t in bundle.get("tombstones") or []}

    def live(kind: str) -> list[Record]:
        """The records of a kind that are neither drafts nor ended."""
        return [
            r
            for r in bundle.get(kind) or []
            if (r.get("record_status") or "active") == "active"
            and r.get("admin_state") != "retired"
            and r.get("id") not in ended
        ]

    regions = _unique(live("regions"))
    region = {r["id"]: r["name"] for r in regions}
    sites = []
    for s in live("sites"):
        if s.get("code"):
            sites.append(s)
        else:
            notes.append(f"leaves out site {s.get('name')!r}: it has no code")
    site = {s["id"]: s for s in sites}
    locations = _unique([x for x in live("locations") if x.get("site_id") in site])
    location = {x["id"]: x for x in locations}
    networks = live("carrier_networks")
    network = {n["id"]: n["name"] for n in networks}
    devices = []
    for d in live("devices"):
        if d.get("site_id") in site:
            devices.append(d)
        else:
            why = "its site is not here" if d.get("site_id") else "it has no site"
            notes.append(f"leaves out device {d.get('name')!r}: {why}")
    device = {d["id"]: d["name"] for d in devices}

    producer = bundle.get("producer") or {}
    part: Record = {
        "bundle": _clean(
            producer=producer.get("system"),
            version=producer.get("version"),
            contract_version=bundle["contract_version"],
            generated_at=bundle.get("generated_at"),
            time_zone=producer.get("time_zone"),
        ),
        "regions": [
            _clean(
                hid=r.get("hid"), name=r["name"], parent=region.get(r.get("parent_id"))
            )
            for r in regions
        ],
        "sites": [
            _clean(
                hid=s.get("hid"),
                code=s["code"],
                name=s["name"],
                region=region.get(s.get("region_id")),
                latitude=s.get("latitude"),
                longitude=s.get("longitude"),
                time_zone=s.get("time_zone"),
            )
            for s in sites
        ],
        "locations": [
            _clean(
                hid=x.get("hid"),
                site=site[x["site_id"]]["code"],
                name=x["name"],
                parent=(location.get(x.get("parent_id")) or {}).get("name"),
            )
            for x in locations
        ],
        "devices": [_device(d, site[d["site_id"]], location, notes) for d in devices],
        "transports": [
            _clean(
                hid=n.get("hid"),
                name=n["name"],
                kind=_transport_kind(n, bundle.get("circuits") or []),
                carrier=n.get("carrier"),
            )
            for n in networks
        ],
        "links": [
            link for c in live("circuits") for link in _links(c, device, network, notes)
        ],
    }
    if last:
        _keep(part, last, _mentioned(bundle), notes)
    notes += [
        f"draws {n} at {DEFAULT_SPEED_MBPS} Mb/s: no speed in hirdir"
        for n in guessed_speeds(part)
    ]
    names = sorted(
        {ln["b"]["external"] for ln in part["links"] if "external" in ln["b"]}
    )
    part["externals"] = [{"name": name, "kind": "partner"} for name in names]
    needed = ("sites", "devices", "links")
    return Imported({k: v for k, v in part.items() if v or k in needed}, notes)


def _unique(records: list[Record]) -> list[Record]:
    """The records, each one whose name repeats at its site (or, for regions,
    anywhere) named by its path from the top, such as ``Building B / Floor 1``.
    """
    by_id = {r["id"]: r for r in records}
    count = Counter((r.get("site_id"), r["name"]) for r in records)

    def path(r: Record) -> str:
        parent = by_id.get(r.get("parent_id"))
        return f"{path(parent)} / {r['name']}" if parent else r["name"]

    return [
        {**r, "name": path(r)} if count[r.get("site_id"), r["name"]] > 1 else r
        for r in records
    ]


def _clean(**fields: Any) -> Record:
    """The fields that have a value."""
    return {k: v for k, v in fields.items() if v is not None}


def _device(
    d: Record, site: Record, location: dict[str, Record], notes: list[str]
) -> Record:
    """A device of the bundle as a topology's device."""
    function = d.get("function")
    if not function:
        notes.append(f"draws device {d['name']!r} as access: it has no function")
    elif function not in (*ROLES, "access"):
        notes.append(f"draws device {d['name']!r} as access: no role for {function!r}")
    place = location.get(d.get("location_id"))
    primary = [
        m["address"] for m in d.get("management_addresses") or [] if m.get("primary")
    ]
    state = d.get("admin_state")
    return _clean(
        hid=d.get("hid"),
        name=d["name"],
        hostname=d.get("hostname"),
        fqdn=d.get("fqdn"),
        site=site["code"],
        site_hid=site.get("hid"),
        role=ROLES.get(function or "", "access"),
        pid=d.get("pid"),
        model_name=d.get("model_name"),
        platform=d.get("platform"),
        mgmt_ip=primary[0] if primary else None,
        location=place["name"] if place and place["site_id"] == site["id"] else None,
        priority="ignored" if state in ("maintenance", "disabled") else None,
        ping_only=True if state == "ping" else None,
        replaces=d.get("replaces") or None,
    )


def _transport_kind(network: Record, circuits: list[Record]) -> str:
    """``internet`` for a network no one carrier runs, or one an Internet
    circuit ends in; else ``private-wan``."""
    internet = any(
        (c.get("z") or {}).get("carrier_network_id") == network["id"]
        and c.get("circuit_type") == "internet"
        for c in circuits
    )
    return "internet" if internet or not network.get("carrier") else "private-wan"


def _links(
    c: Record, device: dict[str, str], network: dict[str, str], notes: list[str]
) -> list[Record]:
    """A circuit as WAN links, one from each device on its A side that has a port.

    Between two devices, only the A side's ``device_id`` is drawn, to the Z
    side's: the bundle does not say which other devices pair up. Each other
    device is named in a note.
    """
    what = f"circuit {c.get('enterprise_circuit_id') or c.get('name') or c['id']!r}"
    a, z = c.get("a") or {}, c.get("z") or {}
    if not c.get("carrier"):
        notes.append(f"leaves out {what}: it has no carrier")
        return []
    if z.get("device_id"):
        far = _end(z, device)
        if not far:
            notes.append(f"leaves out {what}: its Z side has {_lack(z, device)}")
            return []
        ends = [a]
        notes += [
            f"leaves device {device.get(o['device_id'], o['device_id'])!r} off "
            f"{what}: its link joins only the main device of each side"
            for o in [*(a.get("other_devices") or []), *(z.get("other_devices") or [])]
        ]
    elif z.get("carrier_network_id") in network:
        far = {"transport": network[z["carrier_network_id"]]}
        ends = [a, *(a.get("other_devices") or [])]
    elif z.get("note"):
        far = _clean(external=z["note"], interface=z.get("interface"))
        ends = [a, *(a.get("other_devices") or [])]
    elif z.get("carrier_network_id"):
        notes.append(
            f"leaves out {what}: its carrier network is retired, a draft, "
            "or not in the bundle"
        )
        return []
    else:
        notes.append(f"leaves out {what}: its Z side has no device, network or note")
        return []
    circuit = _clean(
        carrier=c["carrier"],
        circuit_hid=c.get("hid"),
        carrier_hid=c.get("carrier_hid"),
        carrier_circuit_id=c.get("carrier_circuit_id"),
        enterprise_circuit_id=c.get("enterprise_circuit_id"),
        circuit_type=c.get("circuit_type"),
        carriers=[
            _clean(
                carrier=x["carrier"],
                carrier_hid=x.get("carrier_hid"),
                role=x.get("role"),
                side=x.get("side"),
                carrier_circuit_id=x.get("carrier_circuit_id"),
            )
            for x in c.get("carriers") or []
        ]
        or None,
        port_mbps=c.get("port_mbps"),
        down_mbps=c.get("down_mbps"),
        up_mbps=c.get("up_mbps"),
    )
    rates = [r for r in (c.get("down_mbps"), c.get("up_mbps")) if r]
    speed = c.get("port_mbps") or max(rates, default=DEFAULT_SPEED_MBPS)
    link = {
        "b": far,
        "kind": "wan",
        "speed_mbps": max(1, math.ceil(speed)),
        "circuit": circuit,
    }
    links, lacking = [], []
    for side in ends:
        near = _end(side, device)
        if near:
            links.append({"a": near, **link})
        else:
            lacking.append(side)
    if not links:
        notes.append(f"leaves out {what}: its A side has {_lack(a, device)}")
        return []
    notes += [
        f"leaves out an A side of {what}: it has {_lack(side, device)}"
        for side in lacking
    ]
    return links


def guessed_speeds(part: Record) -> list[str]:
    """The circuits of a generated part drawn at ``DEFAULT_SPEED_MBPS``, as
    hirdir gives them no port speed and no rate.

    Args:
        part: A generated part, as an import writes it.

    Returns:
        How a note names each such circuit, once each.
    """
    return list(
        dict.fromkeys(
            _named("links", ln)
            for ln in part.get("links") or []
            if isinstance(ln, dict)
            and not any((ln.get("circuit") or {}).get(k) for k in SPEEDS)
        )
    )


def _end(side: Record, device: dict[str, str]) -> Record | None:
    """A circuit side's device and port as a link end; None unless both are
    here."""
    if side.get("device_id") in device and side.get("interface"):
        return {"device": device[side["device_id"]], "interface": side["interface"]}
    return None


def _lack(side: Record, device: dict[str, str]) -> str:
    """What a circuit side lacks to be a link end."""
    if not side.get("device_id"):
        return "no device"
    if side["device_id"] not in device:
        return "a device that is not here"
    return f"device {device[side['device_id']]!r} with no port"


def _mentioned(bundle: Record) -> set[str]:
    """The key of every record in the bundle, whatever its state."""
    return {
        key
        for records in bundle.values()
        if isinstance(records, list)
        for r in records
        if isinstance(r, dict)
        for key in (
            r.get("id"),
            r.get("hid"),
            r.get("code"),
            r.get("name"),
            r.get("enterprise_circuit_id"),
        )
        if key
    }


KEPT = ("regions", "sites", "locations", "devices", "transports", "links")
"""The lists of the generated part whose records an import keeps."""


def _name(kind: str, r: Record) -> str:
    """How the generated part names a record: a link by its circuit's
    enterprise ID, and the rest as saved state did (``record_name``).
    """
    if kind == "links":
        return (r.get("circuit") or {}).get("enterprise_circuit_id") or ""
    return record_name(kind.removesuffix("s"), r)


def _key(kind: str, r: Record) -> str:
    """A generated record's key: its HID, else its name."""
    hid = (
        (r.get("circuit") or {}).get("circuit_hid") if kind == "links" else r.get("hid")
    )
    return hid or _name(kind, r)


def _refs(kind: str, r: Record) -> list[tuple[str, str]]:
    """The records a generated record names, each as its kind and its name."""
    site, a, b = r.get("site"), r.get("a") or {}, r.get("b") or {}
    refs = {
        "regions": [("regions", r.get("parent"))],
        "sites": [("regions", r.get("region"))],
        "locations": [("sites", site), ("locations", r.get("parent"))],
        "devices": [("sites", site), ("locations", r.get("location"))],
        "transports": [],
        "links": [
            ("devices", a.get("device")),
            ("devices", b.get("device")),
            ("transports", b.get("transport")),
        ],
    }[kind]
    return [(k, f"{site}/{v}" if k == "locations" else v) for k, v in refs if v]


def _named(kind: str, r: Record) -> str:
    """How a note names a generated record: as the loader does, and a link by
    its circuit."""
    if kind != "links":
        return NAMES[kind](r)
    return f"circuit {_name(kind, r) or _key(kind, r)!r}"


def _keep(part: Record, last: Record, mentioned: set[str], notes: list[str]) -> None:
    """Keep each record of the last generated part that this bundle leaves
    out without ending it, and name it. One that names a record no longer
    here is left out, and named too."""
    names = {kind: {_name(kind, r) for r in part[kind]} for kind in KEPT}
    for kind in KEPT:
        known = mentioned | {_key(kind, r) for r in part[kind]}
        waiting = [
            r
            for r in last.get(kind) or []
            if isinstance(r, dict) and _key(kind, r) not in known
        ]
        kept: list[Record] = []
        # In turns, as a kept location may be in another kept location.
        while ready := [
            r for r in waiting if all(v in names[k] for k, v in _refs(kind, r))
        ]:
            kept += ready
            names[kind] |= {_name(kind, r) for r in ready}
            taken = {id(r) for r in ready}
            waiting = [r for r in waiting if id(r) not in taken]
        part[kind] += kept
        for n in dict.fromkeys(_named(kind, r) for r in kept):
            notes.append(f"keeps {n}: the bundle leaves it out")
        for n in dict.fromkeys(_named(kind, r) for r in waiting):
            notes.append(f"leaves out {n}: what it names is gone")


def _propose(own: Any, part: Record, topology: Path) -> str | None:
    """Propose the first matches (D-07): each device and site written by hand
    in the own part, beside the generated record it matches by MATCHED_BY.
    One that is not unique is named, and not proposed.

    Args:
        own: What the topology file holds.
        part: The generated part.
        topology: The topology file; the matches file goes beside it.

    Returns:
        A note on what was proposed, or None when nothing matches.

    Raises:
        BundleError: If the matches file cannot be written.
    """
    lines = ["confirmed: false"]
    unsure = []
    count = 0
    for kind, fields in MATCHED_BY.items():
        mine = own.get(kind) or [] if isinstance(own, dict) else []
        found = {
            _name(kind, r): (r, _matching(r, part[kind], fields))
            for r in mine
            if isinstance(r, dict) and not r.get("hid")
        }
        claimed = Counter(h for _, hids in found.values() for h in hids)
        proposals = []
        for name, (r, hids) in found.items():
            if len(hids) == 1 and claimed[next(iter(hids))] == 1:
                ((h, (g, how)),) = hids.items()
                why = f"{_named(kind, g)}, by {', '.join(how)}"
                proposals.append(f"  {json.dumps(name)}: {h}  # {why}")
            elif hids:
                unsure.append(
                    f"# Not unique, so not proposed: {_named(kind, r)} matches "
                    + ", ".join(_named(kind, g) for g, _ in hids.values())
                )
        if proposals:
            lines += [f"{kind}:", *proposals]
            count += len(proposals)
    if not count and not unsure:
        return None
    path = matches_path(topology)
    _write(
        path,
        "# The first matches, proposed by sunstone import: each device and site\n"
        "# written by hand in the topology file, and the record of the bundle it\n"
        "# matches. Delete a wrong line, then set confirmed: true. Saved state\n"
        "# then follows each match, and no later import proposes matches again.\n"
        + "\n".join([*lines, *unsure])
        + "\n",
        topology,
    )
    return (
        f"proposes {count} first matches in {path}: "
        "check each, then set confirmed: true"
    )


def _matching(
    r: Record, generated: list[Record], fields: dict[str, str]
) -> dict[str, tuple[Record, list[str]]]:
    """Each generated record with a valid HID that holds, in any of
    ``fields``, the value of one of ``r``'s, ignoring case: by its HID,
    with the labels of ``r``'s fields that matched."""
    mine = {f: str(v).lower() for f in fields if (v := r.get(f))}
    found = {}
    for g in generated:
        theirs = {str(v).lower() for f in fields if (v := g.get(f))}
        how = [label for f, label in fields.items() if mine.get(f) in theirs]
        if how and re.fullmatch(HID_PATTERN, str(g.get("hid"))):
            found[g["hid"]] = (g, how)
    return found
