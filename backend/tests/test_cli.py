import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from sunstone.api import create_app
from sunstone.cli import main

SAMPLE = Path(__file__).parents[2] / "data" / "sample"


def sunstone(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "sunstone", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_check_loads_what_the_settings_file_names(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        f'topology = "{SAMPLE / "small.yaml"}"\n'
        f'oncall = "{SAMPLE / "small.oncall.yaml"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
        "port = 8080\n"
        '[update]\nrepository = "someone/fork"\n',
        encoding="utf-8",
    )
    done = sunstone("check", "--config", str(config))
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        f"sunstone check: {SAMPLE / 'small.yaml'}: 5 sites, 52 devices, 106 links",
        f"sunstone check: {SAMPLE / 'small.oncall.yaml'}: 4 teams",
        f"sunstone check: saved files in {tmp_path / 'state'} are readable",
        "sunstone check: every time is shown in America/New_York",
        "sunstone check: ok",
    ]


def test_the_zone_given_wins_over_the_settings_file(tmp_path: Path) -> None:
    topology = tmp_path / "small.yaml"
    topology.write_text((SAMPLE / "small.yaml").read_text())
    config = tmp_path / "config.toml"

    def shown(settings: str, *args: str) -> str:
        config.write_text(f'topology = "{topology}"\n{settings}', encoding="utf-8")
        done = sunstone("check", "--config", str(config), *args)
        assert done.returncode == 0, done.stderr
        return done.stdout.splitlines()[-2]

    assert shown("") == "sunstone check: every time is shown in America/New_York"
    chicago = 'time_zone = "America/Chicago"\n'
    assert shown(chicago) == "sunstone check: every time is shown in America/Chicago"
    assert (
        shown(chicago, "--time-zone", "Asia/Tokyo")
        == "sunstone check: every time is shown in Asia/Tokyo"
    )


def test_serve_hands_the_zone_to_the_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        f'topology = "{SAMPLE / "small.yaml"}"\ntime_zone = "America/Chicago"\n',
        encoding="utf-8",
    )
    # Serve sets these; the test puts them back as they were.
    monkeypatch.delenv("SUNSTONE_TOPOLOGY", raising=False)
    monkeypatch.delenv("SUNSTONE_TIME_ZONE", raising=False)
    zones = []
    monkeypatch.setattr(
        uvicorn, "run", lambda *_, **__: zones.append(os.environ["SUNSTONE_TIME_ZONE"])
    )
    for given in ([], ["--time-zone", "Asia/Tokyo"]):
        argv = ["sunstone", "serve", "--config", str(config), *given]
        monkeypatch.setattr(sys, "argv", argv)
        main()
    assert zones == ["America/Chicago", "Asia/Tokyo"]


def test_check_names_what_is_wrong(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text('topolgy = "/etc/sunstone/topology.yaml"\n', encoding="utf-8")
    done = sunstone("check", "--config", str(config))
    assert done.returncode == 2
    assert str(config) in done.stderr and "topolgy" in done.stderr

    broken = tmp_path / "topology.yaml"
    broken.write_text("sites: [}\n", encoding="utf-8")
    done = sunstone("check", "--topology", str(broken))
    assert done.returncode == 1
    assert str(broken) in done.stderr

    done = sunstone("check", "--topology", str(broken), "--time-zone", "Mars/Base")
    assert done.returncode == 2
    assert "argument --time-zone: Unknown time zone 'Mars/Base'" in done.stderr
    config.write_text('time_zone = "Mars/Base"\n', encoding="utf-8")
    done = sunstone("check", "--config", str(config))
    assert done.returncode == 2
    assert str(config) in done.stderr and "time_zone" in done.stderr


def test_the_server_says_which_version_it_is(tmp_path: Path) -> None:
    topology = tmp_path / "small.yaml"
    topology.write_text((SAMPLE / "small.yaml").read_text())
    client = TestClient(create_app(topology, warm=False))
    assert client.get("/api/version").json() == {"version": version("sunstone")}
    assert sunstone("--version").stdout.strip() == f"sunstone {version('sunstone')}"


def test_self_update_says_what_is_wrong_before_going_online(tmp_path: Path) -> None:
    done = sunstone("self-update", "--unattended", "--version", "0.2.0")
    assert done.returncode == 2
    assert "--unattended goes with none of" in done.stderr

    config = tmp_path / "config.toml"
    config.write_text('[update]\nhold_version = "soon"\n', encoding="utf-8")
    done = sunstone("self-update", "--check", "--config", str(config))
    assert done.returncode == 2
    assert str(config) in done.stderr and "hold_version" in done.stderr

    config.write_text('[update]\nhold_version = "0.2.0"\n', encoding="utf-8")
    broken = tmp_path / "ca.d" / "corp-inspection.pem"
    broken.parent.mkdir()
    broken.write_text("-----BEGIN CERTIFICATE-----\nnot one\n", encoding="utf-8")
    done = sunstone("self-update", "--check", "--config", str(config))
    assert done.returncode == 2
    assert done.stderr.startswith(
        f"sunstone self-update: {broken}: not a PEM CA certificate"
    )
