from __future__ import annotations

"""Core data models and JSON loaders for TSN inputs."""

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(slots=True)
class Switch:
    """TSN switch node."""

    id: str


@dataclass(slots=True)
class EndSystem:
    """TSN end system node."""

    id: str


@dataclass(slots=True)
class Link:
    """Network link between nodes."""

    source: str
    destination: str
    bandwidth_bps: float
    delay_s: float


@dataclass(slots=True)
class Topology:
    """Network topology with nodes and links."""

    switches: list[Switch]
    end_systems: list[EndSystem]
    links: list[Link]


@dataclass(slots=True)
class Stream:
    """Traffic stream definition."""

    id: str
    source: str
    destination: str
    size_bytes: int
    period_s: float
    deadline_s: float
    pcp: int


def _read_json(path: str | Path) -> dict:
    """Read a JSON file and return the parsed object."""
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_topology(path: str | Path) -> Topology:
    """Load a topology.json file in the simplified starter format."""
    data = _read_json(path)

    switches = [Switch(id=item["id"]) for item in data.get("switches", [])]
    end_systems = [EndSystem(id=item["id"]) for item in data.get("end_systems", [])]

    links = []
    for item in data.get("links", []):
        links.append(
            Link(
                source=item["source"],
                destination=item["destination"],
                bandwidth_bps=float(item.get("bandwidth_bps", item.get("bandwidth", 0.0))),
                delay_s=float(item.get("delay_s", item.get("delay", 0.0))),
            )
        )

    return Topology(switches=switches, end_systems=end_systems, links=links)


def load_streams(path: str | Path) -> list[Stream]:
    """Load a streams.json file in the simplified starter format."""
    data = _read_json(path)
    raw_streams = data["streams"] if isinstance(data, dict) and "streams" in data else data

    streams = []
    for item in raw_streams:
        streams.append(
            Stream(
                id=item["id"],
                source=item["source"],
                destination=item["destination"],
                size_bytes=int(item["size_bytes"]),
                period_s=float(item["period_s"]),
                deadline_s=float(item["deadline_s"]),
                pcp=int(item["pcp"]),
            )
        )

    return streams
