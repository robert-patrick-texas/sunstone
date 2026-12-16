import json
from importlib.resources import files

import pytest

from sunstone.ports import NAMES, TYPES, name_key

CONTRACT = json.loads(NAMES.read_text(encoding="utf-8"))
VECTORS = [v for v in CONTRACT["vectors"] if v["source"] != "proposed"]
PROPOSED = [v for v in CONTRACT["vectors"] if v["source"] == "proposed"]


@pytest.mark.parametrize("vector", VECTORS, ids=lambda v: v["given"])
def test_every_vector_not_proposed_gives_its_key(vector: dict) -> None:
    assert name_key(vector["given"]) == vector["key"]


@pytest.mark.parametrize("vector", PROPOSED, ids=lambda v: v["given"])
def test_a_proposed_form_is_not_written_out(vector: dict) -> None:
    # Until a check against real devices confirms it (netops-contract D-08).
    given = vector["given"]
    assert name_key(given) == given.lower() != vector["key"]


def test_the_table_leaves_out_only_what_the_file_marks_proposed() -> None:
    for t in CONTRACT["types"]:
        forms = {t["canonical"], *t["short"], *t["aliases"]}
        if "proposed" in t["status"]:
            assert forms - TYPES.keys(), t["canonical"]
        else:
            assert forms <= TYPES.keys(), t["canonical"]
    assert TYPES["eth"] == "ethernet"
    assert "et" not in TYPES


@pytest.mark.parametrize(
    ("given", "key"),
    [
        ("TenGigabitEthernet1/0/1", "tengigabitethernet1/0/1"),
        ("te1/0/1", "tengigabitethernet1/0/1"),
        ("Tunnel5", "tunnel5"),
        ("Tu5", "tunnel5"),
        ("mgmt0", "mgmt0"),
        ("", ""),
    ],
)
def test_a_name_is_compared_in_one_form(given: str, key: str) -> None:
    assert name_key(given) == key


def test_the_copy_keeps_its_license() -> None:
    assert (files("sunstone") / "netops-contract" / "LICENSE.md").is_file()
