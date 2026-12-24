"""HTTP API, plus the built web UI served from the same origin."""

import gzip
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import cached_property
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.types import Scope

from sunstone.across import Across, Before, Failing, LayeredWhatIf, RiskReport
from sunstone.cabling import Beyond, Cabling
from sunstone.changes import (
    Change,
    ChangeConflict,
    ChangeIn,
    ChangesError,
    ChangeSet,
    ChangeStore,
    PortNow,
    Review,
    applied,
    expected,
    new_change,
    ports,
)
from sunstone.discovery import (
    EXPECTABLE,
    Comparison,
    Finding,
    Fix,
    NeighborRules,
    PortRule,
    SimulatedDiscovery,
    expecting,
)
from sunstone.discovery_log import DiscoveryLog
from sunstone.geocoding import (
    Address,
    Geocoded,
    Geocoder,
    GeocodingError,
    GeocodingServices,
    NoService,
    web_getter,
)
from sunstone.handover import (
    Handover,
    HandoverList,
    HandoverStore,
    IncidentLine,
    SignOff,
    SignOffIn,
    handover_id,
    last_change,
    next_change,
    outages,
    shift_changes,
    shown_in,
    summary,
)
from sunstone.impact import Failures, Network
from sunstone.incidents import (
    CloseIn,
    Incident,
    IncidentIn,
    IncidentList,
    IncidentNote,
    IncidentNoteIn,
    IncidentRefused,
    IncidentReport,
    IncidentStore,
    JoinIn,
    Recorded,
    member,
    report,
    summary_of,
    timeline,
)
from sunstone.keys import SavedKeys, confirmed_matches
from sunstone.layouts import (
    MAX_NAME,
    LayoutIn,
    LayoutStore,
    LayoutStoreFull,
    LayoutSummary,
    SavedLayout,
)
from sunstone.live import (
    DeviceHistory,
    EventLog,
    NetworkState,
    StateEvent,
    StateSource,
)
from sunstone.loader import load_topology
from sunstone.model import Topology, cabled, device_ends
from sunstone.monitor import POLL, Monitor
from sunstone.oncall import (
    DEFAULT_URGENCY,
    Cover,
    CoverIn,
    DatedProblem,
    Directory,
    HandoverTimes,
    OnCall,
    Ownership,
    Page,
    PageIn,
    RoutedProblemList,
    already_on,
    escalation,
    load_directory,
    on_call,
    ownership,
)
from sunstone.operations import (
    OperationsFull,
    OperationsStore,
    ShiftNote,
    ShiftNoteIn,
    Window,
    WindowIn,
    accounted_for,
    event_planned,
)
from sunstone.overrides import (
    SHOWN_ONLY,
    SINGLE,
    Excepted,
    ExceptIn,
    Override,
    OverrideIn,
    OverrideList,
    OverrideNow,
    OverrideRefused,
    OverrideStore,
    RenewIn,
    Rule,
    RuleIn,
    RuleNow,
    RulePreview,
    Stamp,
    WithdrawIn,
    apply,
    check,
    lines,
    new_override,
    new_rule,
    preview,
    rule_lines,
    same,
    same_rule,
)
from sunstone.ports import name_key
from sunstone.problems import Ack, AckIn, Problem
from sunstone.settings import GeocodingSettings, UpdateSettings
from sunstone.simulate import SimulatedState, monitored
from sunstone.status import StatusReport, needing, resources_needing
from sunstone.update.releases import Getter
from sunstone.zones import DEFAULT_TIME_ZONE, known_zone

NameParam = Annotated[str, PathParam(min_length=1, max_length=MAX_NAME)]
HANDOVER_GRACE = timedelta(minutes=1)


def _now() -> datetime:
    return datetime.now(UTC)


def _ready(request: Request, body: bytes, gzipped: bytes) -> Response:
    """JSON made ahead, sent compressed when the client takes gzip."""
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(
            gzipped,
            media_type="application/json",
            headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"},
        )
    return Response(body, media_type="application/json")


class VersionInfo(BaseModel):
    """Which release of Sunstone is serving."""

    version: str


class TimeZoneInfo(BaseModel):
    """The master zone: every time is shown in it, to everybody."""

    time_zone: str
    """An IANA name, such as ``America/New_York``."""


class WhatIfQuestion(BaseModel):
    """Devices, sites, links, and carriers to suppose failed, and the moment
    whose live state to start from (none for the healthy network)."""

    model_config = ConfigDict(extra="forbid")

    failures: list[Failing]
    at: datetime | None = None


@dataclass(frozen=True)
class Files:
    """Where the server keeps what people save, and the on-call directory;
    None for a file beside the topology, such as ``small.layouts.json`` for
    ``small.yaml``."""

    layouts: Path | None = None
    operations: Path | None = None
    """Maintenance windows, acknowledgements, pages, covers, and shift notes."""
    changes: Path | None = None
    """Fixes accepted into the documentation."""
    overrides: Path | None = None
    """Sunstone's own exceptions to what the topology says."""
    handovers: Path | None = None
    """Handovers saved at shift changes."""
    incidents: Path | None = None
    """Incidents, their notes, and their postmortems."""
    oncall: Path | None = None
    """Teams, rotations, and what they own. Beside the topology
    (``small.oncall.yaml``) it is optional; named here, it must exist."""

    def path(self, topology_path: Path, kind: str) -> Path:
        """The file for one kind of data.

        Args:
            topology_path: The topology file.
            kind: ``layouts``, ``operations``, ``changes``, ``overrides``,
                ``handovers``, ``incidents``, or ``oncall``.

        Returns:
            The file given for it, or one beside the topology.

        Raises:
            None
        """
        given = {
            "layouts": self.layouts,
            "operations": self.operations,
            "changes": self.changes,
            "overrides": self.overrides,
            "handovers": self.handovers,
            "incidents": self.incidents,
        }.get(kind, self.oncall)
        suffix = "yaml" if kind == "oncall" else "json"
        return given or topology_path.with_name(f"{topology_path.stem}.{kind}.{suffix}")


@dataclass(frozen=True)
class _Documented:
    """The network as documented now, with the changes accepted, and
    everything worked out from it."""

    topology: Topology
    network: Network
    owners: Ownership | None
    state: StateSource
    monitor: Monitor
    across: Across
    log: DiscoveryLog
    stop: threading.Event
    """Set to stop working ahead for this version of the documentation."""
    fixed: Topology
    """The documentation with its fixes, before the overrides."""
    rules: NeighborRules
    """What discovery takes from the overrides."""
    overrides: list[OverrideNow]
    """Every override not withdrawn, oldest first, as it stood when this
    was worked out."""
    ruled: list[RuleNow]
    """Every rule not withdrawn, oldest first, as it stood then."""

    @cached_property
    def topology_json(self) -> bytes:
        """The topology as JSON, made once: it runs to megabytes."""
        return self.topology.model_dump_json().encode()

    @cached_property
    def topology_gzipped(self) -> bytes:
        """The same, compressed."""
        return gzip.compress(self.topology_json, compresslevel=6)

    def expiring(self) -> datetime | None:
        """When the first override or rule that applies expires.

        Returns:
            The moment; None if none that applies has an expiry.

        Raises:
            None
        """
        return min(
            (
                o.expires
                for o in [*self.overrides, *self.ruled]
                if o.state == "active" and o.expires is not None
            ),
            default=None,
        )


