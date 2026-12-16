import shutil
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from sunstone.api import create_app
from sunstone.cli import main
from sunstone.model import Site
from sunstone.settings import Settings
from sunstone.zones import known_zone, renamed

SAMPLE = Path(__file__).parents[2] / "data" / "sample"
EST = timezone(timedelta(hours=-5))


def test_a_zone_is_an_iana_name() -> None:
    assert known_zone("America/Chicago") == "America/Chicago"
    assert known_zone("UTC") == "UTC"
    for name in ("Mars/Base", "america/chicago", "", "../etc/passwd"):
        with pytest.raises(ValueError, match="Unknown time zone"):
            known_zone(name)


# Each opens as a zone file: localtime is the server's own zone, posixrules a
# copy of one, and Factory a zone with no time in it.
@pytest.mark.parametrize("name", ["localtime", "posixrules", "Factory"])
def test_a_zone_file_with_no_iana_name_is_refused(
    name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(ValueError, match="Unknown time zone"):
        known_zone(name)
    with pytest.raises(ValidationError, match="Unknown time zone"):
        Settings.model_validate({"time_zone": name})
    site = {"code": "HOU", "name": "Houston", "latitude": 29.8, "longitude": -95.4}
    with pytest.raises(ValidationError, match="Unknown time zone"):
        Site.model_validate({**site, "time_zone": name})
    monkeypatch.setattr(sys, "argv", ["sunstone", "check", "--time-zone", name])
    with pytest.raises(SystemExit) as e:
        main()
    assert e.value.code == 2
    assert f"--time-zone: Unknown time zone {name!r}" in capsys.readouterr().err


def test_an_old_name_is_read_as_the_new_one() -> None:
    assert renamed({"timezone": "UTC", "at": 1}, "timezone", "time_zone") == {
        "at": 1,
        "time_zone": "UTC",
    }
    assert renamed({"time_zone": "UTC"}, "timezone", "time_zone") == {
        "time_zone": "UTC"
    }
    assert renamed("UTC", "timezone", "time_zone") == "UTC"
    with pytest.raises(
        ValueError, match="^Give time_zone only; timezone is its old name$"
    ):
        renamed({"timezone": "UTC", "time_zone": "UTC"}, "timezone", "time_zone")


def test_times_given_with_an_offset_are_kept_and_sent_in_utc(tmp_path: Path) -> None:
    for name in ("small.yaml", "small.oncall.yaml"):
        shutil.copy(SAMPLE / name, tmp_path / name)
    client = TestClient(create_app(tmp_path / "small.yaml", warm=False))
    now = datetime.now(UTC).replace(microsecond=0)
    start, end = now - timedelta(minutes=5), now + timedelta(hours=2)

    def est(at: datetime) -> str:
        return at.astimezone(EST).isoformat()

    def z(at: datetime) -> str:
        return at.isoformat().replace("+00:00", "Z")

    def made(url: str, body: dict) -> dict:
        response = client.post(url, json={**body, "by": "Pat"})
        assert response.status_code in (200, 201), response.text
        return response.json()

    device = {"kind": "device", "id": "dal-dist-01"}
    window = made(
        "/api/maintenance",
        {"title": "PSU", "start": est(start), "end": est(end), "targets": [device]},
    )
    cover = made(
        "/api/covers",
        {"team": "wan", "person": "sam-chen", "start": est(start), "end": est(end)},
    )
    override = made(
        "/api/overrides",
        {"target": device, "kind": "tag", "value": "lab", "expires": est(end)},
    )
    later = end + timedelta(hours=1)
    renewed = made(f"/api/overrides/{override['id']}/renew", {"expires": est(later)})
    rule = made(
        "/api/rules",
        {
            "name": "Lab",
            "match": {"of": "device", "name": ["dal-*"]},
            "kind": "tag",
            "value": "lab",
            "expires": est(end),
        },
    )
    assert [window["start"], window["end"], cover["start"], cover["end"]] == [
        z(start),
        z(end),
        z(start),
        z(end),
    ]
    assert [override["expires"], renewed["expires"], rule["expires"]] == [
        z(end),
        z(later),
        z(end),
    ]
    saved = "".join(
        (tmp_path / f"small.{kind}.json").read_text(encoding="utf-8")
        for kind in ("operations", "overrides")
    )
    assert z(start) in saved and z(later) in saved
    assert "-05:00" not in saved

    oncall = client.get("/api/oncall", params={"at": est(now)}).json()
    assert oncall["at"] == z(now)
    wan = next(t for t in oncall["teams"] if t["id"] == "wan")
    assert wan["now"]["cover"] == cover["id"]
    assert wan["now"]["since"].endswith("Z")
