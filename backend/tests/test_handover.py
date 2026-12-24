import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from sunstone.api import Files, create_app
from sunstone.handover import (
    Handover,
    HandoverError,
    HandoverStore,
    handover_id,
    last_change,
    next_change,
    outages,
    shift_changes,
    shown_in,
)
from sunstone.live import StateEvent
from sunstone.mockgen import (
    PRESETS,
    directory_yaml,
    generate,
    generate_directory,
    to_yaml,
)
from sunstone.model import Topology, device_b
from sunstone.oncall import HandoverTimes
from sunstone.problems import link_name
from sunstone.zones import DEFAULT_TIME_ZONE

T0 = datetime(2026, 10, 27, 8, 0, tzinfo=UTC)
STEP = timedelta(minutes=5)


@pytest.fixture(scope="module")
def topology() -> Topology:
    return generate(PRESETS["small"], seed=1)


def at(steps: int) -> datetime:
    return T0 + STEP * steps


def event(steps: int, kind: str, name: str, planned: bool = False) -> StateEvent:
    field = "link" if kind.startswith("link") else "device"
    return StateEvent.model_validate(
        {"at": at(steps), "kind": kind, field: name, "planned": planned}
    )


def when(text: str) -> datetime:
    """A time as the API sends it: aware, so two can be compared."""
    return datetime.fromisoformat(text)


def test_devices_down_together_at_a_site_are_one_outage(topology: Topology) -> None:
    site = {d.name: d.site for d in topology.devices}
    hou = [d.name for d in topology.devices if d.site == "HOU"][:2]
    circuit = next(
        ln
        for ln in topology.links
        if ln.kind == "wan" and "HOU" in {site[ln.a.device], site[device_b(ln).device]}
    )
    other = next(
        ln for ln in topology.links if ln.kind == "wan" and ln.id != circuit.id
    )
    events = [
        # Down since before history, back early in the span.
        event(10, "up", "dal-core-02"),
        # Over before the span begins: left out.
        event(2, "down", "iad-core-01"),
        event(3, "up", "iad-core-01"),
        event(20, "down", hou[0]),
        event(20, "down", hou[1]),
        event(20, "link-down", circuit.id),
        event(26, "up", hou[0]),
        event(28, "link-up", circuit.id),
        event(30, "up", hou[1]),
        event(40, "link-down", other.id, planned=True),
    ]
    found = outages(events, topology, at(5))
    assert [o.title for o in found] == [
        f"{link_name(other)} down",
        "HOU: 2 devices and 1 link down",
        "dal-core-02 down",
    ]
    lone, branch, early = found
    assert (lone.end, lone.planned, lone.target.kind) == (None, True, "links")
    assert (branch.start, branch.end, branch.planned) == (at(20), at(30), False)
    assert branch.target.model_dump() == {"kind": "site", "id": "HOU"}
    assert (branch.devices, branch.links) == (sorted(hou), [circuit.id])
    assert (early.start, early.end) == (None, at(10))


def handover_client(
    topology: Topology,
    tmp_path: Path,
    warm: bool = False,
    time_zone: str = DEFAULT_TIME_ZONE,
) -> TestClient:
    path = tmp_path / "small.yaml"
    path.write_text(to_yaml(topology, "test"), encoding="utf-8")
    directory = generate_directory(topology, seed=1)
    (tmp_path / "small.oncall.yaml").write_text(
        directory_yaml(directory, "test"), encoding="utf-8"
    )
    files = Files(
        operations=tmp_path / "ops.json",
        layouts=tmp_path / "l.json",
        changes=tmp_path / "changes.json",
        handovers=tmp_path / "handovers.json",
    )
    return TestClient(create_app(path, files=files, warm=warm, time_zone=time_zone))