class _WebFiles(StaticFiles):
    """The built web UI. The theme files keep their names from release to
    release, unlike the rest of it, so the browser asks each time whether one
    changed: it never mixes the files of two releases."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Answer as usual, with ``no-cache`` on what is under ``themes/``."""
        response = await super().get_response(path, scope)
        if path.startswith("themes/"):
            response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(
    topology_path: Path,
    web_dir: Path | None = None,
    files: Files | None = None,
    state_source: StateSource | None = None,
    warm: bool = True,
    now: Callable[[], datetime] = _now,
    time_zone: str = DEFAULT_TIME_ZONE,
    geocoding: GeocodingSettings | None = None,
    fetch: Getter | None = None,
) -> FastAPI:
    """Build the app around one topology file, loaded once at startup.

    The documentation served is the topology file with the fixes accepted
    into it applied, and everything follows it; accepting or reverting one
    works everything out again.

    Args:
        topology_path: Topology YAML file to serve.
        web_dir: Built frontend to serve at ``/``, or None for API only
            (the Vite dev server serves the UI during development).
        files: Where saved layouts, operations, changes, and handovers go,
            and the on-call directory is, or None for files beside the
            topology.
        state_source: Where live state comes from, or None for simulated
            state (there are no real sources yet), which acts out planned
            maintenance and follows the simulated network's real cabling.
            Discovery is simulated either way, answering for the devices
            this source finds up. A source given is kept when the
            documentation changes; the simulated one is made again.
        warm: Work out the day's events and the present moment in the
            background at startup, and each new moment as it begins while
            anyone is watching, so viewers do not wait; and save each
            handover as its shift changes, rather than when next asked for.
        now: The clock: what time it is, for everything that follows the
            present. A test gives one that starts at a moment it chose, so
            the simulated network is the same on every run.
        time_zone: The master zone, an IANA name: the browser shows every
            time in it, and the handover and incident messages are written
            in it. On-call rotations and shift changes that name no zone of
            their own change in it.
        geocoding: Which services find a site's position online, or None
            for none.
        fetch: How the server fetches their answers, or None for HTTPS
            with the host's CA bundle and ``HTTPS_PROXY``. A test gives a
            fake, so no test reaches the network.

    Returns:
        The FastAPI application.

    Raises:
        TopologyError: If the topology file is missing or invalid.
        OperationsError: If the operations file exists but cannot be read.
        ChangesError: If the changes file exists but cannot be read, or its
            changes no longer apply to the topology file.
        HandoverError: If the saved handovers file exists but cannot be read.
        IncidentError: If the incidents file exists but cannot be read.
        DirectoryError: If the on-call directory is invalid, or was named
            and is missing.
        ValueError: If ``time_zone`` is not a known zone.
    """
    known_zone(time_zone)
    geocoder = Geocoder(geocoding or GeocodingSettings(), fetch or web_getter())
    # Handlers below call the moment they read ``now``, so the clock itself
    # goes by another name.
    clock = now
    base = load_topology(topology_path)
    files = files or Files()
    oncall_path = files.path(topology_path, "oncall")
    directory: Directory | None = (
        load_directory(oncall_path, base, time_zone)
        if files.oncall or oncall_path.exists()
        else None
    )
    times = directory.handovers if directory else None
    handovers = HandoverStore(files.path(topology_path, "handovers"))
    matched = confirmed_matches(topology_path)
    changes_path = files.path(topology_path, "changes")
    # A fix's links name only devices and transports, so the keys of the
    # documentation read them. Saved state may name a link that only a fix
    # moved or added, so the other stores take the fixed links' keys too.
    fixes = ChangeStore(changes_path, SavedKeys(base, matched)).changes()
    try:
        fixed = applied(base, [c.fix for c in fixes])
    except ChangeConflict as e:
        raise ChangesError(
            f"{changes_path}: a change no longer applies to {topology_path.name}: {e}"
        ) from e
    keys = SavedKeys(base, matched, fixed.links)
    incidents = IncidentStore(files.path(topology_path, "incidents"), keys)
    store = LayoutStore(files.path(topology_path, "layouts"), keys)
    changes = ChangeStore(changes_path, keys)
    overrides = OverrideStore(files.path(topology_path, "overrides"), keys)
    # Overrides that no longer apply are kept, and say so.
    overridden = apply(fixed, overrides.overrides(), clock(), overrides.rules())
    topology = overridden.topology
    operations = OperationsStore(
        files.path(topology_path, "operations"), Network(topology), keys
    )
    # The simulated network is cabled a little differently from its
    # documentation, and stays so however the documentation changes.
    watched = set(monitored(base))
    cabling = Cabling(cabled(base), watched=watched)
    # And what circuits and links beyond our devices really show.
    beyond = Beyond(base, watched=watched)

    def build(
        documented: Topology,
        rules: NeighborRules,
        fixed: Topology | None = None,
        standing: list[OverrideNow] | None = None,
        ruled: list[RuleNow] | None = None,
    ) -> _Documented:
        """Work out everything that follows the documentation, with the
        overrides applied (``fixed`` is it before them), and the rules
        discovery takes from them."""
        network = Network(documented)
        real = cabling.documenting(cabled(documented))
        state = state_source or SimulatedState(
            documented, plans=operations, cabling=real
        )
        monitor = Monitor(network, state, clock)
        return _Documented(
            topology=documented,
            network=network,
            owners=ownership(directory, documented) if directory else None,
            state=state,
            monitor=monitor,
            across=monitor.across,
            log=DiscoveryLog(
                documented,
                SimulatedDiscovery(documented, real, state, beyond),
                state,
                rules,
                clock,
            ),
            stop=threading.Event(),
            fixed=fixed or documented,
            rules=rules,
            overrides=standing or [],
            ruled=ruled or [],
        )

    def start(d: _Documented) -> None:
        """Work ahead in the background, unless asked not to: the day's events
        and the present first, then discovery's day, then each new moment
        and run as it comes."""
        if not warm:
            return

        def warm_up() -> None:
            d.across.risks()
            d.monitor.warm()
            d.log.warm()

        threading.Thread(target=warm_up, name="warm", daemon=True).start()
        threading.Thread(
            target=d.monitor.keep_ahead, args=(d.stop,), name="ahead", daemon=True
        ).start()
        threading.Thread(
            target=d.log.keep_up, args=(d.stop,), name="discovery", daemon=True
        ).start()
        if times is not None:
            threading.Thread(
                target=keep_handing_over,
                args=(times, d.stop),
                name="handover",
                daemon=True,
            ).start()

    def keep_handing_over(times: HandoverTimes, stop: threading.Event) -> None:
        """Save each handover as its shift changes, those missed first."""
        while not stop.is_set():
            hand_over()
            now = clock()
            if stop.wait((next_change(times, now) - now).total_seconds() + 1):
                return

    docs = build(topology, overridden.rules, fixed, overridden.now, overridden.ruled)

    def document(
        changed: list[Change] | None = None,
        made: list[Override] | None = None,
        ruled: list[Rule] | None = None,
    ) -> None:
        """Keep a new change set, or new overrides or rules, and follow the
        documentation they make; with none, follow the overrides and rules
        that apply now."""
        nonlocal docs
        fixed = (
            docs.fixed if changed is None else applied(base, [c.fix for c in changed])
        )
        over = apply(
            fixed,
            overrides.overrides() if made is None else made,
            clock(),
            overrides.rules() if ruled is None else ruled,
        )
        fresh = build(over.topology, over.rules, fixed, over.now, over.ruled)
        if changed is not None:
            changes.save(changed)
        if made is not None or ruled is not None:
            overrides.save(made, ruled)
        operations.network = fresh.network
        old, docs = docs, fresh
        old.stop.set()
        start(fresh)

    def documented() -> _Documented:
        """The documentation in effect: worked out again first if an
        override has expired since it was."""
        d = docs
        due = d.expiring()
        if due is None or due > clock():
            return d
        with changes.lock:
            if docs is d:
                document()
            return docs

    app = FastAPI(title="Sunstone")
    # The topology file as read, which sunstone check reports on.
    app.state.topology = base
    # Topology and state run to megabytes for large networks and compress well.
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.get("/api/version")
    def get_version() -> VersionInfo:
        """Return the version serving, which self-update waits for after a restart."""
        return VersionInfo(version=version("sunstone"))

    @app.get("/api/time-zone")
    def get_time_zone() -> TimeZoneInfo:
        """Return the master zone, which the browser shows every time in."""
        return TimeZoneInfo(time_zone=time_zone)

    @app.get("/api/topology", response_model=Topology)
    def get_topology(request: Request) -> Response:
        """Return the whole topology, as documented with the changes accepted,
        with each site's position on the map."""
        d = documented()
        return _ready(request, d.topology_json, d.topology_gzipped)

    @app.get("/api/geocoding")
    def get_geocoding() -> GeocodingServices:
        """Return which services find a site's position online."""
        return geocoder.services()

    @app.post("/api/geocoding")
    def post_geocoding(address: Address) -> Geocoded:
        """Find positions for an address with the service for it: the Census
        Bureau's for a US address, when it is on; else Nominatim.

        Answers 409 when no service is on for the address, and 502 when the
        service fails or does not answer in time.
        """
        try:
            return geocoder.find(address)
        except NoService as e:
            raise HTTPException(409, str(e)) from e
        except GeocodingError as e:
            raise HTTPException(502, str(e)) from e

    def in_history(at: datetime, now: datetime) -> datetime:
        """Check that a requested moment is one the source keeps, and give
        it in UTC."""
        if at.tzinfo is None:
            raise HTTPException(
                422, "Give the time with a zone, as in 2026-10-27T15:00Z"
            )
        retention = documented().state.retention
        if not now - retention <= at <= now:
            hours = retention.total_seconds() / 3600
            raise HTTPException(
                422, f"The time must be within the last {hours:g} hours"
            )
        return at.astimezone(UTC)

    def moment_at(d: _Documented, at: datetime | None) -> datetime:
        """The moment asked for, or the present one."""
        return d.monitor.now() if at is None else in_history(at, clock())

    @app.get("/api/state", response_model=NetworkState)
    def get_state(request: Request, at: datetime | None = None) -> Response:
        """Return the state of everything monitored, as of now or an earlier moment.

        The present is rounded down to the polling interval, and each moment
        is served from one cached, already compressed copy.
        """
        d = documented()
        when = moment_at(d, at)
        moment = d.monitor.moment(when)
        if at is None:
            clear(d, {p.id for p in moment.problems.problems}, when)
        return _ready(request, moment.body, moment.gzipped)

    @app.get("/api/problems")
    def get_problems(at: datetime | None = None) -> RoutedProblemList:
        """Return the problems in the state as of now or an earlier moment,
        with when each began, the maintenance that accounts for it, who is on
        it, the team that owns it, and where its page stands.

        Pass the ``generated_at`` of the state being shown, so the two match.
        """
        d = documented()
        return routed(d, moment_at(d, at))

    @app.get("/api/status")
    def get_status(at: datetime | None = None) -> StatusReport:
        """Return whether the whole network and each named network, and
        their regions, sites, and locations, are operational, degraded, or
        offline, now or at an earlier moment, with why.

        Pass the ``generated_at`` of the state being shown, so the two match.
        """
        d = documented()
        return d.monitor.moment(moment_at(d, at)).status

    def routed(d: _Documented, when: datetime) -> RoutedProblemList:
        """The problems at a moment, each with the maintenance that accounts
        for it, who is on it, the team that owns it, and its page."""
        moment = d.monitor.moment(when)
        onsets = d.monitor.onsets(when)
        found = moment.problems
        windows = [w for w in operations.windows() if w.start <= when < w.end]
        # The present is rounded down; acknowledgements made since still count.
        now = clock()
        as_of = now if now - when < POLL else when
        acks = {a.problem: a for a in operations.acks() if a.active(as_of)}
        pages = {pg.problem: pg for pg in operations.pages() if pg.active(as_of)}
        covers = operations.covers()
        problems = []
        for p in found.problems:
            team_id = d.owners.owner(p.target) if d.owners else None
            team = directory.team(team_id) if directory and team_id else None
            page = pages.get(p.id)
            ack = acks.get(p.id)
            routed = {
                "planned": accounted_for(p, windows, d.network),
                "ack": ack,
                "team": team_id,
                "urgency": (
                    directory.urgency_of(p.kind)
                    if directory
                    else DEFAULT_URGENCY[p.kind]
                ),
                "paging": escalation(page, team, ack, covers, as_of)
                if page and team
                else None,
                "incident": in_incident.number
                if (in_incident := incidents.containing(p.id))
                else None,
                "networks": moment.fixing.get(p.id, []),
                **dict(onsets.problems[p.id]),
            }
            problems.append(DatedProblem.model_validate({**dict(p), **routed}))
        return RoutedProblemList(
            at=found.at,
            history_since=onsets.since,
            wrong=onsets.wrong,
            problems=problems,
        )

    @app.post("/api/impact")
    def post_impact(question: WhatIfQuestion) -> LayeredWhatIf:
        """Return what failing some devices, sites, links, and carriers'
        circuits would do: which devices they would cut off from the core or
        leave without redundancy, and what they would do to the whole
        network and each named network."""
        d = documented()
        failures = d.across.failures_of(question.failures)
        if question.at is None:
            return d.across.what_if(failures, None)
        when = moment_at(d, question.at)
        moment = d.monitor.moment(when)
        return d.across.what_if(failures, Before(moment.failures, moment.tunnels), when)

    @app.get("/api/risks")
    def get_risks(at: datetime | None = None) -> RiskReport:
        """Return each named network's shared risks: the devices, links, and
        carriers beneath it whose failure alone would take two or more of
        its tunnels, worked out on the network as documented; or, with
        ``at``, on top of what is down at that moment, where a risk only
        then is new."""
        d = documented()
        if at is None:
            return d.across.risks()
        when = moment_at(d, at)
        moment = d.monitor.moment(when)
        found = d.across.risks(moment.failures, moment.tunnels)
        return found.model_copy(update={"at": when})

    @app.get("/api/events")
    def get_events() -> EventLog:
        """Return the changes the source saw over its whole history."""
        d = documented()
        now = clock()
        since = now - d.state.retention
        return EventLog(since=since, until=now, events=events_of(d, since, now))

    def events_of(d: _Documented, since: datetime, now: datetime) -> list[StateEvent]:
        """The source's events, each marked planned if maintenance accounts for it."""
        events = d.state.events(since, now)
        work = {at: operations.planned_at(at) for at in {e.at for e in events}}
        return [
            e.model_copy(update={"planned": event_planned(e, work[e.at], d.network)})
            for e in events
        ]

    @app.get("/api/handover")
    def get_handover(hours: Annotated[int, Query(ge=1, le=24)] = 12) -> Handover:
        """Return what the incoming shift needs to know about the last hours:
        what is wrong now and who is on it, outages that began or ended,
        pages and acknowledgements made, maintenance done, open, and coming,
        fixes recorded, discovery findings first seen, who is on call, and
        the notes written since the last shift change."""
        now = clock()
        return handover_of(documented(), now - timedelta(hours=hours), now, live=True)

    def handover_of(
        d: _Documented, since: datetime, until: datetime, live: bool
    ) -> Handover:
        """The handover of a span ending now, or at a shift change, as
        everything stood then."""
        events = events_of(d, clock() - d.state.retention, until)
        when = d.monitor.now() if live else until
        problems = routed(d, when).problems
        if live:
            clear(d, {p.id for p in problems}, when)

        def made[T: (Ack, Page)](records: list[T]) -> list[T]:
            """Those made in the span, newest first, as they stood at its end."""
            return [
                r.model_copy(update={"cleared_at": None})
                if r.cleared_at and r.cleared_at > until
                else r
                for r in records[::-1]
                if since <= r.at <= until
            ]

        # Now, the notes for the next shift change; at one, those since the last.
        start = last_change(times, until) if live and times else since
        found = discovered(d, until).findings
        return Handover(
            id=None if live else handover_id(until),
            since=since,
            until=until,
            time_zone=time_zone,
            notes=[n for n in operations.notes() if start <= n.at < until],
            problems=[p.undated() for p in problems],
            networks=needing(d.monitor.moment(when).status),
            resources=resources_needing(d.monitor.moment(when).status),
            incidents=[
                line
                for i in incidents.incidents()
                if (line := incident_line(i, since, until))
            ],
            outages=outages(events, d.topology, since),
            pages=made(operations.pages()),
            acks=made(operations.acks()),
            windows=[
                w
                for w in operations.windows()
                if w.end > since and w.start < until + (until - since)
            ],
            changes=[c for c in changes.changes() if since <= c.at <= until][::-1],
            overrides=lines(overrides.overrides(), since, until),
            rules=rule_lines(overrides.rules(), since, until),
            findings=[
                f for f in found if f.first_seen and since <= f.first_seen <= until
            ],
            oncall=on_call(directory, until, operations.covers())
            if directory
            else None,
        )

    def incident_line(
        incident: Incident, since: datetime, until: datetime
    ) -> IncidentLine | None:
        """An incident as a handover of a span lists it: open at its end, or
        dealt with in it; None otherwise."""
        closed = incident.closed.at if incident.closed else None
        if incident.opened_at > until or (closed and closed < since):
            return None
        cleared = incident.cleared_at
        return IncidentLine(
            number=incident.number,
            title=incident.title,
            status="closed"
            if closed and closed <= until
            else "cleared"
            if cleared and cleared <= until
            else "open",
            began=incident.began,
            opened_at=incident.opened_at,
        )

    def hand_over() -> None:
        """Save the handover of each shift change not saved yet, from the
        change before it, while history still covers that whole shift."""
        if times is None:
            return
        with handovers.lock:
            d = documented()
            now = clock()
            # Saved just after the change, a shift as long as history is
            # lacks only the moments it began.
            begins = now - d.state.retention - HANDOVER_GRACE
            for at in shift_changes(times, begins, now):
                since = last_change(times, at)
                if since >= begins and handovers.get(handover_id(at)) is None:
                    handovers.save(handover_of(d, since, at, live=False))

    def current(now: datetime) -> str | None:
        """The id of the handover the shift on now took over with, if saved."""
        if times is None:
            return None
        found = handovers.get(handover_id(last_change(times, now)))
        return found.id if found else None

    @app.get("/api/handovers")
    def list_handovers() -> HandoverList:
        """Return the handovers saved at shift changes, latest first, which
        one the shift on now took over with, and when the shift changes next."""
        hand_over()
        now = clock()
        return HandoverList(
            next=next_change(times, now) if times else None,
            time_zone=times.time_zone if times else None,
            current=current(now),
            handovers=[summary(h) for h in handovers.handovers()],
        )

    @app.get("/api/handovers/{handover_id}")
    def get_saved_handover(handover_id: str) -> Handover:
        """Return a handover saved at a shift change, as it was then, with
        the notes the outgoing shift wrote."""
        hand_over()
        found = handovers.get(handover_id)
        if found is None:
            raise HTTPException(404, f"No handover {handover_id!r}")
        return shown_in(found, time_zone)

    @app.post("/api/handovers/{handover_id}/sign-off", status_code=201)
    def sign_off(handover_id: str, sign: SignOffIn) -> Handover:
        """Sign for the handover the shift on now took over with, having read
        it, saying who took over; it can be signed for once."""
        hand_over()
        now = clock()
        with handovers.lock:
            found = handovers.get(handover_id)
            if found is None:
                raise HTTPException(404, f"No handover {handover_id!r}")
            if found.signed:
                raise HTTPException(409, f"{found.signed.by} signed for it already")
            if handover_id != current(now):
                raise HTTPException(
                    409, "Only the handover of the shift on now can be signed for"
                )
            signed = handovers.sign(handover_id, SignOff(**sign.model_dump(), at=now))
            return shown_in(signed, time_zone)

    def clear(d: _Documented, present: set[str], when: datetime) -> None:
        """End acknowledgements and pages whose problems have cleared, and
        follow incidents' problems, keeping the timeline of each incident
        that just cleared while its record is still there."""
        operations.clear(present, when)
        for number in incidents.clear(present, when):
            cleared = incidents.get(number)
            if cleared:
                incident_report(d, cleared)

    def incident_report(d: _Documented, incident: Incident) -> IncidentReport:
        """An incident with its timeline, which is kept with it."""
        now = clock()
        until = incident.cleared_at or now
        acks, pages, covers = operations.acks(), operations.pages(), operations.covers()
        notified = {}
        for pg in pages:
            team = directory.team(pg.team) if directory else None
            if team:
                ack = next(
                    (a for a in acks if a.problem == pg.problem and a.at >= pg.at),
                    None,
                )
                notified[pg.id] = escalation(pg, team, ack, covers, until).notified
        recorded = Recorded(
            events=events_of(d, now - d.state.retention, now),
            acks=acks,
            pages=pages,
            notified=notified,
            windows=[
                (w, f.devices, f.links)
                for w in operations.windows()
                for f in [d.network.failures_of(w.targets)]
            ],
            changes=changes.changes(),
            people={p.id: p.name for p in directory.people} if directory else {},
            teams={t.id: t.name for t in directory.teams} if directory else {},
        )
        entries = timeline(
            incident, recorded, incidents.kept(incident.number), d.topology, now
        )
        incidents.keep(incident.number, entries)
        return report(incident, entries, time_zone, now)

    def problem_now(d: _Documented, problem_id: str) -> Problem:
        """A problem there is now, or 404."""
        found = d.monitor.moment(d.monitor.now()).problems.problems
        problem = next((p for p in found if p.id == problem_id), None)
        if problem is None:
            raise HTTPException(404, f"No problem {problem_id!r} now")
        return problem

    def an_incident(number: int) -> Incident:
        """An incident, or 404."""
        found = incidents.get(number)
        if found is None:
            raise HTTPException(404, f"No incident {number}")
        return found

    @app.get("/api/incidents")
    def list_incidents() -> IncidentList:
        """Return every incident in a line, newest first."""
        return IncidentList(incidents=[summary_of(i) for i in incidents.incidents()])

    @app.post("/api/incidents", status_code=201)
    def open_incident(incoming: IncidentIn) -> IncidentReport:
        """Open an incident from a problem there is now."""
        d = documented()
        now = clock()
        problem = problem_now(d, incoming.problem)
        events = events_of(d, now - d.state.retention, now)
        try:
            made = incidents.open(
                incoming, member(problem, incoming.by, now, events), now
            )
        except IncidentRefused as e:
            raise HTTPException(409, str(e)) from e
        return incident_report(d, made)

    @app.get("/api/incidents/{number}")
    def get_incident(number: int) -> IncidentReport:
        """Return an incident with its timeline, and its postmortem as a message."""
        return incident_report(documented(), an_incident(number))

    @app.post("/api/incidents/{number}/problems")
    def join_incident(number: int, joining: JoinIn) -> IncidentReport:
        """Add a problem there is now to an incident not yet closed."""
        d = documented()
        an_incident(number)
        now = clock()
        problem = problem_now(d, joining.problem)
        events = events_of(d, now - d.state.retention, now)
        try:
            joined = incidents.join(number, member(problem, joining.by, now, events))
        except IncidentRefused as e:
            raise HTTPException(409, str(e)) from e
        return incident_report(d, joined)

    @app.post("/api/incidents/{number}/notes", status_code=201)
    def note_incident(number: int, note: IncidentNoteIn) -> IncidentNote:
        """Write a note on an incident not yet closed."""
        an_incident(number)
        try:
            return incidents.add_note(number, note, clock())
        except IncidentRefused as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/api/incidents/{number}/close")
    def close_incident(number: int, closing: CloseIn) -> IncidentReport:
        """Close an incident with its postmortem summary."""
        an_incident(number)
        try:
            closed = incidents.close(number, closing, clock())
        except IncidentRefused as e:
            raise HTTPException(409, str(e)) from e
        return incident_report(documented(), closed)

    @app.post("/api/shift-notes", status_code=201)
    def add_note(note: ShiftNoteIn) -> ShiftNote:
        """Write a note for the next shift; it goes with the next handover."""
        try:
            return operations.add_note(note, clock())
        except OperationsFull as e:
            raise HTTPException(409, str(e)) from e

    @app.delete("/api/shift-notes/{note_id}", status_code=204)
    def withdraw_note(note_id: str) -> None:
        """Withdraw a note that has not been handed over yet."""
        found = next((n for n in operations.notes() if n.id == note_id), None)
        if found is None:
            raise HTTPException(404, f"No note {note_id!r}")
        if times is not None and found.at < last_change(times, clock()):
            raise HTTPException(409, "That note has been handed over already")
        operations.delete_note(note_id)

    @app.get("/api/discovery")
    def get_discovery(at: datetime | None = None) -> Comparison:
        """Return the discovery run in effect now, or at an earlier moment,
        compared with the documented links, with when each finding was seen,
        and the findings marked expected set aside.

        Runs come every 15 minutes, and each is compared once for every viewer.
        """
        now = clock()
        return discovered(documented(), now if at is None else in_history(at, now))

    @app.get("/api/history/{device}")
    def get_history(device: str) -> DeviceHistory:
        """Return one device's readings over the source's whole history."""
        now = clock()
        state = documented().state
        history = state.history(device, now - state.retention, now)
        if history is None:
            raise HTTPException(404, f"{device!r} is not monitored")
        return history

    def check_targets(window: WindowIn) -> None:
        """Refuse a window naming devices, sites, or links that do not exist."""
        network = documented().network
        unknown = [
            t.id if t.kind != "links" else ", ".join(t.ids)
            for t in window.targets
            if (t.kind == "device" and t.id not in network.number)
            or (t.kind == "site" and t.id not in network.devices_of)
            or (t.kind == "links" and not set(t.ids) <= network.links.keys())
        ]
        if unknown:
            raise HTTPException(422, f"Not in the topology: {'; '.join(unknown)}")

    def changed_plans() -> None:
        """Planned work changes what the simulator shows, so start afresh."""
        d = documented()
        d.monitor.forget()
        d.log.forget()
        if warm:
            threading.Thread(target=d.log.warm, name="rewarm", daemon=True).start()

    @app.get("/api/maintenance")
    def list_windows() -> list[Window]:
        """List maintenance windows, earliest first."""
        return operations.windows()

    @app.post("/api/maintenance", status_code=201)
    def add_window(window: WindowIn) -> Window:
        """Plan a maintenance window."""
        check_targets(window)
        try:
            saved = operations.save_window(window)
        except OperationsFull as e:
            raise HTTPException(409, str(e)) from e
        changed_plans()
        return saved

    @app.put("/api/maintenance/{window_id}")
    def change_window(window_id: str, window: WindowIn) -> Window:
        """Change a maintenance window."""
        check_targets(window)
        try:
            saved = operations.save_window(window, window_id)
        except KeyError as e:
            raise HTTPException(404, f"No maintenance window {window_id!r}") from e
        changed_plans()
        return saved

    @app.delete("/api/maintenance/{window_id}", status_code=204)
    def delete_window(window_id: str) -> None:
        """Delete a maintenance window."""
        if not operations.delete_window(window_id):
            raise HTTPException(404, f"No maintenance window {window_id!r}")
        changed_plans()

    @app.post("/api/acks", status_code=201)
    def acknowledge(ack: AckIn) -> Ack:
        """Acknowledge a problem there is now, with a note."""
        monitor = documented().monitor
        present = {p.id: p for p in monitor.moment(monitor.now()).problems.problems}
        if ack.problem not in present:
            raise HTTPException(404, f"No problem {ack.problem!r} now")
        title = present[ack.problem].title
        return operations.acknowledge(ack, clock(), title)

    @app.delete("/api/acks", status_code=204)
    def unacknowledge(problem: str) -> None:
        """Withdraw a problem's acknowledgement."""
        if not operations.unacknowledge(problem):
            raise HTTPException(404, f"{problem!r} is not acknowledged")

    def need_directory() -> tuple[Directory, Ownership]:
        """The on-call directory and who owns what, or a 404 saying where it goes."""
        owners = documented().owners
        if directory is None or owners is None:
            raise HTTPException(
                404,
                f"No on-call directory: put one at {oncall_path.name}, "
                "or give --oncall",
            )
        return directory, owners

    @app.get("/api/oncall")
    def get_oncall(at: datetime | None = None) -> OnCall:
        """Return who is on call for every team, now or at an earlier moment,
        and how to reach them and the carriers."""
        found, _ = need_directory()
        now = clock()
        when = now if at is None else in_history(at, now)
        return on_call(found, when, operations.covers())

    @app.get("/api/ownership")
    def get_ownership() -> Ownership:
        """Return the team that owns each site, device, and link."""
        _, found = need_directory()
        return found

    @app.post("/api/pages", status_code=201)
    def add_page(page: PageIn) -> Page:
        """Page the team that owns a problem there is now.

        Nothing is sent: the page is recorded, and escalates on paper.
        """
        _, found = need_directory()
        monitor = documented().monitor
        present = {p.id: p for p in monitor.moment(monitor.now()).problems.problems}
        problem = present.get(page.problem)
        if problem is None:
            raise HTTPException(404, f"No problem {page.problem!r} now")
        team = found.owner(problem.target)
        if team is None:
            raise HTTPException(
                409, "No team owns this: add a route for it to the on-call directory"
            )
        return operations.page(page, team, clock(), problem.title)

    @app.delete("/api/pages", status_code=204)
    def withdraw_page(problem: str) -> None:
        """Withdraw a problem's page."""
        if not operations.unpage(problem):
            raise HTTPException(404, f"{problem!r} has not been paged")

    @app.post("/api/covers", status_code=201)
    def add_cover(cover: CoverIn) -> Cover:
        """Put someone on call in place of a team's primary for a while."""
        found, _ = need_directory()
        team = found.team(cover.team)
        if team is None:
            raise HTTPException(422, f"No team {cover.team!r}")
        names = {p.id: p.name for p in found.people}
        if cover.person not in names:
            raise HTTPException(422, f"No person {cover.person!r}")
        covers = operations.covers()
        if already_on(team, cover.person, cover.start, cover.end, covers):
            raise HTTPException(
                409,
                f"{names[cover.person]} is on call for {team.name} already "
                "for all of that time",
            )
        try:
            return operations.save_cover(cover)
        except OperationsFull as e:
            raise HTTPException(409, str(e)) from e

    @app.delete("/api/covers/{cover_id}", status_code=204)
    def delete_cover(cover_id: str) -> None:
        """Delete a cover."""
        if not operations.delete_cover(cover_id):
            raise HTTPException(404, f"No cover {cover_id!r}")

    @app.get("/api/changes")
    def get_changes() -> ChangeSet:
        """Return every fix accepted into the documentation, newest first."""
        return ChangeSet(changes=changes.changes()[::-1])

    def discovered(d: _Documented, at: datetime) -> Comparison:
        """The comparison in effect at a moment, with expected findings set aside."""
        return expecting(d.log.comparison(at), expected(changes.changes()), d.topology)

    def offered(d: _Documented, finding: str, expect: bool) -> tuple[Finding, Fix]:
        """A finding of the latest discovery run, and the fix it offers, or
        the change that marks it expected."""
        found = next(
            (f for f in discovered(d, clock()).findings if f.id == finding),
            None,
        )
        if found is None:
            raise HTTPException(404, f"No finding {finding!r} in the latest run")
        if expect:
            if found.kind not in EXPECTABLE:
                raise HTTPException(
                    409, f"{found.title}: the documentation is wrong, so fix it"
                )
            return found, Fix(kind="expect", summary=f"Expect {found.title}")
        if found.fix is None:
            raise HTTPException(409, f"Discovery offers no fix for {found.title}")
        return found, found.fix

    @app.get("/api/review")
    def get_review(finding: str, expect: bool = False) -> Review:
        """Return what accepting the fix a finding of the latest discovery run
        offers would do now: to the ports involved, to redundancy, and to the
        problems there are. Or, to mark it expected, what Live reads now on
        the ports it is about."""
        d = documented()
        found, fix = offered(d, finding, expect)
        now = d.monitor.now()
        # Keyed by port name in one form: discovery gives ports as the
        # devices spell them.
        readings = {
            (i.device, name_key(i.interface)): i
            for i in d.state.snapshot(now).interfaces
        }

        def port_now(device: str, interface: str) -> PortNow:
            """A port, with what Live reads on it now."""
            reading = readings.get((device, name_key(interface)))
            return PortNow(device=device, interface=interface, reading=reading)

        if expect:
            about = [(p.device, p.interface) for p in [*found.documented, *found.seen]]
            if found.kind == "no-neighbors":
                device = found.devices[0]
                about = [
                    (e.device, e.interface)
                    for ln in d.network.links_of.get(device, [])
                    for e in device_ends(ln)
                    if e.device == device
                ]
            return Review(
                finding=found,
                removes=[],
                adds=[],
                exposed={},
                restored=[],
                cut_off=[],
                cleared=[],
                raised=[],
                involved=[
                    port_now(dev, ifname)
                    for dev, ifname in dict.fromkeys(about)
                    if dev in d.network.number
                ],
            )
        try:
            would = build(applied(d.topology, [fix]), d.rules)
        except ChangeConflict as e:
            raise HTTPException(409, str(e)) from e
        old, new = ports(fix.before), ports(fix.after)
        # Documenting what a link shows changes none of its ports: say how
        # they read instead.
        shown = old if fix.kind == "document" else []
        was, will = d.network.reach(Failures()), would.network.reach(Failures())
        before = {p.title for p in d.monitor.moment(now).problems.problems}
        after = {p.title for p in would.monitor.moment(now).problems.problems}
        return Review(
            finding=found,
            removes=[port_now(*p) for p in old if p not in new],
            adds=[port_now(*p) for p in new if p not in old],
            exposed={
                k: list(v)
                for k, v in sorted(will.fragile.items())
                if k not in was.fragile
            },
            restored=sorted(k for k in was.fragile if k not in will.fragile),
            cut_off=sorted(was.reached - will.reached),
            cleared=sorted(before - after),
            raised=sorted(after - before),
            involved=[port_now(*p) for p in shown],
        )

    @app.post("/api/changes", status_code=201)
    def accept_fix(change: ChangeIn) -> Change:
        """Accept the fix a finding of the latest discovery run offers into
        the documentation, which everything then follows; or mark the
        finding expected, which changes no link."""
        with changes.lock:
            found, fix = offered(documented(), change.finding, change.expect)
            accepted = new_change(found, fix, change, clock())
            if fix.kind == "expect":
                changes.save([*changes.changes(), accepted])
                return accepted
            try:
                document([*changes.changes(), accepted])
            except ChangeConflict as e:
                raise HTTPException(409, str(e)) from e
            return accepted

    @app.delete("/api/changes/{change_id}", status_code=204)
    def revert_change(change_id: str) -> None:
        """Take a fix back out of the documentation, or withdraw an expectation."""
        with changes.lock:
            kept = [c for c in changes.changes() if c.id != change_id]
            gone = [c for c in changes.changes() if c.id == change_id]
            if not gone:
                raise HTTPException(404, f"No change {change_id!r}")
            if gone[0].fix.kind == "expect":
                changes.save(kept)
                return
            try:
                document(kept)
            except ChangeConflict as e:
                raise HTTPException(
                    409, f"A later change depends on it; revert that first ({e})"
                ) from e

    @app.get("/api/overrides")
    def get_overrides() -> OverrideList:
        """Return every override not withdrawn, newest first, with how each
        stands now."""
        d = documented()
        return OverrideList(overrides=d.overrides[::-1], rules=d.ruled[::-1])

    def follow(
        d: _Documented,
        kept: list[Override] | None,
        kinds: set[str],
        ruled: list[Rule] | None = None,
    ) -> None:
        """Keep the overrides, or the rules, and follow them: worked out
        again, unless only the views use what changed."""
        nonlocal docs
        if kinds <= SHOWN_ONLY:
            over = apply(
                d.fixed,
                overrides.overrides() if kept is None else kept,
                clock(),
                overrides.rules() if ruled is None else ruled,
            )
            overrides.save(kept, ruled)
            docs = replace(d, overrides=over.now, ruled=over.ruled)
            return
        document(made=kept, ruled=ruled)

    @app.post("/api/overrides", status_code=201)
    def make_override(
        made: OverrideIn | Annotated[list[OverrideIn], Field(min_length=1)],
    ) -> Override | list[Override]:
        """Make an override, or a list of overrides of one target, made
        together or not at all and checked together, as a site's latitude
        and longitude are. Each takes the place of one of its kind an object
        has one of at a time (a rename, a lock of the field, a label of the
        key); everything follows them."""
        many = made if isinstance(made, list) else [made]
        with changes.lock:
            d = documented()
            now = clock()
            if any(m.target != many[0].target for m in many):
                raise HTTPException(422, "Overrides made together have one target")
            if any(m.expires is not None and m.expires <= now for m in many):
                raise HTTPException(422, "It would have expired already")
            try:
                check(d.topology, many)
            except OverrideRefused as e:
                raise HTTPException(409, str(e)) from e
            every = overrides.overrides()
            new: list[Override] = []
            # Those each new one takes the place of, and who replaces them.
            gone: dict[str, str] = {}
            for m in many:
                if any(same(n, m) for n in new):
                    raise HTTPException(422, "The list has the same override twice")
                standing = [o for o in every if o.withdrawn is None and same(o, m)]
                if standing and m.kind not in SINGLE:
                    raise HTTPException(409, f"{m.value!r} is already there")
                gone |= dict.fromkeys((o.id for o in standing), m.by)
                new.append(new_override(m, now))
            kept = [
                o.model_copy(update={"withdrawn": Stamp(by=gone[o.id], at=now)})
                if o.id in gone
                else o
                for o in every
            ]
            follow(d, [*kept, *new], {m.kind for m in many})
            return new if isinstance(made, list) else new[0]

    def an_override(override_id: str) -> tuple[list[Override], int]:
        """Every override, and where one not withdrawn is among them."""
        every = overrides.overrides()
        at = next(
            (
                i
                for i, o in enumerate(every)
                if o.id == override_id and o.withdrawn is None
            ),
            None,
        )
        if at is None:
            raise HTTPException(404, f"No override {override_id!r}")
        return every, at

    @app.post("/api/overrides/{override_id}/withdraw", status_code=204)
    def withdraw_override(override_id: str, withdrawal: WithdrawIn) -> None:
        """Withdraw an override: it stops applying, and is kept for the handover."""
        with changes.lock:
            d = documented()
            every, at = an_override(override_id)
            o = every[at]
            every[at] = o.model_copy(
                update={"withdrawn": Stamp(by=withdrawal.by, at=clock())}
            )
            follow(d, every, {o.kind})

    @app.post("/api/overrides/{override_id}/renew")
    def renew_override(override_id: str, renewal: RenewIn) -> Override:
        """Give an override a new expiry, or none: an expired one applies again."""
        with changes.lock:
            d = documented()
            now = clock()
            if renewal.expires is not None and renewal.expires <= now:
                raise HTTPException(422, "It would have expired already")
            every, at = an_override(override_id)
            renewed = every[at].model_copy(
                update={
                    "expires": renewal.expires,
                    "renewed": Stamp(by=renewal.by, at=now),
                }
            )
            every[at] = renewed
            follow(d, every, {renewed.kind})
            return renewed

    def rule_preview(
        d: _Documented, made: RuleIn, now: datetime
    ) -> tuple[Rule, RuleNow, PortRule | None]:
        """A rule as it would be recorded, how it would stand, and for one on
        ports, what it would tell discovery."""
        new = new_rule(made, now)
        found, port = preview(
            d.fixed, d.topology, overrides.overrides(), overrides.rules(), new, now
        )
        return new, found, port

    @app.post("/api/rules/preview")
    def preview_rule(made: RuleIn) -> RulePreview:
        """Return what a rule would do, made now: what it would apply on,
        what wins over it there, and for a rule on ports, the discovery
        findings it would set aside and raise in the latest run."""
        d = documented()
        now = clock()
        _, found, port = rule_preview(d, made, now)
        set_aside: list[str] = []
        raised: list[str] = []
        if port is not None:
            was = {f.id: f for f in discovered(d, now).findings}
            rules = replace(d.rules, ports=(*d.rules.ports, port))
            after = expecting(
                d.log.compared_with(rules, now), expected(changes.changes()), d.topology
            )
            got = {f.id: f for f in after.findings}
            set_aside = [f.title for k, f in was.items() if k not in got]
            raised = [f.title for k, f in got.items() if k not in was]
        return RulePreview(
            matches=[m.target for m in found.matches],
            overridden=found.overridden,
            set_aside=set_aside,
            raised=raised,
            reason=found.reason,
        )

    @app.post("/api/rules", status_code=201)
    def make_rule(made: RuleIn) -> Rule:
        """Make a rule: an override on everything that matches; everything
        follows it."""
        with changes.lock:
            d = documented()
            now = clock()
            if made.expires is not None and made.expires <= now:
                raise HTTPException(422, "It would have expired already")
            every = overrides.rules()
            alive = [r for r in every if r.withdrawn is None]
            if any(r.name.lower() == made.name.lower() for r in alive):
                raise HTTPException(409, f"There is a rule named {made.name!r} already")
            twin = next((r for r in alive if same_rule(r, made)), None)
            if twin is not None:
                raise HTTPException(409, f"Rule {twin.name!r} does that already")
            new, found, _ = rule_preview(d, made, now)
            if found.reason:
                raise HTTPException(409, found.reason)
            follow(d, None, {made.kind}, [*every, new])
            return new

    def a_rule(rule_id: str) -> tuple[list[Rule], int]:
        """Every rule, and where one not withdrawn is among them."""
        every = overrides.rules()
        at = next(
            (i for i, r in enumerate(every) if r.id == rule_id and r.withdrawn is None),
            None,
        )
        if at is None:
            raise HTTPException(404, f"No rule {rule_id!r}")
        return every, at

    @app.post("/api/rules/{rule_id}/withdraw", status_code=204)
    def withdraw_rule(rule_id: str, withdrawal: WithdrawIn) -> None:
        """Withdraw a rule: it stops applying, and is kept for the handover."""
        with changes.lock:
            d = documented()
            every, at = a_rule(rule_id)
            r = every[at]
            every[at] = r.model_copy(
                update={"withdrawn": Stamp(by=withdrawal.by, at=clock())}
            )
            follow(d, None, {r.kind}, every)

    @app.post("/api/rules/{rule_id}/renew")
    def renew_rule(rule_id: str, renewal: RenewIn) -> Rule:
        """Give a rule a new expiry, or none: an expired one applies again."""
        with changes.lock:
            d = documented()
            now = clock()
            if renewal.expires is not None and renewal.expires <= now:
                raise HTTPException(422, "It would have expired already")
            every, at = a_rule(rule_id)
            renewed = every[at].model_copy(
                update={
                    "expires": renewal.expires,
                    "renewed": Stamp(by=renewal.by, at=now),
                }
            )
            every[at] = renewed
            follow(d, None, {renewed.kind}, every)
            return renewed

    @app.post("/api/rules/{rule_id}/except")
    def except_from_rule(rule_id: str, taken: ExceptIn) -> Rule:
        """Take an object out of a rule: it stops applying there, and the
        rule lists it as an exception."""
        with changes.lock:
            d = documented()
            every, at = a_rule(rule_id)
            r = every[at]
            t = taken.target
            if any(e.target == t for e in r.excepted):
                raise HTTPException(409, f"{t.id} is out of rule {r.name!r} already")
            standing = next((x for x in d.ruled if x.id == rule_id), None)
            on = [m.target for m in standing.matches] if standing else []
            if t not in [*on, *(standing.overridden if standing else [])]:
                raise HTTPException(409, f"Rule {r.name!r} is not on {t.id}")
            out = Excepted(target=t, by=taken.by, at=clock())
            changed = r.model_copy(update={"excepted": [*r.excepted, out]})
            every[at] = changed
            follow(d, None, {r.kind}, every)
            return changed

    @app.post("/api/rules/{rule_id}/include")
    def include_in_rule(rule_id: str, back: ExceptIn) -> Rule:
        """Put an object taken out of a rule back: it applies there again."""
        with changes.lock:
            d = documented()
            every, at = a_rule(rule_id)
            r = every[at]
            kept = [e for e in r.excepted if e.target != back.target]
            if len(kept) == len(r.excepted):
                raise HTTPException(
                    409, f"{back.target.id} is not out of rule {r.name!r}"
                )
            changed = r.model_copy(update={"excepted": kept})
            every[at] = changed
            follow(d, None, {r.kind}, every)
            return changed

    @app.get("/api/layouts")
    def list_layouts() -> list[LayoutSummary]:
        """List saved layouts, most recently saved first."""
        return store.summaries()

    @app.get("/api/layouts/{name}")
    def get_layout(name: NameParam) -> SavedLayout:
        """Return one saved layout."""
        layout = store.get(name)
        if layout is None:
            raise HTTPException(404, f"No saved layout named {name!r}")
        return layout

    @app.put("/api/layouts/{name}")
    def put_layout(name: NameParam, layout: LayoutIn) -> SavedLayout:
        """Save a layout, replacing any with the same name."""
        try:
            return store.put(name, layout)
        except LayoutStoreFull as e:
            raise HTTPException(409, str(e)) from e

    @app.delete("/api/layouts/{name}", status_code=204)
    def delete_layout(name: NameParam) -> None:
        """Delete a saved layout."""
        if not store.delete(name):
            raise HTTPException(404, f"No saved layout named {name!r}")

    if web_dir is not None:
        app.mount("/", _WebFiles(directory=web_dir, html=True), name="web")
    # Once everything it calls is defined.
    start(docs)
    return app


