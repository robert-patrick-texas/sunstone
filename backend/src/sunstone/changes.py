"""Fixes accepted into the documentation: Sunstone's change set.

Discovery offers a fix for each finding it can (``discovery.Fix``): move a
link's end to where its cable is seen, add a cable no one documented,
retire a link no one sees, or document what a circuit shows. Someone
reviews it, seeing what Live reads on the ports involved now and what the
change would do to redundancy and to the problems there are now, and
accepts it, with their name and a note.

Accepted fixes make up the change set: the documentation as Sunstone shows
it is the topology file with every change applied in turn, so every view,
problem, and discovery run follows the fixed documentation. The file is
left as it is; the changes are kept beside it in a JSON file, rewritten
whole on each change, until there is a real source of truth to send them
to. A change can be reverted, unless a later one depends on it.

A finding can be marked expected instead, with a note saying why: a link
LLDP cannot see across a media converter, a lab port. That changes no
link, so it is kept in the change set as a change of kind ``expect``, and
discovery sets the finding aside (``discovery.expecting``).
"""

import json
import os
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Self

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from sunstone.discovery import Finding, Fix
from sunstone.keys import SavedKeys, relinked
from sunstone.live import InterfaceState
from sunstone.loader import problems
from sunstone.model import Link, Topology, device_ends, lag_members, link_id
from sunstone.problems import Note, PersonName


class ChangesError(Exception):
    """The changes file cannot be read, or its changes do not apply to the topology."""


class ChangeConflict(Exception):
    """A change does not apply to the documentation as it is."""


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ChangeIn(_Record):
    """A fix someone accepts: the finding it fixes, as of the latest run."""

    finding: str
    note: Note = ""
    by: PersonName
    expect: bool = False
    """Mark the finding expected rather than fix it; that needs a note."""

    @model_validator(mode="after")
    def _explained(self) -> Self:
        if self.expect and not self.note:
            raise ValueError("Say why it is expected")
        return self


class Change(_Record):
    """A fix accepted into the documentation."""

    id: str
    finding: str
    title: str
    """The finding's title when it was fixed."""
    fix: Fix
    note: str
    by: str
    at: datetime


class ChangeSet(_Record):
    """Every change accepted, newest first."""

    changes: list[Change]


class _File(_Record):
    changes: list[Change] = []
    """Oldest first, the order they apply in."""


class PortNow(_Record):
    """A port a fix takes out of the documentation or puts in, as Live reads it now."""

    device: str
    interface: str
    reading: InterfaceState | None = None
    """None if its device is not monitored, or not answering."""


class Review(_Record):
    """What accepting a fix would do, worked out against the network now."""

    finding: Finding
    removes: list[PortNow]
    """Ports the documentation would no longer have a link on."""
    adds: list[PortNow]
    """Ports it would have a link on."""
    exposed: dict[str, list[str]]
    """Devices the documentation would leave depending on a single device to
    reach the core, with the devices on the way, core side first."""
    restored: list[str]
    """Devices it would no longer leave depending on one."""
    cut_off: list[str]
    """Devices it would no longer join to the core at all."""
    cleared: list[str]
    """Problems there are now that it would clear, by title."""
    raised: list[str]
    """Problems it would raise now, by title."""
    involved: list[PortNow] = []
    """For marking it expected, which changes no link: the ports the
    finding is about, as Live reads them now."""


