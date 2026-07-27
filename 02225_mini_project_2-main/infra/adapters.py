from __future__ import annotations

"""Adapters for converting generator JSON into internal models."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterable

from tsn_models import EndSystem, Link, Stream, Switch, Topology


@dataclass(slots=True)
class RoutePath:
    """Represents a route entry with one or more alternative paths."""

    flow_id: int
    paths: list[list[tuple[str, int]]]  # list of paths, each path is list of (node, port)
    min_e2e_delay_s: float


def _read_json(path: str | Path) -> dict:
    """Read a JSON file and return the parsed object."""
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_generator_topology(path: str | Path) -> Topology:
    """Load generator topology.json and convert it to Topology."""
    data = _read_json(path)
    topo = data.get("topology", data)

    switches = [Switch(id=item["id"]) for item in topo.get("switches", [])]
    end_systems = [EndSystem(id=item["id"]) for item in topo.get("end_systems", [])]

    links: list[Link] = []
    for item in topo.get("links", []):
        bandwidth_mbps = float(item.get("bandwidth_mbps", topo.get("default_bandwidth_mbps", 0.0)))
        delay_us = float(item.get("delay", 0.0))
        links.append(
            Link(
                source=item["source"],
                destination=item["destination"],
                bandwidth_bps=bandwidth_mbps * 1_000_000.0,
                delay_s=delay_us / 1_000_000.0,
            )
        )

    return Topology(switches=switches, end_systems=end_systems, links=links)


def load_generator_streams(
    path: str | Path,
    multicast_mode: str = "min",
) -> list[Stream]:
    """Load generator streams.json and convert it to Stream objects."""
    data = _read_json(path)
    raw_streams = data.get("streams", data)

    streams: list[Stream] = []
    for item in raw_streams:
        destinations = item.get("destinations", [])
        if destinations:
            if multicast_mode == "expand":
                for dest in destinations:
                    streams.append(
                        Stream(
                            id=f"{item['id']}:{dest['id']}",
                            source=item["source"],
                            destination=dest["id"],
                            size_bytes=int(item["size"]),
                            period_s=float(item["period"]) / 1_000_000.0,
                            deadline_s=float(dest["deadline"]) / 1_000_000.0,
                            pcp=int(item["PCP"]),
                        )
                    )
                continue

            min_deadline = min(float(dest["deadline"]) for dest in destinations)
            destination_id = destinations[0]["id"]
        else:
            min_deadline = float(item.get("deadline", item.get("period", 0.0)))
            destination_id = item.get("destination", "")

        streams.append(
            Stream(
                id=str(item["id"]),
                source=item["source"],
                destination=destination_id,
                size_bytes=int(item["size"]),
                period_s=float(item["period"]) / 1_000_000.0,
                deadline_s=min_deadline / 1_000_000.0,
                pcp=int(item["PCP"]),
            )
        )

    return streams


def load_generator_routes(path: str | Path) -> list[RoutePath]:
    """Load generator routes.json into a list of RoutePath objects."""
    data = _read_json(path)
    raw_routes = data.get("routes", [])

    routes: list[RoutePath] = []
    for item in raw_routes:
        flow_id = int(item["flow_id"])
        paths = item.get("paths", [])
        if not paths:
            continue
        parsed_paths: list[list[tuple[str, int]]] = []
        for path_entry in paths:
            parsed_paths.append([(hop["node"], int(hop["port"])) for hop in path_entry])
        min_e2e_delay_s = float(item.get("min_e2e_delay", 0.0)) / 1_000_000.0
        routes.append(RoutePath(flow_id=flow_id, paths=parsed_paths, min_e2e_delay_s=min_e2e_delay_s))

    return routes


def lcm(values: Iterable[int]) -> int:
    """Compute least common multiple for a list of integers."""
    def _gcd(a: int, b: int) -> int:
        while b:
            a, b = b, a % b
        return a

    result = 1
    for value in values:
        if value == 0:
            continue
        result = result * value // _gcd(result, value)
    return result
