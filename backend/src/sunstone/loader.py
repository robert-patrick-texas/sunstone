"""Read a topology from YAML: Sunstone's own part, joined with the part an
import generated from a bundle (``NAME.source.yaml`` beside ``NAME.yaml``)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from sunstone.model import Topology

NAMES: dict[str, Callable[[dict], str]] = {
    "regions": lambda r: f"region {r.get('name')!r}",
    "sites": lambda r: f"site {r.get('code')!r}",
    "locations": lambda r: f"location {r.get('name')!r} at {r.get('site')}",
    "devices": lambda r: f"device {r.get('name')!r}",
    "transports": lambda r: f"transport {r.get('name')!r}",
    "externals": lambda r: f"external {r.get('name')!r}",
}
"""The records both parts may hold, and how a message names each."""


class TopologyError(Exception):
    """A topology file could not be read or is not a valid topology."""


def problems(e: ValidationError) -> list[str]:
    """What a validation error found, one problem to a line: where it is, then
    what is wrong, without pydantic's copy of the input or its web link.

    Args:
        e: The error.

    Returns:
        Each problem, such as ``devices.0.role: Field required``; a
        problem that concerns the whole file names no place.
    """
    lines = []
    for err in e.errors():
        where = ".".join(str(p) for p in err["loc"])
        what = str(err["msg"]).removeprefix("Value error, ")
        lines += [f"{where}: {m}" if where else m for m in what.splitlines()]
    return lines


def invalid(path: Path, e: ValidationError) -> TopologyError:
    """A file that fails validation, as a TopologyError.

    Args:
        path: The file.
        e: What validation found.

    Returns:
        The error: each problem on a line of its own, after the file's name.
    """
    return TopologyError("\n".join(f"{path}: {p}" for p in problems(e)))


def source_path(path: Path) -> Path:
    """The generated part of a topology: ``NAME.source.yaml`` for ``NAME.yaml``.

    Args:
        path: The topology file.

    Returns:
        The file beside it.
    """
    return path.with_name(f"{path.stem}.source.yaml")


def read_yaml(path: Path) -> Any:
    """Read a YAML file.

    Args:
        path: The file.

    Returns:
        What it holds.

    Raises:
        TopologyError: If it cannot be read or is not YAML.
    """
    try:
        with path.open(encoding="utf-8") as f:
            return yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        raise TopologyError(f"{path}: {e}") from e


def load_topology(path: Path) -> Topology:
    """Load and validate a topology, with its generated part if it has one.

    Args:
        path: File with top-level ``sites``, ``devices``, and ``links`` lists.
            It need not exist when the generated part does.

    Returns:
        The validated topology.

    Raises:
        TopologyError: If a file cannot be read, is not YAML, or fails
            validation, or both parts define one record. The message names
            the file and every problem found.
    """
    source = source_path(path)
    generated = read_yaml(source) if source.exists() else None
    own = read_yaml(path) if generated is None or path.exists() else None
    return topology_of(path, own, generated)


def topology_of(path: Path, own: Any, generated: Any = None) -> Topology:
    """Join the two parts of a topology and validate it.

    Args:
        path: The topology file, for messages.
        own: What the topology file holds.
        generated: What its generated part holds, or None for none.

    Returns:
        The validated topology.

    Raises:
        TopologyError: If the generated part is not a mapping, both parts
            define one record, or the topology fails validation.
    """
    raw = own if generated is None else _joined(path, own or {}, generated)
    try:
        return Topology.model_validate(raw)
    except ValidationError as e:
        raise invalid(path, e) from e


def _joined(path: Path, own: Any, generated: Any) -> Any:
    """Both parts in one: the generated part's lists, then the own part's."""
    if not isinstance(generated, dict):
        raise TopologyError(
            f"{source_path(path)}: not a generated part: run sunstone import again"
        )
    if not isinstance(own, dict):
        return own  # Validation says what is wrong.
    joined = {**own, **generated}
    twice = []
    for key, value in generated.items():
        if key not in own:
            continue
        if not (isinstance(value, list) and isinstance(own[key], list)):
            twice.append(key)
            continue
        joined[key] = [*value, *own[key]]
        name = NAMES.get(key)
        if name:
            mine = {name(r) for r in own[key] if isinstance(r, dict)}
            twice += [
                n for r in value if isinstance(r, dict) and (n := name(r)) in mine
            ]
    if twice:
        raise TopologyError(
            f"{path}: defines again what {source_path(path).name} defines: "
            + ", ".join(twice)
        )
    return joined