def applied(topology: Topology, fixes: list[Fix]) -> Topology:
    """The documentation with fixes applied in turn.

    Args:
        topology: The documentation to start from.
        fixes: The fixes, oldest first.

    Returns:
        The documentation as changed: a moved link stays where it was in the
        list of links, and an added one goes at the end; a port channel
        whose last member is retired, or moved off it, goes with it. A fix
        changes only a link's ends and what it shows, so what an override
        set on the link as discovery saw it stays out of the documentation.

    Raises:
        ChangeConflict: If a fix's link is no longer documented, or the
            fixes would leave the documentation invalid (two links on one
            port, say).
    """
    if not fixes:
        return topology
    links = list(topology.links)
    devices, transports = topology.device_keys, topology.transport_keys

    def key(link: Link) -> str:
        """A link's id by the topology's keys; one outside it by its names."""
        return link_id(link, devices, transports)

    for fix in fixes:
        if fix.before is None:
            if fix.after is not None:
                links.append(fix.after)
            continue
        was = key(fix.before)
        at = next((i for i, ln in enumerate(links) if key(ln) == was), None)
        if at is None:
            raise ChangeConflict(
                f"{fix.summary}: the link {fix.before.id} is no longer documented"
            )
        if fix.after is None:
            del links[at]
        else:
            links[at] = Link.model_validate(
                {
                    **{k: getattr(links[at], k) for k in Link.model_fields},
                    "a": fix.after.a,
                    "b": fix.after.b,
                    "neighbors": fix.after.neighbors,
                }
            )
    in_lag = lag_members(links)
    lags = [lag for lag in topology.lags if (lag.a.device, lag.a.interface) in in_lag]
    try:
        return Topology.model_validate({**dict(topology), "links": links, "lags": lags})
    except ValidationError as e:
        raise ChangeConflict("; ".join(problems(e))) from e


def expected(changes: list[Change]) -> set[str]:
    """The findings marked expected.

    Args:
        changes: The change set.

    Returns:
        Their ids.

    Raises:
        None
    """
    return {c.finding for c in changes if c.fix.kind == "expect"}


def ports(link: Link | None) -> list[tuple[str, str]]:
    """A link's ports, as (device, interface) pairs.

    Args:
        link: The link, or None.

    Returns:
        Its A end, then its B end if that is a device's; none for no link.

    Raises:
        None
    """
    if link is None:
        return []
    return [(e.device, e.interface) for e in device_ends(link)]


class ChangeStore:
    """The change set for one topology, in a JSON file created on first change."""

    def __init__(self, path: Path, keys: SavedKeys | None = None) -> None:
        """Use a changes file.

        Args:
            path: The JSON file.
            keys: How the file names the topology's records (SI-01); none
                for by name.

        Raises:
            ChangesError: If the file exists but cannot be read.
        """
        self.path = path
        self._keys = keys
        self.lock = RLock()
        """Held while the change set, the overrides, and what is worked out
        from them change."""
        self._changes = self._read()

    def changes(self) -> list[Change]:
        """Every change, oldest first, the order they apply in.

        Returns:
            The changes.

        Raises:
            None
        """
        return list(self._changes)

    def save(self, changes: list[Change]) -> None:
        """Replace the change set.

        Args:
            changes: Every change, oldest first.

        Raises:
            OSError: If the file cannot be written.
        """
        temporary = self.path.with_name(f".{self.path.name}.tmp")
        saved = (
            [_rekeyed(c, self._keys.key) for c in changes] if self._keys else changes
        )
        # Without link ids, which are worked out from the ends.
        body = _File(changes=saved).model_dump(
            mode="json", exclude_computed_fields=True
        )
        temporary.write_text(json.dumps(body, indent=1), encoding="utf-8")
        os.replace(temporary, self.path)
        self._changes = list(changes)

    def _read(self) -> list[Change]:
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return []
        except OSError as e:
            raise ChangesError(f"{self.path}: {e}") from e
        try:
            found = _File.model_validate_json(raw).changes
        except ValidationError as e:
            raise ChangesError(f"{self.path}: {e}") from e
        if not (keys := self._keys):
            return found
        return [
            _rekeyed(c, keys.name).model_copy(
                update={"finding": keys.finding(c.finding)}
            )
            for c in found
        ]


def _rekeyed(change: Change, to: Callable[[str, str], str]) -> Change:
    """A change with the ends of its fix's links turned (SI-01)."""
    fix = change.fix
    update = {
        side: relinked(link, to)
        for side in ("before", "after")
        if (link := getattr(fix, side)) is not None
    }
    return change.model_copy(update={"fix": fix.model_copy(update=update)})


def new_change(finding: Finding, fix: Fix, change: ChangeIn, at: datetime) -> Change:
    """Record a fix someone accepts.

    Args:
        finding: The finding it fixes.
        fix: The fix the finding offers.
        change: Who accepts it, and their note.
        at: When.

    Returns:
        The change, with a new id.

    Raises:
        None
    """
    return Change(
        id=uuid.uuid4().hex[:12],
        finding=finding.id,
        title=finding.title,
        fix=fix,
        note=change.note,
        by=change.by,
        at=at,
    )
