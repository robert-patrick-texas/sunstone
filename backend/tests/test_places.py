"""Sites' positions: their own coordinates, or approximate ones from the
Census gazetteer, by ZIP code, city and state, or state."""

import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from sunstone import places
from sunstone.api import create_app
from sunstone.model import Site, SitePosition


def at(**address: str) -> SitePosition | None:
    """A site's position, from its address alone."""
    return Site(code="X", name="X", **address).position


def said(**address: str) -> tuple[str, str | None] | None:
    """Where a site's position comes from, from its address alone."""
    p = at(**address)
    return (p.source, p.detail) if p else None


def test_a_site_with_coordinates_is_where_they_say() -> None:
    site = Site(code="X", name="X", latitude=1.5, longitude=-2.5, postal_code="75201")
    assert site.position and site.position.model_dump() == {
        "latitude": 1.5,
        "longitude": -2.5,
        "source": "coordinates",
        "detail": None,
    }


def test_a_zip_code_comes_first_and_zip_plus_four_by_its_first_five() -> None:
    zip_code = at(postal_code="75201", city="Austin", state="TX")
    assert zip_code
    assert (zip_code.latitude, zip_code.longitude) == places.gazetteer().zips["75201"]
    assert (zip_code.source, zip_code.detail) == ("postal_code", "75201")
    assert at(postal_code="75201-1234") == at(postal_code=" 752011234 ") == zip_code


def test_a_city_is_found_with_its_state_however_either_is_written() -> None:
    austin = at(city="Austin", state="TX")
    assert austin and (austin.source, austin.detail) == ("city", "Austin, TX")
    assert at(city="AUSTIN", state="texas") == austin
    # A ZIP code the gazetteer lacks, such as a PO box's, falls through.
    assert at(postal_code="00000", city="austin", state="Texas") == austin
    for city in ("Saint Louis", "St Louis", "st. louis"):
        assert said(city=city, state="MO") == ("city", "St. Louis, MO")
    assert said(city="Winston Salem", state="NC") == ("city", "Winston-Salem, NC")


def test_place_names_leave_out_the_census_type_words() -> None:
    names = {name for name, _ in places.gazetteer().places.values()}
    assert {"Austin", "Boise City", "Juneau", "Indianapolis"} <= names
    assert not [n for n in names if re.search(r" (city|town|village|CDP)$", n)]
    # A consolidated city and county is found by the city's name too.
    assert said(city="Nashville", state="Tennessee") == ("city", "Nashville, TN")
    assert said(city="Honolulu", state="HI") == ("city", "Honolulu, HI")


def test_a_census_city_with_city_in_its_name_is_found_by_its_plain_name() -> None:
    boise = said(city="Boise", state="ID")
    assert boise == said(city="Boise City", state="ID") == ("city", "Boise City, ID")
    # Where its state has a place of the plain name, that place it is.
    assert said(city="Union", state="NJ") == ("city", "Union, NJ")
    assert said(city="Union City", state="NJ") == ("city", "Union City, NJ")


def test_a_state_alone_is_its_code_or_name() -> None:
    texas = at(state="TX")
    assert texas and (texas.source, texas.detail) == ("state", "TX")
    assert at(state="Texas") == at(state=" texas ") == texas
    assert at(city="Nowhere Special", state="TX") == texas
    assert said(state="District of Columbia") == ("state", "DC")


@pytest.mark.parametrize(
    "address",
    [
        {},
        {"city": "Austin"},
        {"state": "Ontario"},
        {"city": "Austin", "state": "TX", "country": "Canada"},
        {"postal_code": "75201", "country": "Mexico"},
    ],
)
def test_without_a_us_address_the_gazetteer_knows_a_site_needs_a_location(
    address: dict[str, str],
) -> None:
    assert at(**address) is None


@pytest.mark.parametrize(
    "country",
    [
        None,
        "",
        "  ",
        "US",
        "usa",
        "United States",
        "U.S.A.",
        "United States of America",
    ],
)
def test_a_blank_country_is_the_us(country: str | None) -> None:
    assert places.in_us(country)
    given = {"country": country} if country is not None else {}
    assert said(postal_code="75201", **given) == ("postal_code", "75201")


def test_names_compare_in_one_form() -> None:
    assert places.fold("  Saint  Mary's ") == "st marys"
    assert places.fold("Winston-Salem") == "winston salem"
    assert places.fold("Mt. Pleasant") == places.fold("Mount Pleasant")
    assert places.fold("Española") == "espanola"


def test_the_api_gives_each_site_its_position(
    tmp_path: Path, topology_data: dict
) -> None:
    topology_data["sites"] += [
        {"code": "AUS", "name": "Austin", "city": "Austin", "state": "TX"},
        {"code": "SEA", "name": "Seattle", "city": "Seattle", "country": "Canada"},
    ]
    path = tmp_path / "addresses.yaml"
    path.write_text(yaml.safe_dump(topology_data), encoding="utf-8")
    body = TestClient(create_app(path, warm=False)).get("/api/topology").json()
    positions = {s["code"]: s["position"] for s in body["sites"]}
    assert positions["DAL"]["source"] == "coordinates"
    assert (positions["AUS"]["source"], positions["AUS"]["detail"]) == (
        "city",
        "Austin, TX",
    )
    assert positions["SEA"] is None


@pytest.mark.parametrize(
    ("name", "fields"), [("zip.txt", 3), ("places.txt", 4), ("states.txt", 4)]
)
def test_the_data_is_sorted_text_to_four_decimals(name: str, fields: int) -> None:
    lines = (places.GAZETTEER / name).read_text(encoding="utf-8").splitlines()
    assert lines == sorted(lines)
    rows = [line.split("\t") for line in lines]
    assert {len(r) for r in rows} == {fields}
    for row in rows:
        lat, lon = float(row[-2]), float(row[-1])
        assert -90 <= lat <= 90 and -180 <= lon <= 180
        assert all(re.fullmatch(r"-?\d+(\.\d{1,4})?", n) for n in row[-2:])


def test_the_data_has_every_state_and_each_name_once() -> None:
    known = places.gazetteer()
    lines = (places.GAZETTEER / "places.txt").read_text(encoding="utf-8").splitlines()
    rows = [line.split("\t") for line in lines]
    assert len({(state, places.fold(name)) for state, name, *_ in rows}) == len(lines)
    codes = {code for code, _ in known.states.values()}
    assert len(codes) == 52  # The 50 states, DC, and Puerto Rico.
    assert len(known.zips) > 33_000