def app_from_env() -> FastAPI:
    """App factory for uvicorn, configured by the CLI through the environment.

    Uvicorn's reloader re-imports the app in a fresh process, so settings
    travel in ``SUNSTONE_TOPOLOGY``, ``SUNSTONE_WEB_DIR``,
    ``SUNSTONE_LAYOUTS``, ``SUNSTONE_OPERATIONS``, ``SUNSTONE_CHANGES``,
    ``SUNSTONE_OVERRIDES``, ``SUNSTONE_HANDOVERS``, ``SUNSTONE_INCIDENTS``,
    ``SUNSTONE_ONCALL``, ``SUNSTONE_TIME_ZONE``, ``SUNSTONE_GEOCODING`` (the
    geocoding settings as JSON), ``SUNSTONE_UPDATE`` (the update settings as
    JSON, whose proxy and TLS choices the geocoding services are reached
    with too), and ``SUNSTONE_CA_DIR`` (the CA certificates trusted besides
    the host's) rather than as arguments.

    Returns:
        The FastAPI application.

    Raises:
        KeyError: If ``SUNSTONE_TOPOLOGY`` is not set.
        TopologyError: If the topology file is missing or invalid.
        ChangesError: If the changes no longer apply to the topology file.
        OverridesError: If the overrides file cannot be read.
        HandoverError: If the saved handovers file cannot be read.
        IncidentError: If the incidents file cannot be read.
        DirectoryError: If the on-call directory is invalid, or was named
            and is missing.
        ValidationError: If ``SUNSTONE_GEOCODING`` or ``SUNSTONE_UPDATE`` is
            not valid settings.
    """
    web_dir = os.environ.get("SUNSTONE_WEB_DIR")
    layouts = os.environ.get("SUNSTONE_LAYOUTS")
    operations = os.environ.get("SUNSTONE_OPERATIONS")
    changes = os.environ.get("SUNSTONE_CHANGES")
    overrides = os.environ.get("SUNSTONE_OVERRIDES")
    handovers = os.environ.get("SUNSTONE_HANDOVERS")
    incidents = os.environ.get("SUNSTONE_INCIDENTS")
    oncall = os.environ.get("SUNSTONE_ONCALL")
    time_zone = os.environ.get("SUNSTONE_TIME_ZONE") or DEFAULT_TIME_ZONE
    geocoding = os.environ.get("SUNSTONE_GEOCODING") or "{}"
    update = UpdateSettings.model_validate_json(
        os.environ.get("SUNSTONE_UPDATE") or "{}"
    )
    ca_dir = os.environ.get("SUNSTONE_CA_DIR")
    return create_app(
        Path(os.environ["SUNSTONE_TOPOLOGY"]),
        Path(web_dir) if web_dir else None,
        Files(
            layouts=Path(layouts) if layouts else None,
            operations=Path(operations) if operations else None,
            changes=Path(changes) if changes else None,
            overrides=Path(overrides) if overrides else None,
            handovers=Path(handovers) if handovers else None,
            incidents=Path(incidents) if incidents else None,
            oncall=Path(oncall) if oncall else None,
        ),
        time_zone=time_zone,
        geocoding=GeocodingSettings.model_validate_json(geocoding),
        fetch=web_getter(
            Path(ca_dir) if ca_dir else None,
            update.tls_strict_x509,
            update.https_proxy,
        ),
    )
