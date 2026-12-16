"""Finding a site's position from its address, online.

The settings file's ``[geocoding]`` section turns on two services: the US
Census Bureau's geocoder, for a US address with a street, and a Nominatim
server, for any address. When both are on, the Census Bureau's takes the
US addresses it can, and Nominatim the rest.

The server asks them, never the browser, as self-update asks GitHub:
through its proxy, trusting the CA certificates in ``ca.d``
(``sunstone.update.releases``). Nominatim's usage policy asks for no more
than one request a second, and for its credit, © OpenStreetMap
contributors, to be shown with what it finds.
"""

import functools
import json
import ssl
import threading
import time
import urllib.error
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict

from sunstone.places import in_us
from sunstone.settings import GeocodingSettings
from sunstone.update.releases import Getter, ReleaseError, https_getter

CENSUS = "https://geocoding.geo.census.gov/geocoder/locations/address"
CENSUS_BENCHMARK = "Public_AR_Current"
OSM_CREDIT = "© OpenStreetMap contributors"
TIMEOUT_S = 10
# Nominatim's usage policy: an absolute maximum of one request a second.
NOMINATIM_GAP_S = 1.0

Service = Literal["census", "nominatim"]
NAMES: dict[Service, str] = {
    "census": "The Census geocoder",
    "nominatim": "The Nominatim server",
}


class GeocodingServices(BaseModel):
    """Which services find a site's position online."""

    census: bool
    """The US Census Bureau's geocoder, for US addresses."""
    nominatim: bool
    """A Nominatim server, for any address."""


class Address(BaseModel):
    """An address to find a position for, with a site's address fields."""

    model_config = ConfigDict(extra="forbid")

    address1: str | None = None
    address2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None


class GeocodeMatch(BaseModel):
    """A place a service found for an address."""

    latitude: float
    longitude: float
    address: str
    """The address as the service gives it."""


class Geocoded(BaseModel):
    """What a service found for an address, best match first."""

    service: Service
    matches: list[GeocodeMatch]
    credit: str | None
    """What the service asks to be shown with its matches: ``© OpenStreetMap
    contributors`` for Nominatim; None for the Census Bureau."""


class NoService(Exception):
    """No service that is on takes the address."""


class GeocodingError(Exception):
    """A service failed, did not answer in time, or gave an answer that
    cannot be read."""


def web_getter(
    ca_dir: Path | None = None, strict: bool = True, proxy: str | None = None
) -> Getter:
    """A way to fetch URLs as self-update does, as Sunstone, for 10 s at most.

    Args:
        ca_dir: CA certificates trusted besides the host's bundle.
        strict: Check certificates against the strict X.509 profile.
        proxy: ``http://HOST:PORT`` to go through, for http and https
            alike, or None for ``HTTPS_PROXY`` and ``HTTP_PROXY`` from the
            environment, if set.

    Returns:
        Fetches a URL and returns the body. It raises ``ReleaseError`` as
        self-update's does, and if a file in ``ca_dir`` is not a PEM
        certificate: it reads them at its first use, so that such a file
        fails a lookup, not the server's start.

    Raises:
        None
    """

    @functools.cache
    def made() -> Getter:
        return https_getter(
            ca_dir,
            strict,
            proxy,
            user_agent=f"Sunstone/{version('sunstone')}",
            timeout=TIMEOUT_S,
        )

    def get(url: str) -> bytes:
        return made()(url)

    return get


def _failure(error: ReleaseError, url: str) -> str:
    """What went wrong with a request, in plain words.

    Args:
        error: What fetching the URL raised.
        url: The URL, which its message starts with.

    Returns:
        ``did not answer in 10 s``, ``could not be reached: Connection
        refused``, or ``failed:`` and the message, such as ``HTTP 503 Service
        Unavailable``.

    Raises:
        None
    """
    cause = error.__cause__
    if isinstance(cause, urllib.error.URLError) and not isinstance(
        cause, urllib.error.HTTPError
    ):
        # It did not connect.
        cause = cause.reason
        if isinstance(cause, OSError) and not isinstance(
            cause, (TimeoutError, ssl.SSLError)
        ):
            return f"could not be reached: {cause.strerror or cause}"
    if isinstance(cause, TimeoutError):
        return f"did not answer in {TIMEOUT_S:g} s"
    return "failed: " + str(error).removeprefix(f"{url}: ")


def _query(**fields: str | None) -> str:
    """URL query parameters, leaving out the blank ones."""
    return urlencode({k: v.strip() for k, v in fields.items() if v and v.strip()})


