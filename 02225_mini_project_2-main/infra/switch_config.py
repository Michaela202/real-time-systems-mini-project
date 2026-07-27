from __future__ import annotations

"""Switch configuration parsing for PCP mapping and shaper parameters."""

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(slots=True)
class QueueAssignment:
    """Queue assignment for a set of PCP values."""

    queue_index: int
    shaper_type: str
    pcp_list: list[int]
    params: dict[str, float]


@dataclass(slots=True)
class SwitchConfig:
    """Resolved switch configuration for analysis and simulation."""

    pcp_to_queue: dict[int, QueueAssignment]
    class_a_pcps: set[int]
    class_b_pcps: set[int]
    be_pcps: set[int]
    idle_slope_percent: float
    send_slope_percent: float


def _parse_params(raw: str | None) -> dict[str, float]:
    """Parse the params field from switch_config.json."""
    if not raw:
        return {}
    params: dict[str, float] = {}
    for part in raw.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        try:
            params[key.strip()] = float(value.strip())
        except ValueError:
            continue
    return params


def load_switch_config(path: str | Path) -> SwitchConfig:
    """Load and interpret switch_config.json."""
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    assignments: list[QueueAssignment] = []
    for item in data.get("queue_assignments", []):
        assignments.append(
            QueueAssignment(
                queue_index=int(item["queue_index"]),
                shaper_type=str(item["shaper_type"]),
                pcp_list=[int(p) for p in item.get("PCP_list", [])],
                params=_parse_params(item.get("params")),
            )
        )

    pcp_to_queue: dict[int, QueueAssignment] = {}
    for assignment in assignments:
        for pcp in assignment.pcp_list:
            pcp_to_queue[pcp] = assignment

    cbs_queues = sorted(
        [a for a in assignments if a.shaper_type.upper() == "CBS"],
        key=lambda a: a.queue_index,
        reverse=True,
    )
    class_a_pcps = set(cbs_queues[0].pcp_list) if len(cbs_queues) >= 1 else set()
    class_b_pcps = set(cbs_queues[1].pcp_list) if len(cbs_queues) >= 2 else set()
    be_pcps = set()
    for assignment in assignments:
        if assignment.shaper_type.upper() == "STRICTPRIORITY":
            be_pcps.update(assignment.pcp_list)

    idle_slope_percent = 50.0
    send_slope_percent = 50.0
    if cbs_queues:
        params = cbs_queues[0].params
        if "idle_slope_percent" in params:
            idle_slope_percent = params["idle_slope_percent"]
        if "send_slope_percent" in params:
            send_slope_percent = params["send_slope_percent"]

    return SwitchConfig(
        pcp_to_queue=pcp_to_queue,
        class_a_pcps=class_a_pcps,
        class_b_pcps=class_b_pcps,
        be_pcps=be_pcps,
        idle_slope_percent=idle_slope_percent,
        send_slope_percent=send_slope_percent,
    )
