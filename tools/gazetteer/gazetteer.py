# Copyright 2026 Robert Patrick
# SPDX-License-Identifier: Apache-2.0
"""Build the gazetteer data Sunstone ships, from the US Census Bureau's files.

A site without coordinates gets an approximate position from its address
(``backend/src/sunstone/places.py``). This tool writes what that lookup
reads into ``backend/src/sunstone/gazetteer/``, from the Census Bureau's 2025
gazetteer files and its list of states, which are public domain:

- ``zip.txt``: each ZIP code's area (ZCTA) and its internal point.
- ``places.txt``: each place by state and name, without the type word the
  Census writes after the name (city, town, CDP, and the like), and its
  internal point. A consolidated city and county is also found by the
  city's name alone (Nashville for Nashville-Davidson). A place with a
  second name in brackets is found by either name, and one with a second
  name after a comma by its first name too.
- ``states.txt``: each state's USPS code, its name, and a point inside it:
  the internal point of its county nearest the middle of its counties.

Each line holds tab-separated fields, latitude and longitude to four
decimals, and the lines are sorted. Where two places in a state have one
name, the one that has a government wins, then the larger.

Dependencies:
    sunstone.places.fold: The form names are compared in, so that the data
        holds each name the lookup can ask for once. Run it in ``backend/``.

Safety:
    Downloads four public files over HTTPS into a temporary directory, or
    into the one given, and writes only the three files above.

Example:
    $ make places
    $ cd backend && uv run python ../tools/gazetteer/gazetteer.py --files /tmp/census
"""

import argparse
import csv
import io
import math
import re
import sys
import tempfile
import urllib.request
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from sunstone.places import fold

# The Census Bureau publishes new gazetteer files each year.
YEAR = 2025
CENSUS = "https://www2.census.gov/geo/docs"
GAZETTEER = f"{CENSUS}/maps-data/data/gazetteer/{YEAR}_Gazetteer/{YEAR}_Gaz"
SOURCES = {
    "zip": f"{GAZETTEER}_zcta_national.zip",
    "places": f"{GAZETTEER}_place_national.zip",
    "counties": f"{GAZETTEER}_counties_national.zip",
    "states": f"{CENSUS}/reference/codes2020/national_state2020.txt",
}
OUT = Path(__file__).resolve().parents[2] / "backend" / "src" / "sunstone" / "gazetteer"
# The type word the Census writes after a place's name (its LSAD), and
# "(balance)" for the part of a consolidated city outside its other places.
TYPE_WORDS = re.compile(
    r"(?: \(balance\))?"
    r"(?: (?:city and borough|(?:consolidated|metropolitan|metro|unified) government"
    r"|urban county|municipality|corporation|comunidad|zona urbana|borough"
    r"|village|city|town|CDP))?(?: \(balance\))?$"
)
# Kinds of consolidated city and county, named city-county: Nashville-Davidson.
CONSOLIDATED = frozenset({"00", "CG", "MG", "UC", "UG"})

Row = dict[str, str]


def download(directory: Path) -> dict[str, Path]:
    """Download the Census files a directory does not have yet.

    Args:
        directory: Where they go.

    Returns:
        Each file's path, by what it holds.

    Raises:
        OSError: If a file cannot be downloaded or written.
    """
    paths = {}
    for what, url in SOURCES.items():
        path = directory / url.rsplit("/", 1)[1]
        if not path.exists():
            print(f"gazetteer: downloading {url}", file=sys.stderr)
            request = urllib.request.Request(url, headers={"User-Agent": "sunstone"})
            with urllib.request.urlopen(request, timeout=120) as answer:
                path.write_bytes(answer.read())
        paths[what] = path
    return paths