def _said(address: Address) -> bool:
    """Whether an address has anything in it that a service is sent."""
    sent = (address.address1, address.city, address.state, address.postal_code)
    return any((v or "").strip() for v in (*sent, address.country))


def _census(body: Any) -> list[GeocodeMatch]:
    """The matches in the Census geocoder's answer."""
    return [
        GeocodeMatch(
            latitude=m["coordinates"]["y"],
            longitude=m["coordinates"]["x"],
            address=m["matchedAddress"],
        )
        for m in body["result"]["addressMatches"]
    ]


def _nominatim(body: Any) -> list[GeocodeMatch]:
    """The matches in a Nominatim server's answer."""
    if not isinstance(body, list):
        raise TypeError("not a list")
    return [
        GeocodeMatch(
            latitude=float(p["lat"]),
            longitude=float(p["lon"]),
            address=p["display_name"],
        )
        for p in body
    ]


class Geocoder:
    """Finds positions for addresses with the services the settings turn on."""

    def __init__(
        self,
        settings: GeocodingSettings,
        get: Getter,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Set up the services.

        Args:
            settings: Which services are on.
            get: Fetches a URL and returns the body, raising ``ReleaseError``
                when it cannot.
            clock: Seconds, for spacing Nominatim's requests.
            sleep: Waits some seconds.

        Raises:
            None
        """
        self.settings = settings
        self._get = get
        self._clock = clock
        self._sleep = sleep
        # One Nominatim request at a time, each a second after the last began.
        self._turn = threading.Lock()
        self._last = float("-inf")

    def services(self) -> GeocodingServices:
        """Which services are on.

        Returns:
            Each service, and whether it is on.

        Raises:
            None
        """
        return GeocodingServices(
            census=self.settings.census, nominatim=bool(self.settings.nominatim)
        )

    def service(self, address: Address) -> Service | None:
        """The service for an address.

        Args:
            address: The address.

        Returns:
            The Census geocoder for a US address with a street, when it is
            on; else Nominatim, when it is on and the address says anything;
            else None.

        Raises:
            None
        """
        street = (address.address1 or "").strip()
        if self.settings.census and street and in_us(address.country):
            return "census"
        if self.settings.nominatim and _said(address):
            return "nominatim"
        return None

    def find(self, address: Address) -> Geocoded:
        """Find positions for an address with the service for it.

        Args:
            address: The address.

        Returns:
            What the service found, best match first.

        Raises:
            NoService: If no service that is on takes the address; the
                message says why.
            GeocodingError: If the service fails, does not answer in time,
                or gives an answer that cannot be read; the message says
                which service and what went wrong.
        """
        service = self.service(address)
        if service is None:
            if not _said(address):
                raise NoService("Give an address")
            if self.settings.census:
                raise NoService(
                    "The Census geocoder finds only US addresses with a street"
                )
            raise NoService("No geocoding service is on")
        # address2, a suite or a floor, is left out: it does not move the
        # position, and it puts both services off.
        if service == "census":
            url = f"{CENSUS}?" + _query(
                street=address.address1,
                city=address.city,
                state=address.state,
                zip=address.postal_code,
                benchmark=CENSUS_BENCHMARK,
                format="json",
            )
        else:
            url = f"{self.settings.nominatim}/search?" + _query(
                street=address.address1,
                city=address.city,
                state=address.state,
                postalcode=address.postal_code,
                country=address.country,
                format="jsonv2",
            )
        body = self._fetch(service, url)
        try:
            answer = json.loads(body)
            matches = _census(answer) if service == "census" else _nominatim(answer)
        except (KeyError, TypeError, ValueError) as e:
            raise GeocodingError(
                f"{NAMES[service]} gave an answer Sunstone cannot read"
            ) from e
        credit = OSM_CREDIT if service == "nominatim" else None
        return Geocoded(service=service, matches=matches, credit=credit)

    def _fetch(self, service: Service, url: str) -> bytes:
        """Fetch a service's answer, Nominatim's no more than once a second.

        Raises:
            GeocodingError: If the service fails or does not answer in time.
        """
        try:
            if service == "nominatim":
                with self._turn:
                    self._sleep(max(0.0, self._last + NOMINATIM_GAP_S - self._clock()))
                    self._last = self._clock()
                    body = self._get(url)
            else:
                body = self._get(url)
        except ReleaseError as e:
            raise GeocodingError(f"{NAMES[service]} {_failure(e, url)}") from e
        return body