def test_the_handover_says_what_is_open_and_what_was_done(
    topology: Topology, tmp_path: Path
) -> None:
    client = handover_client(topology, tmp_path)
    [problem, *_] = client.get("/api/problems").json()["problems"]
    ack = {"problem": problem["id"], "by": "Pat", "note": "Carrier ticket 4411"}
    assert client.post("/api/acks", json=ack).status_code == 201
    assert (
        client.post(
            "/api/pages", json={"problem": problem["id"], "by": "Pat"}
        ).status_code
        == 201
    )
    now = datetime.now(UTC)
    window = {
        "title": "Replace line card",
        "start": (now + timedelta(hours=2)).isoformat(),
        "end": (now + timedelta(hours=3)).isoformat(),
        "targets": [{"kind": "device", "id": "dal-dist-01"}],
        "by": "Pat",
    }
    assert client.post("/api/maintenance", json=window).status_code == 201

    handover = client.get("/api/handover", params={"hours": 8}).json()
    since, until = (when(handover[k]) for k in ("since", "until"))
    assert until - since == timedelta(hours=8)
    shown = next(p for p in handover["problems"] if p["id"] == problem["id"])
    assert shown["ack"]["note"] == "Carrier ticket 4411"
    assert shown["paging"] is not None
    assert [a["by"] for a in handover["acks"]] == ["Pat"]
    assert [pg["problem"] for pg in handover["pages"]] == [problem["id"]]
    assert [made["title"] for made in handover["pages"] + handover["acks"]] == [
        problem["title"]
    ] * 2
    assert [w["title"] for w in handover["windows"]] == ["Replace line card"]
    assert handover["outages"], "the simulator has something down in any 8 hours"
    assert all(o["end"] is None or when(o["end"]) >= since for o in handover["outages"])
    assert {t["id"] for t in handover["oncall"]["teams"]} >= {"wan", "noc"}
    assert handover["changes"] == []

    assert client.get("/api/handover", params={"hours": 30}).status_code == 422


def test_shifts_change_at_the_same_local_time_across_summer_time() -> None:
    times = HandoverTimes(at=["19:00", "07:00"], time_zone="America/Chicago")
    assert times.at == ["07:00", "19:00"]
    # Summer time ends at 02:00 on 1 November 2026 in Chicago.
    found = shift_changes(
        times, datetime(2026, 10, 31, tzinfo=UTC), datetime(2026, 11, 2, tzinfo=UTC)
    )
    assert found == [
        datetime(2026, 10, 31, 12, tzinfo=UTC),
        datetime(2026, 11, 1, 0, tzinfo=UTC),
        datetime(2026, 11, 1, 13, tzinfo=UTC),
    ]
    # The night shift is an hour longer.
    assert last_change(times, found[2]) == found[1]
    assert next_change(times, found[0]) == found[1]
    assert handover_id(found[2]) == "20261101T1300Z"
    with pytest.raises(ValidationError):
        HandoverTimes(at=["07:00", "07:00"])


def test_the_message_says_which_zone_its_times_are_in() -> None:
    empty = ("problems", "outages", "pages", "acks", "windows", "changes", "findings")
    # As 0.13.0 saved it: the shifts' zone, under its old name.
    saved = Handover.model_validate(
        {
            "id": handover_id(at(144)),
            "since": T0,
            "until": at(144),
            "timezone": "America/Chicago",
            "oncall": None,
            **dict.fromkeys(empty, []),
        }
    )
    assert saved.time_zone == "America/Chicago"
    assert "03:00 Tue 27 Oct to 15:00 Tue 27 Oct (CDT)," in saved.message.text

    # Its message was written already; the one shown is written again.
    shown = shown_in(saved, "America/New_York")
    assert shown.time_zone == "America/New_York"
    assert shown.message.subject.startswith("Shift handover 16:00 Tue 27 Oct EDT: ")
    assert "04:00 Tue 27 Oct to 16:00 Tue 27 Oct (EDT)," in shown.message.text
    assert shown_in(shown, "America/New_York") is shown


def bare(since: datetime, until: datetime, **fields: object) -> dict:
    """A handover with nothing in it, as saved."""
    empty = ("problems", "outages", "pages", "acks", "windows", "changes", "findings")
    return {
        "id": handover_id(until),
        "since": since,
        "until": until,
        "oncall": None,
        **dict.fromkeys(empty, []),
        **fields,
    }


def test_a_span_across_summer_time_names_the_zone_at_each_end() -> None:
    # Summer time ends at 02:00 on 1 November 2026 in New York.
    def note(at: datetime) -> dict:
        return {"id": "n", "text": "Watch HOU", "by": "Pat", "at": at}

    night = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    # 01:30 comes twice that night: the first is 05:30 UTC, the second 06:30.
    twice = [
        note(night + timedelta(hours=5, minutes=30)),
        note(night + timedelta(hours=6, minutes=30)),
    ]
    across = Handover.model_validate(
        bare(night, night + timedelta(hours=13), notes=twice)
    )
    assert across.message.text.startswith(
        "Shift handover, 20:00 Sat 31 Oct EDT to 08:00 Sun 01 Nov EST, the last "
    )
    assert across.message.subject.startswith("Shift handover 08:00 Sun 01 Nov EST: ")
    # Each time in the text names its zone, so the two 01:30s are told apart.
    assert "- Watch HOU (Pat, 01:30 EDT)" in across.message.text
    assert "- Watch HOU (Pat, 01:30 EST)" in across.message.text

    day = datetime(2026, 11, 1, 13, 0, tzinfo=UTC)
    inside = Handover.model_validate(
        bare(day, day + timedelta(hours=12), notes=[note(day + timedelta(hours=1))])
    )
    assert inside.message.text.startswith(
        "Shift handover, 08:00 Sun 01 Nov to 20:00 Sun 01 Nov (EST), the last "
    )
    assert inside.message.subject.startswith("Shift handover 20:00 Sun 01 Nov EST: ")
    # One zone, named once in the first line.
    assert "- Watch HOU (Pat, 09:00)" in inside.message.text


