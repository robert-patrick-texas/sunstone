"""Saved state names a record by its key (SI-01).

A record's key is its ``hid`` where it has one, else the name it had
before (``record_key``); a link's id is made of its ends' keys
(``link_id``). Saved state is written by these keys, so a device renamed in
hirdir keeps what was saved about it. The rest of Sunstone names a device by
its name, so a store turns names into keys as it writes (``SavedKeys.key``),
and keys into names as it reads (``SavedKeys.name``).

Reading moves a key from before to the record that holds it now:

- a device's, site's, or transport's name, once it has an ``hid``;
- a device's or site's hand-written name, by a confirmed match (D-07);
- the HIDs a device lists in ``replaces`` (D-03);
- a link's id from before: by names, by older keys, or as 0.15.0 wrote it,
  each port as written.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from itertools import product
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from sunstone.loader import TopologyError, invalid, read_yaml
from sunstone.model import (
    Device,
    Endpoint,
    ExternalEnd,
    Hid,
    Lag,
    LagEnd,
    Link,
    Topology,
    TransportEnd,
    end_key,
    link_id,
    record_key,
    record_name,
)

KINDS = ("device", "site", "transport")
"""The kinds of record saved state names by key; any other by its name."""


class Matches(BaseModel):
    """The first matches (D-07): what ``sunstone import`` proposed, and a
    person confirmed."""

    model_config = ConfigDict(extra="forbid")

    confirmed: bool = False
    devices: dict[str, Hid] | None = None
    """Each hand-written device's name, and the HID it matches; empty once a
    person deletes every line."""
    sites: dict[str, Hid] | None = None
    """Each hand-written site's code, and the HID it matches."""


def matches_path(path: Path) -> Path:
    """The first matches of a topology: ``NAME.matches.yaml`` for ``NAME.yaml``.

    Args:
        path: The topology file.

    Returns:
        The file beside it.
    """
    return path.with_name(f"{path.stem}.matches.yaml")


def _matches(path: Path) -> Matches | None:
    """What the matches file beside a topology holds; None without one."""
    source = matches_path(path)
    if not source.exists():
        return None
    try:
        return Matches.model_validate(read_yaml(source) or {})
    except ValidationError as e:
        raise invalid(source, e) from e


def confirmed_matches(path: Path) -> dict[str, str]:
    """The first matches of a topology, once a person has confirmed them.

    Args:
        path: The topology file.

    Returns:
        Each hand-written name or site code, by the HID it matches; none
        while the matches file is missing or not confirmed.

    Raises:
        TopologyError: If the matches file is not valid, or matches one HID
            twice.
    """
    matches = _matches(path)
    if not (matches and matches.confirmed):
        return {}
    pairs = [*(matches.devices or {}).items(), *(matches.sites or {}).items()]
    twice = sorted(h for h, n in Counter(h for _, h in pairs).items() if n > 1)
    if twice:
        source = matches_path(path)
        raise TopologyError(f"{source}: matched twice: {', '.join(twice)}")
    return {hid: name for name, hid in pairs}


def unconfirmed(path: Path) -> str | None:
    """A warning while the first matches of a topology wait for a person.

    Args:
        path: The topology file.

    Returns:
        The warning, or None when there is no matches file or it is
        confirmed.

    Raises:
        TopologyError: If the matches file is not valid.
    """
    matches = _matches(path)
    if matches is None or matches.confirmed:
        return None
    return (
        f"warning: the first matches in {matches_path(path)} are not confirmed: "
        "check each, then set confirmed: true"
    )


