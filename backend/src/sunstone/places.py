"""Where a site goes on the map: its own coordinates, or an approximate
position worked out from its address.

The approximate positions come from the US Census Bureau's 2025 gazetteer
files, which are public domain, kept in ``gazetteer/`` beside this module
(``tools/gazetteer`` rebuilds them): a point inside each ZIP code's area,
each place, and each state. They are read once, when first needed, and
only for a US address.
"""

import functools
import re
import unicodedata
from dataclasses import dataclass
from importlib.resources import files

from sunstone.model import PositionSource, Site, SitePosition

GAZETTEER = files("sunstone") / "gazetteer"
US_NAMES = frozenset({"us", "usa", "united states", "united states of america"})
# A ZIP code, or ZIP+4, whose first five digits name its area.
ZIP = re.compile(r"(\d{5})(?:[-\s]?\d{4})?")
# Words written two ways in place names: the Census writes St. and spells
# out Mount and Fort; the Postal Service spells out Saint too.
SAME_WORDS = {"saint": "st", "sainte": "ste", "mt": "mount", "ft": "fort"}

Point = tuple[float, float]
"""Latitude and longitude."""


@dataclass(frozen=True)
class Gazetteer:
    """The Census points, by what an address can name."""

    zips: dict[str, Point]
    """By five-digit ZIP code."""
    places: dict[tuple[str, str], tuple[str, Point]]
    """By state code and folded name, with the place's name as written."""
    states: dict[str, tuple[str, Point]]
    """By folded USPS code and folded name, with the code."""


def in_us(country: str | None) -> bool:
    """Whether an address's country is the US, as a blank one is taken to be.

    Args:
        country: The country as written.

    Returns:
        True for none, a blank, or US, USA, United States, or United States
        of America, in any case, with or without periods (U.S.A.).

    Raises:
        None
    """
    name = (country or "").replace(".", "").strip().lower()
    return not name or name in US_NAMES


def fold(name: str) -> str:
    """A place's name in the one form for comparing it, however it is written.

    Args:
        name: A city or state, such as ``Saint Mary's`` or ``Winston-Salem``.

    Returns:
        The name in lower case, without accents, periods, or apostrophes,
        with hyphens as spaces, one space between words, and Saint, Sainte,
        Mt, and Ft as St, Ste, Mount, and Fort: ``st marys``,
        ``winston salem``.

    Raises:
        None
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = re.sub(r"[.']", "", plain.lower()).replace("-", " ").split()
    return " ".join(SAME_WORDS.get(w, w) for w in words)


def _rows(name: str) -> list[list[str]]:
    """The tab-separated fields of each line of one gazetteer file."""
    text = (GAZETTEER / name).read_text(encoding="utf-8")
    return [line.split("\t") for line in text.splitlines()]


@functools.cache
def gazetteer() -> Gazetteer:
    """The gazetteer files, read once.

    Returns:
        Their points, by ZIP code, by state and place, and by state.

    Raises:
        OSError: If a file is missing from the package.
    """
    places: dict[tuple[str, str], tuple[str, Point]] = {}
    for state, name, lat, lon in _rows("places.txt"):
        places[(state, fold(name))] = (name, (float(lat), float(lon)))
    # A city the Census names with "City" after it, as Boise City, goes by
    # its plain name too, where no place in its state has that name.
    for (state, folded), place in list(places.items()):
        if folded.endswith(" city"):
            places.setdefault((state, folded.removesuffix(" city")), place)
    states: dict[str, tuple[str, Point]] = {}
    for code, name, lat, lon in _rows("states.txt"):
        states[fold(code)] = states[fold(name)] = (code, (float(lat), float(lon)))
    return Gazetteer(
        zips={code: (float(lat), float(lon)) for code, lat, lon in _rows("zip.txt")},
        places=places,
        states=states,
    )


def _approximate(point: Point, source: PositionSource, detail: str) -> SitePosition:
    """A position worked out from an address."""
    return SitePosition(
        latitude=point[0], longitude=point[1], source=source, detail=detail
    )


def position(site: Site) -> SitePosition | None:
    """Where a site goes on the map.

    Args:
        site: The site.

    Returns:
        Its own coordinates. Without them, for a US address, an approximate
        position from the first of these the gazetteer has: its ZIP code
        (ZIP+4 by its first five digits), its city with its state, its
        state. None when nothing gives one: the site needs a location.

    Raises:
        OSError: If a gazetteer file is missing from the package.
    """
    if site.latitude is not None and site.longitude is not None:
        return SitePosition(
            latitude=site.latitude,
            longitude=site.longitude,
            source="coordinates",
            detail=None,
        )
    if not in_us(site.country):
        return None
    known = gazetteer()
    code = ZIP.fullmatch((site.postal_code or "").strip())
    if code and (point := known.zips.get(code[1])):
        return _approximate(point, "postal_code", code[1])
    state = known.states.get(fold(site.state or ""))
    if state is None:
        return None
    usps, point = state
    place = known.places.get((usps, fold(site.city or "")))
    if place:
        name, at = place
        return _approximate(at, "city", f"{name}, {usps}")
    return _approximate(point, "state", usps)