def test_a_saved_handover_gives_one_name_for_its_zone(tmp_path: Path) -> None:
    saved = tmp_path / "handovers.json"
    both = bare(T0, at(144), timezone="UTC", time_zone="UTC")
    saved.write_text(json.dumps({"handovers": [both]}, default=str), encoding="utf-8")
    with pytest.raises(HandoverError, match="Give time_zone only; timezone is its"):
        HandoverStore(saved)


def test_a_handover_is_saved_at_each_shift_change_with_its_notes(
    topology: Topology, tmp_path: Path
) -> None:
    times = generate_directory(topology, seed=1).handovers
    assert times is not None
    now = datetime.now(UTC)
    change = last_change(times, now)
    before = last_change(times, change)
    since_change = change + (now - change) / 2

    def note(text: str, at: datetime) -> dict:
        return {"id": text, "text": text, "by": "Pat", "at": at.isoformat()}

    # A page standing at the change, and cleared since.
    page = {
        "problem": "outage:site:HOU",
        "by": "Pat",
        "id": "p1",
        "team": "noc",
        "at": (change - timedelta(minutes=30)).isoformat(),
        "cleared_at": since_change.isoformat(),
        "title": "HOU cut off",
    }
    ops = {
        "notes": [
            note("for this shift", change - timedelta(hours=1)),
            note("for the next", since_change),
        ],
        "pages": [page],
    }
    (tmp_path / "ops.json").write_text(json.dumps(ops), encoding="utf-8")
    client = handover_client(topology, tmp_path)

    listed = client.get("/api/handovers").json()
    assert when(listed["next"]) == next_change(times, now)
    assert listed["time_zone"] == "America/Chicago"
    latest = listed["handovers"][0]
    assert latest["id"] == handover_id(change)
    assert [when(latest[k]) for k in ("since", "until")] == [
        before,
        change,
    ]
    assert latest["notes"] == 1

    saved = client.get(f"/api/handovers/{latest['id']}").json()
    assert saved["id"] == latest["id"]
    assert [n["text"] for n in saved["notes"]] == ["for this shift"]
    assert [(pg["id"], pg["cleared_at"]) for pg in saved["pages"]] == [("p1", None)]
    message = saved["message"]
    assert message["subject"].startswith("Shift handover ")
    assert "- for this shift (Pat, " in message["text"]
    assert "Pat paged NOC: HOU cut off" in message["text"]
    assert client.get("/api/handovers/20200101T0000Z").status_code == 404

    live = client.get("/api/handover").json()
    assert live["id"] is None
    assert [n["text"] for n in live["notes"]] == ["for the next"]
    made = client.post("/api/shift-notes", json={"text": " HOU fixed ", "by": "Sam"})
    assert made.status_code == 201
    assert made.json()["text"] == "HOU fixed"
    assert client.delete("/api/shift-notes/for this shift").status_code == 409
    assert client.delete("/api/shift-notes/for the next").status_code == 204
    assert client.delete("/api/shift-notes/for the next").status_code == 404
    live = client.get("/api/handover").json()
    assert [n["text"] for n in live["notes"]] == ["HOU fixed"]

    # Kept as it was, and read back.
    again = handover_client(topology, tmp_path)
    assert again.get(f"/api/handovers/{latest['id']}").json() == saved


