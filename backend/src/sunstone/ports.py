"""Port names in the one form for comparing them, the form hirdir and vakr use.

The rule and its table are netops-contract's ``interface-names.json``,
copied with its license into ``netops-contract/`` beside this module. A
short form or alias the file marks as proposed is not used until it is
checked against names from real devices (netops-contract D-08).
"""

import functools
import json
import re
from importlib.resources import files

NAMES = files("sunstone") / "netops-contract" / "interface-names.json"


def _table() -> dict[str, str]:
    """Each type's full name, short forms, and aliases, to its full name.

    Returns:
        The table, without the forms the file marks as proposed.

    Raises:
        None
    """
    found: dict[str, str] = {}
    for t in json.loads(NAMES.read_text(encoding="utf-8"))["types"]:
        status = t["status"]
        forms = [t["canonical"]]
        forms += [s for s in t["short"] if f"short form {s} proposed" not in status]
        if "alias proposed" not in status:
            forms += t["aliases"]
        found.update(dict.fromkeys(forms, t["canonical"]))
    return found


TYPES = _table()
"""The table, read once."""


@functools.cache
def name_key(interface: str) -> str:
    """A port name in the one form for comparing it, however it is written.

    Args:
        interface: The name, such as ``Gi1/0/1`` or ``GigabitEthernet 1/0/1``.

    Returns:
        The name without spaces, in lower case, with its type written in
        full: ``gigabitethernet1/0/1``. A type the table does not have
        stays as it is, in lower case.

    Raises:
        None
    """
    flat = "".join(interface.split()).lower()
    kind = re.sub(r"[0-9].*", "", flat)
    return TYPES.get(kind, kind) + flat[len(kind) :]
