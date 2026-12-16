# Copyright 2026 Robert Patrick
# SPDX-License-Identifier: Apache-2.0
"""Tests for the gazetteer tool: names without type words, one line for each
name, and a point inside each state.

Dependencies:
    pytest: Test runner.
    gazetteer: The module under test, imported from this directory.

Safety:
    Reads and writes only under ``tmp_path``; nothing is downloaded.

Example:
    $ cd backend && uv run pytest ../tools/gazetteer
"""

import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gazetteer import (  # noqa: E402
    build,
    middle,
    names,
    place_lines,
    read,
    state_lines,
    zip_lines,
)

# The columns the tool reads, of the Census places file's 13.
PLACES = """USPS|NAME|LSAD|FUNCSTAT|ALAND|INTPTLAT|INTPTLONG
TN|Nashville-Davidson metropolitan government (balance)|00|F|1230|36.1718|-86.785
TX|Austin city|25|A|839000000|30.298600|-97.754100
TX|Austin CDP|57|S|9000000|31.000000|-98.000000
TX|Winston-Salem town|43|A|1000|33.000000|-99.000000
ID|Boise City city|25|A|220000000|43.598100|-116.231600
CA|San Buenaventura (Ventura) city|25|A|56000000|34.267800|-119.254200
HI|Urban Honolulu CDP|57|S|156000000|21.324300|-157.847600
"""


def rows(text: str) -> list[dict[str, str]]:
    """A Census file's rows, as the tool reads them."""
    header, *lines = text.strip().splitlines()
    keys = header.split("|")
    return [dict(zip(keys, line.split("|"), strict=True)) for line in lines]


def test_names_leave_out_type_words_and_add_the_city_of_a_consolidated_one() -> None:
    found = [names(r) for r in rows(PLACES)]
    assert found == [
        ["Nashville-Davidson", "Nashville"],
        ["Austin"],
        ["Austin"],
        ["Winston-Salem"],
        ["Boise City"],
        ["San Buenaventura", "Ventura"],
        ["Urban Honolulu", "Honolulu"],
    ]


def test_each_name_is_in_the_data_once_the_city_with_a_government_first() -> None:
    lines = place_lines(rows(PLACES))
    assert lines == sorted(lines)
    assert "TX\tAustin\t30.2986\t-97.7541" in lines
    assert not [line for line in lines if "\t31.0\t" in line]
    assert "TN\tNashville\t36.1718\t-86.785" in lines
    assert "CA\tVentura\t34.2678\t-119.2542" in lines
    assert len(lines) == 9


def test_a_state_point_is_a_county_point_even_across_the_180th_meridian() -> None:
    # Two counties either side of the meridian, and one far to the east: the
    # middle is near the meridian, not at longitude 0.
    points = [(52.0, 179.6, 1.0), (52.0, -179.6, 1.0), (61.0, -150.0, 0.1)]
    assert middle(points) in {(52.0, 179.6), (52.0, -179.6)}
    states = rows("STATE|STATEFP|STATENS|STATE_NAME\nAK|02|01785533|Alaska")
    counties = rows(
        "USPS|GEOID|NAME|ALAND|INTPTLAT|INTPTLONG\n"
        "AK|02016|West|1000|51.9|+179.6\n"
        "AK|02020|Middle|1000|61.2|-149.3\n"
        "AK|02090|North|1000|64.7|-146.5"
    )
    assert state_lines(states, counties) == ["AK\tAlaska\t61.2\t-149.3"]
    with pytest.raises(ValueError):
        middle([])


def test_zip_codes_keep_their_leading_zeros() -> None:
    zcta = rows(
        "GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG\n"
        "75201|860Z200US75201|1|0|1|0|32.788310|-96.799590\n"
        "00601|860Z200US00601|1|0|1|0|18.180555|-66.749961"
    )
    assert zip_lines(zcta) == ["00601\t18.1806\t-66.75", "75201\t32.7883\t-96.7996"]


def test_build_reads_the_census_files_zipped_or_not(tmp_path: Path) -> None:
    census = tmp_path / "census"
    census.mkdir()
    with zipfile.ZipFile(census / "places.zip", "w") as archive:
        archive.writestr("2025_Gaz_place_national.txt", PLACES)
    (census / "zip.txt").write_text(
        "GEOID|INTPTLAT|INTPTLONG\n75201|32.78831|-96.79959\n", encoding="utf-8"
    )
    (census / "counties.txt").write_text(
        "USPS|ALAND|INTPTLAT|INTPTLONG\nTX|5|31.2|-99.4\n", encoding="utf-8"
    )
    (census / "states.txt").write_text(
        "STATE|STATE_NAME\nTX|Texas\nGU|Guam\n", encoding="utf-8"
    )
    paths = {
        "zip": census / "zip.txt",
        "places": census / "places.zip",
        "counties": census / "counties.txt",
        "states": census / "states.txt",
    }
    assert read(paths["places"])[1]["NAME"] == "Austin city"
    out = tmp_path / "out"
    assert build(paths, out) == {"zip.txt": 1, "places.txt": 9, "states.txt": 1}
    assert (out / "states.txt").read_text(
        encoding="utf-8"
    ) == "TX\tTexas\t31.2\t-99.4\n"
