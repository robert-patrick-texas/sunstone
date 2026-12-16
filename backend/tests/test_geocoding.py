"""Finding a site's position online, with the network faked: the services'
answers come from the tests, or from a server on 127.0.0.1."""

import http.server
import json
import socket
import threading
import time
from collections.abc import Generator
from importlib.metadata import version
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from sunstone import geocoding
from sunstone.api import app_from_env, create_app
from sunstone.geocoding import (
    OSM_CREDIT,
    Address,
    Geocoder,
    GeocodingError,
    web_getter,
)
from sunstone.settings import GeocodingSettings
from sunstone.update.releases import Getter, ReleaseError

SAMPLE = Path(__file__).parents[2] / "data" / "sample" / "small.yaml"
NOMINATIM = "https://nominatim.example.net"
BOTH = GeocodingSettings(census=True, nominatim=NOMINATIM)
CENSUS_ANSWER = {
    "result": {
        "addressMatches": [
            {
                "coordinates": {"x": -97.7431, "y": 30.2672},
                "matchedAddress": "1200 EXAMPLE PKWY, AUSTIN, TX, 78701",
            }
        ]
    }
}
NOMINATIM_ANSWER = [
    {"lat": "45.4209", "lon": "-75.6901", "display_name": "Ottawa, Ontario, Canada"},
    {"lat": "38.8951", "lon": "-77.0364", "display_name": "Ottawa, Illinois"},
]


class Web:
    """Stands in for the network: answers each request in turn, and keeps
    the URLs asked for."""

    def __init__(self, *answers: object) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, bytes) else json.dumps(answer).encode()

    def query(self, n: int = -1) -> dict[str, str]:
        """One request's query parameters."""
        return {k: v[0] for k, v in parse_qs(urlsplit(self.asked[n]).query).items()}


def client(settings: GeocodingSettings, web: Web) -> TestClient:
    """The API, with the services the settings turn on, over the fake web."""
    return TestClient(create_app(SAMPLE, warm=False, geocoding=settings, fetch=web))


def test_the_census_geocoder_takes_a_us_street_address() -> None:
    web = Web(CENSUS_ANSWER)
    address = {
        "address1": "1200 Example Pkwy",
        "address2": "Suite 400",
        "city": "Austin",
        "state": "TX",
        "postal_code": "78701",
        "country": "",
    }
    response = client(BOTH, web).post("/api/geocoding", json=address)
    assert response.json() == {
        "service": "census",
        "matches": [
            {
                "latitude": 30.2672,
                "longitude": -97.7431,
                "address": "1200 EXAMPLE PKWY, AUSTIN, TX, 78701",
            }
        ],
        "credit": None,
    }
    assert web.asked[0].startswith(geocoding.CENSUS + "?")
    # The suite does not move the position, and is not sent.
    assert web.query() == {
        "street": "1200 Example Pkwy",
        "city": "Austin",
        "state": "TX",
        "zip": "78701",
        "benchmark": "Public_AR_Current",
        "format": "json",
    }


def test_nominatim_takes_the_rest_and_its_credit_comes_with_it() -> None:
    web = Web(NOMINATIM_ANSWER, NOMINATIM_ANSWER)
    answer = client(BOTH, web).post(
        "/api/geocoding", json={"city": "Ottawa", "country": "Canada"}
    )
    assert answer.json()["service"] == "nominatim"
    assert answer.json()["credit"] == OSM_CREDIT == "© OpenStreetMap contributors"
    assert [m["address"] for m in answer.json()["matches"]] == [
        "Ottawa, Ontario, Canada",
        "Ottawa, Illinois",
    ]
    assert answer.json()["matches"][0]["latitude"] == 45.4209
    assert web.asked[0].startswith(f"{NOMINATIM}/search?")
    assert web.query() == {"city": "Ottawa", "country": "Canada", "format": "jsonv2"}

    # A US address without a street is one the Census geocoder cannot take.
    client(BOTH, web).post("/api/geocoding", json={"city": "Ottawa", "state": "IL"})
    assert web.query() == {"city": "Ottawa", "state": "IL", "format": "jsonv2"}