def read(path: Path) -> list[Row]:
    """The rows of a Census file, pipe-separated, in a ZIP file or not.

    Args:
        path: The file.

    Returns:
        Each row, by column name.

    Raises:
        OSError: If it cannot be read.
        zipfile.BadZipFile: If it ends in .zip and is not one.
    """
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            text = archive.read(archive.namelist()[0]).decode("utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    rows = csv.DictReader(io.StringIO(text), delimiter="|")
    return [{k.strip(): v.strip() for k, v in row.items()} for row in rows]


def _point(row: Row) -> tuple[float, float]:
    """A row's internal point, as latitude and longitude."""
    return float(row["INTPTLAT"]), float(row["INTPTLONG"])


def _line(*fields: object) -> str:
    """One line of a data file; a number to four decimals."""
    return "\t".join(
        str(round(f, 4)) if isinstance(f, float) else str(f) for f in fields
    )


def zip_lines(rows: Iterable[Row]) -> list[str]:
    """Each ZIP code's area and its internal point.

    Args:
        rows: The ZCTA file's rows.

    Returns:
        ``ZIP, latitude, longitude`` lines, sorted.

    Raises:
        KeyError: If a column is missing.
    """
    return sorted(_line(r["GEOID"], *_point(r)) for r in rows)


def names(row: Row) -> list[str]:
    """The names a place is found by, its own first.

    Args:
        row: A row of the places file.

    Returns:
        Its name without its type word; for a name with another in
        brackets, each instead. Then the first name of one with another
        after a comma; the city's part of a consolidated city and county;
        and Honolulu for Urban Honolulu.

    Raises:
        KeyError: If a column is missing.
    """
    name = TYPE_WORDS.sub("", row["NAME"])
    if bracket := re.fullmatch(r"(.+) \((.+)\)", name):
        return [bracket[1], bracket[2]]
    found = [name]
    if ", " in name:
        found.append(name.split(", ")[0])
    if row["LSAD"] in CONSOLIDATED and (city := re.split(r"[-/]", name)[0]) != name:
        found.append(city)
    if name.startswith("Urban "):
        found.append(name.removeprefix("Urban "))
    return found


def place_lines(rows: Iterable[Row]) -> list[str]:
    """Each place, by state and each of its names, and its internal point.

    Args:
        rows: The places file's rows.

    Returns:
        ``state, name, latitude, longitude`` lines, sorted, one for each
        name a state's places can be asked for by: its own name wins over
        another's second name, then a place that has a government (not a
        Census-designated place), then the larger.

    Raises:
        KeyError: If a column is missing.
    """
    best: dict[tuple[str, str], tuple[tuple[bool, bool, int], str]] = {}
    for row in rows:
        for n, name in enumerate(names(row)):
            rank = (n > 0, row["FUNCSTAT"] != "A", -int(row["ALAND"]))
            key = (row["USPS"], fold(name))
            if key not in best or rank < best[key][0]:
                best[key] = (rank, _line(row["USPS"], name, *_point(row)))
    return sorted(line for _, line in best.values())


def middle(points: Sequence[tuple[float, float, float]]) -> tuple[float, float]:
    """The point nearest the middle of some others, weighted.

    Args:
        points: Latitude, longitude, and weight of each.

    Returns:
        The latitude and longitude of the one nearest their weighted middle,
        worked out on the sphere, so that a state across the 180th meridian
        has its middle where it should.

    Raises:
        ValueError: If there are none.
    """
    if not points:
        raise ValueError("no points")

    def vector(lat: float, lon: float) -> tuple[float, float, float]:
        la, lo = math.radians(lat), math.radians(lon)
        return math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)

    total = [0.0, 0.0, 0.0]
    for lat, lon, weight in points:
        for i, v in enumerate(vector(lat, lon)):
            total[i] += weight * v
    # The nearest point on the sphere is the one most in the middle's direction.
    lat, lon, _ = max(
        points,
        key=lambda p: sum(
            a * b for a, b in zip(vector(p[0], p[1]), total, strict=True)
        ),
    )
    return lat, lon


def state_lines(states: Iterable[Row], counties: Iterable[Row]) -> list[str]:
    """Each state that has counties, by code and name, and a point inside it.

    Args:
        states: The list of states' rows.
        counties: The counties file's rows.

    Returns:
        ``code, name, latitude, longitude`` lines, sorted: the internal
        point of the county nearest the middle of the state's counties,
        weighted by their land area. The point is inside the county, and so
        inside the state, where a plain middle might not be.

    Raises:
        KeyError: If a column is missing.
    """
    by_state: dict[str, list[tuple[float, float, float]]] = {}
    for row in counties:
        point = (*_point(row), float(row["ALAND"]))
        by_state.setdefault(row["USPS"], []).append(point)
    return sorted(
        _line(row["STATE"], row["STATE_NAME"], *middle(by_state[row["STATE"]]))
        for row in states
        if row["STATE"] in by_state
    )


def build(paths: dict[str, Path], out: Path) -> dict[str, int]:
    """Write the three data files.

    Args:
        paths: The Census files, by what they hold.
        out: The directory they go in.

    Returns:
        How many lines each file has, by its name.

    Raises:
        OSError: If a file cannot be read or written.
        KeyError: If a Census file lacks a column.
    """
    written = {
        "zip.txt": zip_lines(read(paths["zip"])),
        "places.txt": place_lines(read(paths["places"])),
        "states.txt": state_lines(read(paths["states"]), read(paths["counties"])),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, lines in written.items():
        (out / name).write_text("".join(f"{line}\n" for line in lines), "utf-8")
    return {name: len(lines) for name, lines in written.items()}


def main(argv: Sequence[str] | None = None) -> int:
    """Download the Census files, unless given, and write the data files.

    Args:
        argv: The command line's arguments, or None for the process's.

    Returns:
        The exit status: 0.

    Raises:
        OSError: If a file cannot be downloaded, read, or written.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--files",
        type=Path,
        help="a directory to keep the Census files in, and to read those it "
        "has from (default: a temporary one)",
    )
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as temporary:
        directory = args.files or Path(temporary)
        directory.mkdir(parents=True, exist_ok=True)
        counts = build(download(directory), OUT)
    for name, count in counts.items():
        print(f"gazetteer: {OUT / name}: {count} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
