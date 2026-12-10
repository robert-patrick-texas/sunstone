"""Time zones: the master zone every time is shown in, and the check on a zone's name.

Sunstone keeps and serves every moment in UTC. People see each one in the master
zone, the ``time_zone`` setting, the same for everybody: hirdir's setting of the
same name, and its default. A site's own zone is information only, for its local
time; an on-call schedule's zone says when its turns and shifts change.
"""

import zoneinfo
from datetime import UTC, datetime
from functools import cache
from typing import Annotated, Any

from pydantic import AfterValidator, AwareDatetime

DEFAULT_TIME_ZONE = "America/New_York"


@cache
def _zones() -> frozenset[str]:
    """The IANA zone names this host knows, read once.

    ``ZoneInfo`` opens any file under the zoneinfo folder, so it takes names
    that are no IANA zone, such as ``localtime``, the server's own zone. The
    list leaves those out, but keeps ``Factory``, a zone with no time.
    """
    return frozenset(zoneinfo.available_timezones() - {"Factory"})


def known_zone(value: str) -> str:
    """Check that a time zone is an IANA name, such as ``America/Chicago``.

    Args:
        value: The name, as written.

    Returns:
        The name, unchanged.

    Raises:
        ValueError: If no zone has that name.
    """
    if value not in _zones():
        raise ValueError(f"Unknown time zone {value!r}")
    return value


TimeZone = Annotated[str, AfterValidator(known_zone)]
"""A field that holds a time zone's IANA name, checked with ``known_zone``."""


def in_utc(value: datetime) -> datetime:
    """The same moment in UTC, whatever offset it was given with.

    Args:
        value: A moment with an offset.

    Returns:
        The moment, in UTC.
    """
    return value.astimezone(UTC)


Utc = Annotated[AwareDatetime, AfterValidator(in_utc)]
"""A field that holds a moment given with an offset, kept and sent in UTC."""


def renamed(data: Any, old: str, new: str) -> Any:
    """Read a key under its old name, for one release after a rename.

    Args:
        data: A record as written.
        old: The old name.
        new: The new name.

    Returns:
        The record with the old key under its new name; anything else as it was.

    Raises:
        ValueError: If the record holds both names.
    """
    if not isinstance(data, dict) or old not in data:
        return data
    if new in data:
        raise ValueError(f"Give {new} only; {old} is its old name")
    fixed = {k: v for k, v in data.items() if k != old}
    fixed[new] = data[old]
    return fixed
