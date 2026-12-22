from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from sunstone.api import app_from_env, create_app
from sunstone.loader import TopologyError, load_topology
from sunstone.settings import GeocodingSettings, SettingsError, load_settings


def test_load_topology(topology_file: Path) -> None:
    assert [d.name for d in load_topology(topology_file).devices] == ["r1", "r2"]


def test_missing_file_names_the_path(tmp_path: Path) -> None:
    with pytest.raises(TopologyError, match="nope.yaml"):
        load_topology(tmp_path / "nope.yaml")


def test_bad_yaml_names_the_path(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("sites: [", encoding="utf-8")
    with pytest.raises(TopologyError, match="bad.yaml"):
        load_topology(path)


def test_invalid_topology_names_the_path_and_problem(
    tmp_path: Path, topology_data: dict
) -> None:
    topology_data["devices"][0]["site"] = "HOU"
    path = tmp_path / "invalid.yaml"
    path.write_text(yaml.safe_dump(topology_data), encoding="utf-8")
    with pytest.raises(TopologyError, match=r"(?s)invalid\.yaml.*unknown site 'HOU'"):
        load_topology(path)


def test_api_serves_topology(topology_file: Path) -> None:
    response = TestClient(create_app(topology_file)).get("/api/topology")
    assert response.status_code == 200
    body = response.json()
    assert [s["code"] for s in body["sites"]] == ["DAL"]
    assert body["sites"][0]["position"] == {
        "latitude": 32.8,
        "longitude": -96.8,
        "source": "coordinates",
        "detail": None,
    }
    assert (
        body["links"][0]["id"]
        == "r1:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/49"
    )


def test_api_gives_no_position_to_a_site_without_one(
    tmp_path: Path, topology_data: dict
) -> None:
    del topology_data["sites"][0]["latitude"], topology_data["sites"][0]["longitude"]
    path = tmp_path / "unplaced.yaml"
    path.write_text(yaml.safe_dump(topology_data), encoding="utf-8")
    body = TestClient(create_app(path, warm=False)).get("/api/topology").json()
    assert body["sites"][0]["position"] is None


def test_api_serves_web_dir(topology_file: Path, tmp_path: Path) -> None:
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>sunstone</p>", encoding="utf-8")
    client = TestClient(create_app(topology_file, web))
    assert client.get("/").text == "<p>sunstone</p>"
    assert client.get("/api/topology").status_code == 200


def test_theme_files_are_asked_for_again_each_time(
    topology_file: Path, tmp_path: Path
) -> None:
    web = tmp_path / "web"
    (web / "themes").mkdir(parents=True)
    (web / "index.html").write_text("<p>sunstone</p>", encoding="utf-8")
    (web / "themes" / "theme.js").write_text("// themes", encoding="utf-8")
    client = TestClient(create_app(topology_file, web, warm=False))
    first = client.get("/themes/theme.js")
    assert first.text == "// themes"
    assert first.headers["cache-control"] == "no-cache"
    # Unchanged, it is not sent again, and the answer still says to ask.
    again = client.get(
        "/themes/theme.js", headers={"If-None-Match": first.headers["etag"]}
    )
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/").headers


def test_api_serves_the_master_zone(
    topology_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(topology_file, warm=False))
    assert client.get("/api/time-zone").json() == {"time_zone": "America/New_York"}
    client = TestClient(create_app(topology_file, warm=False, time_zone="Asia/Tokyo"))
    assert client.get("/api/time-zone").json() == {"time_zone": "Asia/Tokyo"}
    with pytest.raises(ValueError, match="Unknown time zone 'Mars/Base'"):
        create_app(topology_file, warm=False, time_zone="Mars/Base")

    # As ``sunstone serve`` hands it over.
    monkeypatch.setenv("SUNSTONE_TOPOLOGY", str(topology_file))
    monkeypatch.setenv("SUNSTONE_TIME_ZONE", "America/Denver")
    client = TestClient(app_from_env())
    assert client.get("/api/time-zone").json() == {"time_zone": "America/Denver"}


def test_geocoding_is_off_by_default(topology_file: Path) -> None:
    client = TestClient(create_app(topology_file, warm=False))
    assert client.get("/api/geocoding").json() == {"census": False, "nominatim": False}
    address = {"city": "Dallas", "state": "TX", "country": "US"}
    response = client.post("/api/geocoding", json=address)
    assert response.status_code == 409
    response = client.post("/api/geocoding", json={"lat": 32.8})
    assert response.status_code == 422


def test_geocoding_follows_the_settings_file(
    topology_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        '[geocoding]\ncensus = true\nnominatim = "https://nominatim.example.net"\n',
        encoding="utf-8",
    )
    geocoding = load_settings(config).geocoding
    client = TestClient(create_app(topology_file, warm=False, geocoding=geocoding))
    assert client.get("/api/geocoding").json() == {"census": True, "nominatim": True}

    # As ``sunstone serve`` hands it over.
    monkeypatch.setenv("SUNSTONE_TOPOLOGY", str(topology_file))
    monkeypatch.setenv("SUNSTONE_GEOCODING", geocoding.model_dump_json())
    client = TestClient(app_from_env())
    assert client.get("/api/geocoding").json() == {"census": True, "nominatim": True}


@pytest.mark.parametrize(
    "nominatim", ["nominatim.example.net", "ftp://nominatim.example.net", "https://"]
)
def test_nominatim_is_a_web_address(tmp_path: Path, nominatim: str) -> None:
    config = tmp_path / "config.toml"
    config.write_text(f'[geocoding]\nnominatim = "{nominatim}"\n', encoding="utf-8")
    with pytest.raises(SettingsError, match="nominatim"):
        load_settings(config)
    assert GeocodingSettings().nominatim == ""


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("https://nominatim.example.net/", "https://nominatim.example.net"),
        ("https://example.net/nominatim/", "https://example.net/nominatim"),
        ("https://nominatim.example.net", "https://nominatim.example.net"),
    ],
)
def test_a_slash_at_the_end_of_nominatim_is_dropped(given: str, kept: str) -> None:
    assert GeocodingSettings(nominatim=given).nominatim == kept