@pytest.mark.parametrize(
    ("census", "nominatim", "address", "service"),
    [
        (True, True, {"address1": "1 Example St", "country": "USA"}, "census"),
        (True, True, {"address1": "1 Example St", "country": "Canada"}, "nominatim"),
        (
            True,
            False,
            {"address1": "1 Example St", "country": "united states"},
            "census",
        ),
        (True, False, {"address1": "1 Example St", "country": "Canada"}, None),
        (True, False, {"city": "Austin", "state": "TX"}, None),
        (False, True, {"address1": "1 Example St", "state": "TX"}, "nominatim"),
        (False, True, {"address1": " ", "city": ""}, None),
        (False, False, {"address1": "1 Example St"}, None),
    ],
)
def test_each_address_goes_to_the_service_that_can_take_it(
    census: bool, nominatim: bool, address: dict[str, str], service: str | None
) -> None:
    settings = GeocodingSettings(
        census=census, nominatim=NOMINATIM if nominatim else ""
    )
    assert Geocoder(settings, Web()).service(Address(**address)) == service


@pytest.mark.parametrize(
    ("settings", "address", "said"),
    [
        (GeocodingSettings(), {"city": "Austin"}, "No geocoding service is on"),
        (
            GeocodingSettings(census=True),
            {"city": "Ottawa", "country": "Canada"},
            "The Census geocoder finds only US addresses with a street",
        ),
        (BOTH, {"address1": "  "}, "Give an address"),
    ],
)
def test_without_a_service_for_the_address_the_answer_says_why(
    settings: GeocodingSettings, address: dict[str, str], said: str
) -> None:
    web = Web()
    response = client(settings, web).post("/api/geocoding", json=address)
    assert (response.status_code, response.json()) == (409, {"detail": said})
    assert web.asked == []


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (ReleaseError("URL: timed out"), "The Census geocoder failed: timed out"),
        (
            ReleaseError("URL: HTTP 503 Service Unavailable"),
            "The Census geocoder failed: HTTP 503 Service Unavailable",
        ),
        (b"<html>", "The Census geocoder gave an answer Sunstone cannot read"),
        ({"result": {}}, "The Census geocoder gave an answer Sunstone cannot read"),
        (
            {"result": {"addressMatches": [{"coordinates": {"x": "west"}}]}},
            "The Census geocoder gave an answer Sunstone cannot read",
        ),
    ],
)
def test_a_service_that_fails_is_a_bad_gateway(answer: object, said: str) -> None:
    class Failing(Web):
        def __call__(self, url: str) -> bytes:
            if isinstance(answer, ReleaseError):
                # As https_getter says it: the URL, then what went wrong.
                raise ReleaseError(str(answer).replace("URL", url))
            return super().__call__(url)

    response = client(BOTH, Failing(answer)).post(
        "/api/geocoding", json={"address1": "1 Example St", "state": "TX"}
    )
    assert (response.status_code, response.json()) == (502, {"detail": said})


def test_a_nominatim_answer_that_is_not_a_list_cannot_be_read() -> None:
    geocoder = Geocoder(BOTH, Web({"error": "no"}))
    with pytest.raises(GeocodingError, match="Nominatim server gave an answer"):
        geocoder.find(Address(city="Ottawa", country="Canada"))


def test_nominatim_is_asked_no_more_than_once_a_second() -> None:
    now = [100.0]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    web = Web(*[NOMINATIM_ANSWER] * 3, CENSUS_ANSWER)
    geocoder = Geocoder(BOTH, web, clock=lambda: now[0], sleep=sleep)
    abroad = Address(city="Ottawa", country="Canada")
    geocoder.find(abroad)
    now[0] += 0.25
    geocoder.find(abroad)
    assert slept == [0.0, pytest.approx(0.75)]
    now[0] += 5
    geocoder.find(abroad)
    geocoder.find(Address(address1="1 Example St", state="TX"))
    # The Census Bureau sets no such limit.
    assert slept == [0.0, pytest.approx(0.75), 0.0]