class SavedKeys:
    """How saved state names the records of one topology."""

    def __init__(
        self,
        topology: Topology,
        matched: Mapping[str, str] | None = None,
        fixed: Iterable[Link] = (),
    ) -> None:
        """Index a topology's keys, and every key they had before.

        Args:
            topology: The topology, as loaded.
            matched: Confirmed matches (D-07): a hand-written device's name or
                site's code, by the HID it was matched to.
            fixed: The links of the topology with the accepted fixes applied:
                a link that only a fix moved or added is indexed too.
        """
        matched = matched or {}
        self._keys: dict[str, dict[str, str]] = {k: {} for k in KINDS}
        self._names: dict[str, dict[str, str]] = {k: {} for k in KINDS}
        self._devices: dict[str, str] = {}
        """A device's key from before, by the one now."""
        self._links: dict[str, str] = {}
        """A link's or port channel's id from before, by the one now."""
        older: dict[str, dict[str, set[str]]] = {k: {} for k in KINDS}
        for r in [*topology.devices, *topology.sites, *topology.transports]:
            kind = type(r).__name__.lower()
            name = record_name(kind, vars(r))
            key = record_key(r)
            was = {name, key, *(r.replaces if isinstance(r, Device) else [])}
            # A match follows its HID to the hardware that replaced it.
            was |= {matched[k] for k in was if k in matched}
            self._keys[kind][name] = key
            self._names[kind][key] = name
            older[kind][name] = was
        # A key some record holds now stays its own: only the others move.
        for kind, records in older.items():
            now = set(self._names[kind])
            for name, was in records.items():
                for k in was - now:
                    self._names[kind].setdefault(k, name)
                    if kind == "device":
                        self._devices.setdefault(k, self._keys[kind][name])
        links = [*topology.links, *topology.lags]
        ids = {link.id for link in links}
        links += [link for link in fixed if link.id not in ids]
        ids |= {link.id for link in links}
        for link in links:
            for old in _older_ids(link, older["device"], older["transport"]):
                if old not in ids:
                    self._links.setdefault(old, link.id)

    def key(self, kind: str, name: str) -> str:
        """What saved state writes for a record.

        Args:
            kind: The record's kind, such as ``device`` or ``link``.
            name: The record's name; a site's code; a link's id.

        Returns:
            The key of a device, site, or transport; anything else as it is.
        """
        return self._keys.get(kind, {}).get(name, name)

    def name(self, kind: str, key: str) -> str:
        """The record that saved state names, as the rest of Sunstone names it.

        Args:
            kind: The record's kind, such as ``device`` or ``link``.
            key: What was saved: a key, a key from before, or a link's id.

        Returns:
            The name of a device or transport, a site's code, or a link's or
            port channel's id now; anything not known as it is.
        """
        if kind in ("link", "lag"):
            return self._links.get(key, key)
        return self._names.get(kind, {}).get(key, key)

    def problem(self, problem: str) -> str:
        """A saved problem's id now, with its device or link moved.

        Args:
            problem: Its id, such as ``outage:KEY`` or ``down:LINK``.

        Returns:
            The id with its device's key or its link's id now.
        """
        kind, _, rest = problem.partition(":")
        if not rest:
            return problem
        return f"{kind}:{self._devices.get(rest) or self.name('link', rest)}"

    def finding(self, finding: str) -> str:
        """A saved discovery finding's id now, with its link moved.

        A finding names a device by its name, as discovery does, so only a
        link moves.

        Args:
            finding: Its id, such as ``not-seen:LINK`` or ``leaf:LINK--LINK``.

        Returns:
            The id with its link's id now.
        """
        kind, _, rest = finding.partition(":")
        parts = rest.split("--")
        if kind == "leaf" and len(parts) == 4:
            pair = ("--".join(parts[:2]), "--".join(parts[2:]))
            return "leaf:" + "--".join(sorted(self.name("link", i) for i in pair))
        return f"{kind}:{self.name('link', rest)}" if rest else finding


def relinked(link: Link, to: Callable[[str, str], str]) -> Link:
    """A link with each end's device or transport turned.

    Args:
        link: A link, as a fix keeps it.
        to: ``SavedKeys.key`` to write it, or ``SavedKeys.name`` to read it.

    Returns:
        A new link, by what ``to`` gives; its id is worked out again.
    """
    data = link.model_dump(exclude_computed_fields=True)
    for end in (data["a"], data["b"]):
        for kind in ("device", "transport"):
            if kind in end:
                end[kind] = to(kind, end[kind])
    return Link.model_validate(data)


End = Endpoint | LagEnd | TransportEnd | ExternalEnd


def _older_ids(
    link: Link | Lag,
    devices: Mapping[str, set[str]],
    transports: Mapping[str, set[str]],
) -> Iterator[str]:
    """Every id a link may have been saved under: each end by each key it
    had, by today's rule and as 0.15.0 wrote it."""
    ends: tuple[End, End] = (link.a, link.b)
    names = [_name(e) for e in ends]
    choices = [
        (transports if isinstance(e, TransportEnd) else devices).get(n, {n})
        for e, n in zip(ends, names, strict=True)
    ]
    for picked in product(*choices):
        by = dict(zip(names, picked, strict=True))
        yield link_id(link, by, by)
        yield "--".join(sorted(_written(e, by) for e in ends))


def _name(end: End) -> str:
    """The device or transport at a link's end; empty for an external node."""
    if isinstance(end, Endpoint | LagEnd):
        return end.device
    return end.transport if isinstance(end, TransportEnd) else ""


def _written(end: End, by: Mapping[str, str]) -> str:
    """A link's end as 0.15.0 wrote it in the link's id, by the keys given."""
    if isinstance(end, Endpoint | LagEnd):
        return f"{by[end.device]}:{end.interface}"
    if isinstance(end, TransportEnd):
        return f"transport:{by[end.transport]}"
    return end_key(end)