def test_the_incoming_shift_signs_for_its_handover_once(
    topology: Topology, tmp_path: Path
) -> None:
    client = handover_client(topology, tmp_path)
    listed = client.get("/api/handovers").json()
    current = listed["current"]
    assert current == listed["handovers"][0]["id"]
    assert listed["handovers"][0]["signed"] is None
    unsigned = client.get(f"/api/handovers/{current}").json()
    assert unsigned["signed"] is None
    assert "\nNot signed for yet.\n" in unsigned["message"]["text"]
    assert "signed for" not in client.get("/api/handover").json()["message"]["text"]

    url = f"/api/handovers/{current}/sign-off"
    assert client.post(url, json={"by": " "}).status_code == 422
    before = datetime.now(UTC)
    made = client.post(url, json={"by": " Sam ", "note": "asked Pat about HOU"})
    assert made.status_code == 201
    signed = made.json()
    assert (signed["signed"]["by"], signed["signed"]["note"]) == (
        "Sam",
        "asked Pat about HOU",
    )
    assert when(signed["signed"]["at"]) >= before
    assert "\nSigned for by Sam at " in signed["message"]["text"]
    assert " · asked Pat about HOU\n" in signed["message"]["text"]
    # Otherwise as it was.
    drop = ("signed", "message")
    assert {k: v for k, v in signed.items() if k not in drop} == {
        k: v for k, v in unsigned.items() if k not in drop
    }
    again = client.post(url, json={"by": "Alex"})
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "Sam signed for it already",
    )
    assert (
        client.post(
            "/api/handovers/20200101T0000Z/sign-off", json={"by": "Alex"}
        ).status_code
        == 404
    )

    # Kept, and only the handover of the shift on now can be signed for.
    saved = tmp_path / "handovers.json"
    body = json.loads(saved.read_text(encoding="utf-8"))
    old = {**body["handovers"][0], "id": "20200101T0000Z", "signed": None}
    old["since"], old["until"] = "2019-12-31T12:00:00Z", "2020-01-01T00:00:00Z"
    body["handovers"].append(old)
    saved.write_text(json.dumps(body), encoding="utf-8")
    restarted = handover_client(topology, tmp_path)
    listed = restarted.get("/api/handovers").json()
    assert listed["handovers"][0]["signed"]["by"] == "Sam"
    assert restarted.get(f"/api/handovers/{current}").json() == signed
    late = restarted.post("/api/handovers/20200101T0000Z/sign-off", json={"by": "Alex"})
    assert late.status_code == 409
    assert (
        late.json()["detail"]
        == "Only the handover of the shift on now can be signed for"
    )


def test_saved_handovers_are_shown_in_the_master_zone_of_today(
    topology: Topology, tmp_path: Path
) -> None:
    client = handover_client(topology, tmp_path)
    current = client.get("/api/handovers").json()["current"]
    made = client.get(f"/api/handovers/{current}").json()
    assert made["time_zone"] == DEFAULT_TIME_ZONE
    saved = tmp_path / "handovers.json"
    body = json.loads(saved.read_text(encoding="utf-8"))
    # One as 0.13.0 saved it: the shifts' zone, under its old name.
    old = {k: v for k, v in body["handovers"][0].items() if k != "time_zone"}
    body["handovers"].append(
        {**old, "id": "20200101T0000Z", "timezone": "America/Chicago"}
    )
    saved.write_text(json.dumps(body), encoding="utf-8")

    # The master zone changed since: Tokyo has no summer time, so JST all year.
    tokyo = handover_client(topology, tmp_path, time_zone="Asia/Tokyo")
    for found in (current, "20200101T0000Z"):
        shown = tokyo.get(f"/api/handovers/{found}").json()
        assert shown["time_zone"] == "Asia/Tokyo"
        assert " (JST), the last " in shown["message"]["text"]
    signed = tokyo.post(f"/api/handovers/{current}/sign-off", json={"by": "Sam"})
    assert signed.json()["time_zone"] == "Asia/Tokyo"
    assert " (JST), the last " in signed.json()["message"]["text"]


# A problem in a saved handover, as 0.17.0 knows it. It refuses a file with any
# other field, and then does not start: a field added here ends the way back.
KNOWN_TO_0_17_0 = {
    *("id", "kind", "title", "detail", "target", "impact", "lost", "exposed"),
    *("planned", "ack", "priority", "responsible", "team", "urgency", "paging"),
    *("incident", "networks"),
}


def test_an_older_version_can_read_the_handovers_this_one_saves(
    topology: Topology, tmp_path: Path
) -> None:
    client = handover_client(topology, tmp_path)
    [latest, *_] = client.get("/api/handovers").json()["handovers"]
    shown = client.get(f"/api/handovers/{latest['id']}").json()
    [path] = tmp_path.glob("*handovers.json")
    [saved] = json.loads(path.read_text(encoding="utf-8"))["handovers"]
    assert saved["problems"]
    for problem in [*saved["problems"], *shown["problems"]]:
        assert set(problem) == KNOWN_TO_0_17_0
    # The problems list still says since when.
    listed = client.get("/api/problems").json()["problems"]
    assert {"began", "just_began"} <= set(listed[0])


def test_the_last_handover_is_saved_at_startup_without_being_asked_for(
    topology: Topology, tmp_path: Path
) -> None:
    handover_client(topology, tmp_path, warm=True)
    saved = tmp_path / "handovers.json"
    deadline = time.monotonic() + 30
    while not saved.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    times = generate_directory(topology, seed=1).handovers
    assert times is not None
    found = json.loads(saved.read_text(encoding="utf-8"))["handovers"]
    assert found[0]["id"] == handover_id(last_change(times, datetime.now(UTC)))