@pytest.fixture
def direct(monkeypatch: pytest.MonkeyPatch) -> None:
    """No proxy from the environment."""
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def served(direct: None) -> Generator[tuple[str, list[str]]]:
    """A Nominatim stand-in on 127.0.0.1, keeping each request's User-Agent;
    it takes a second to answer a search for ``slow``."""
    agents: list[str] = []

    class Nominatim(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            agents.append(self.headers["User-Agent"])
            if "slow" in self.path:
                time.sleep(1)
            body = json.dumps(NOMINATIM_ANSWER).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Nominatim)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", agents
    server.shutdown()


def test_the_server_asks_as_sunstone(served: tuple[str, list[str]]) -> None:
    url, agents = served
    geocoder = Geocoder(GeocodingSettings(nominatim=url), web_getter())
    found = geocoder.find(Address(city="Ottawa", country="Canada"))
    assert [m.address for m in found.matches][0] == "Ottawa, Ontario, Canada"
    assert agents == [f"Sunstone/{version('sunstone')}"]


def test_a_service_that_does_not_answer_in_time_fails(
    served: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, _ = served
    monkeypatch.setattr(geocoding, "TIMEOUT_S", 0.2)
    geocoder = Geocoder(GeocodingSettings(nominatim=url), web_getter())
    with pytest.raises(
        GeocodingError, match=r"^The Nominatim server did not answer in 0\.2 s$"
    ):
        geocoder.find(Address(city="slow"))


def test_a_service_that_cannot_be_reached_says_so_plainly(direct: None) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{s.getsockname()[1]}"
    geocoder = Geocoder(GeocodingSettings(nominatim=closed), web_getter())
    with pytest.raises(GeocodingError) as failed:
        geocoder.find(Address(city="Ottawa"))
    assert str(failed.value) == (
        "The Nominatim server could not be reached: Connection refused"
    )


def test_an_http_server_is_asked_through_the_proxy(
    served: tuple[str, list[str]],
) -> None:
    # The stand-in answers as the proxy: the server's own name is not in DNS.
    proxy, agents = served
    nominatim = GeocodingSettings(nominatim="http://nominatim.example.invalid")
    found = Geocoder(nominatim, web_getter(proxy=proxy)).find(Address(city="Ottawa"))
    assert found.matches[0].address == "Ottawa, Ontario, Canada"
    assert len(agents) == 1


def test_a_broken_ca_certificate_fails_a_lookup_not_the_start(
    served: tuple[str, list[str]], tmp_path: Path
) -> None:
    url, agents = served
    (tmp_path / "broken.pem").write_text("not a certificate\n", encoding="utf-8")
    get = web_getter(tmp_path, strict=True, proxy=None)
    geocoder = Geocoder(GeocodingSettings(nominatim=url), get)
    with pytest.raises(GeocodingError) as failed:
        geocoder.find(Address(city="Ottawa"))
    said = str(failed.value)
    assert said.startswith(f"The Nominatim server failed: {tmp_path / 'broken.pem'}")
    assert "not a PEM CA certificate" in said
    assert agents == []


def test_serve_hands_the_proxy_and_tls_choices_to_the_lookups(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    made: list[tuple[Path | None, bool, str | None]] = []

    def spy(ca_dir: Path | None, strict: bool, proxy: str | None) -> Getter:
        made.append((ca_dir, strict, proxy))
        return Web()

    monkeypatch.setattr("sunstone.api.web_getter", spy)
    monkeypatch.setenv("SUNSTONE_TOPOLOGY", str(SAMPLE))
    monkeypatch.setenv(
        "SUNSTONE_UPDATE",
        '{"https_proxy": "http://proxy.example.net:3128", "tls_strict_x509": false}',
    )
    monkeypatch.setenv("SUNSTONE_CA_DIR", str(tmp_path))
    app_from_env()
    assert made == [(tmp_path, False, "http://proxy.example.net:3128")]
