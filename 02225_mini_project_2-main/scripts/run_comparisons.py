from __future__ import annotations

import argparse
import csv
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from cbs import CreditBasedShaper
from infra.adapters import lcm, load_generator_routes, load_generator_streams
from infra.network_simulator import Frame as NetFrame, PortId, PortSimulator, TSNNetworkSimulator
from infra.switch_config import SwitchConfig, load_switch_config
from tsn_models import Stream
from wcrt import ClassAShaperParams, ClassBShaperParams, wcrt_single_link, wcrt_sp_single_link

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class RunConfig:
    """Runtime configuration for comparison runs."""

    case_dir: Path
    switch_config: Path
    multicast_mode: str
    hyperperiod_multiplier: int
    output_dir: Path
    mtu_bytes: int
    wcrt_include_propagation: bool
    cbs_slope_mode: str 
    verbose: bool


@dataclass(slots=True)
class CaseData:
    """Loaded test case data and derived topology helpers."""

    streams: list[Stream]
    routes: dict[str, list[list[PortId]]]
    routes_by_path_id: dict[str, list[PortId]]
    path_ids_by_stream: dict[str, list[str]]
    link_map: dict[tuple[str, int, str, int], tuple[float, float]]
    port_delay: dict[PortId, float]
    port_bandwidth: dict[PortId, float]


@dataclass(slots=True)
class AnalyticalResults:
    """Analytical WCRT results for SP and CBS."""

    sp: dict[str, float]
    cbs: dict[str, float]


@dataclass(slots=True)
class UtilizationResults:
    """Per-port utilization and infeasibility flags."""

    port_utilization: dict[PortId, float]
    infeasible_ports: set[PortId]


@dataclass(slots=True)
class PortClassSlopes:
    """Per-port CBS idle and send slopes (bps) derived from stream utilization."""

    idle_a: float
    send_a: float
    idle_b: float
    send_b: float


def _load_link_map(topology_path: Path) -> tuple[dict[tuple[str, int, str, int], tuple[float, float]], dict[PortId, float]]:
    """Load link bandwidth and delay from generator topology.json."""
    import json

    with open(topology_path, "r", encoding="utf-8") as file:
        data = json.load(file)
    topo = data.get("topology", data)

    link_map: dict[tuple[str, int, str, int], tuple[float, float]] = {}
    port_delay: dict[PortId, float] = {}
    for item in topo.get("links", []):
        src = item["source"]
        dst = item["destination"]
        src_port = int(item["sourcePort"])
        dst_port = int(item["destinationPort"])
        bandwidth_mbps = float(item.get("bandwidth_mbps", topo.get("default_bandwidth_mbps", 0.0)))
        delay_s = float(item.get("delay", 0.0)) / 1_000_000.0
        bandwidth_bps = bandwidth_mbps * 1_000_000.0
        link_map[(src, src_port, dst, dst_port)] = (bandwidth_bps, delay_s)
        port_delay[(src, src_port)] = delay_s

    return link_map, port_delay


def _build_routes(case_dir: Path) -> dict[str, list[list[PortId]]]:
    """Build per-stream routes with all alternative paths."""
    routes = load_generator_routes(case_dir / "routes.json")
    route_map: dict[str, list[list[PortId]]] = {}
    for route in routes:
        if not route.paths:
            continue
        parsed_paths: list[list[PortId]] = []
        for path in route.paths:
            if len(path) < 2:
                continue
            parsed_paths.append([(hop[0], hop[1]) for hop in path[:-1]])
        if parsed_paths:
            route_map[str(route.flow_id)] = parsed_paths
    return route_map


def _expand_routes_for_sim(
    streams: list[Stream],
    routes: dict[str, list[list[PortId]]],
) -> tuple[dict[str, list[PortId]], dict[str, list[str]]]:
    """Expand multi-path routes into per-path ids for simulation."""
    routes_by_path_id: dict[str, list[PortId]] = {}
    path_ids_by_stream: dict[str, list[str]] = {}

    for stream in streams:
        paths = routes.get(stream.id, [])
        if not paths:
            continue
        for idx, path in enumerate(paths):
            path_id = f"{stream.id}::p{idx}"
            routes_by_path_id[path_id] = path
            path_ids_by_stream.setdefault(stream.id, []).append(path_id)

    return routes_by_path_id, path_ids_by_stream


def _traffic_class_for_pcp(pcp: int, class_a_pcps: set[int], class_b_pcps: set[int]) -> str:
    """Map PCP value to traffic class."""
    if pcp in class_a_pcps:
        return "A"
    if pcp in class_b_pcps:
        return "B"
    return "BE"


def _priority_value(traffic_class: str) -> int:
    """Return numeric priority ordering for a traffic class."""
    if traffic_class == "A":
        return 3
    if traffic_class == "B":
        return 2
    return 1


def _compute_hyperperiod_s(streams: Iterable[Stream]) -> float:
    """Compute hyperperiod in seconds from stream periods."""
    periods_us = [max(1, int(round(s.period_s * 1_000_000.0))) for s in streams if s.period_s > 0]
    if not periods_us:
        return 0.0
    hyper_us = lcm(periods_us)
    return hyper_us / 1_000_000.0


def _sort_streams(streams: list[Stream]) -> list[Stream]:
    """Sort streams by numeric id when possible for stable outputs."""
    def _key(stream: Stream) -> tuple[int, str]:
        try:
            return (0, f"{int(stream.id):010d}")
        except ValueError:
            return (1, str(stream.id))

    return sorted(streams, key=_key)


def _require_file(path: Path) -> None:
    """Raise if a required input file is missing."""
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")


def _build_port_bandwidths(
    routes: dict[str, list[list[PortId]]],
    link_map: dict[tuple[str, int, str, int], tuple[float, float]],
) -> dict[PortId, float]:
    """Resolve link bandwidths for each output port in the routes."""
    port_bw: dict[PortId, float] = {}
    for paths in routes.values():
        for path in paths:
            for port in path:
                src, src_port = port
                matches = [bw for (s, sp, _, _), (bw, _) in link_map.items() if s == src and sp == src_port]
                if not matches:
                    raise ValueError(f"No link bandwidth found for port {port}")
                port_bw[port] = matches[0]
    return port_bw


def _compute_link_utilization(
    streams: list[Stream],
    routes: dict[str, list[list[PortId]]],
    port_bw: dict[PortId, float],
) -> UtilizationResults:
    """Compute per-port utilization (sum of stream loads / bandwidth)."""
    port_util: dict[PortId, float] = {port: 0.0 for port in port_bw}
    for stream in streams:
        if stream.period_s <= 0:
            continue
        load_bps = (stream.size_bytes * 8.0) / stream.period_s
        for path in routes.get(stream.id, []):
            for port in path:
                if port in port_util:
                    port_util[port] += load_bps / port_bw[port]
    infeasible_ports = {port for port, util in port_util.items() if util > 1.0}
    return UtilizationResults(port_utilization=port_util, infeasible_ports=infeasible_ports)


def _compute_per_port_class_slopes(
    streams: list[Stream],
    routes: dict[str, list[list[PortId]]],
    port_bw: dict[PortId, float],
    class_a_pcps: set[int],
    class_b_pcps: set[int],
) -> dict[PortId, PortClassSlopes]:
    """Compute CBS idle/send slopes per port and class from actual stream utilization.

    idle_slope = Σ (size*8 / period) for streams of that class on that port.
    send_slope = idle_slope - link_bandwidth.
    """
    load_a: dict[PortId, float] = {p: 0.0 for p in port_bw}
    load_b: dict[PortId, float] = {p: 0.0 for p in port_bw}
    for stream in streams:
        if stream.period_s <= 0:
            continue
        stream_load_bps = (stream.size_bytes * 8.0) / stream.period_s
        is_a = stream.pcp in class_a_pcps
        is_b = stream.pcp in class_b_pcps
        for path in routes.get(stream.id, []):
            for port in path:
                if port not in port_bw:
                    continue
                if is_a:
                    load_a[port] += stream_load_bps
                elif is_b:
                    load_b[port] += stream_load_bps
    return {
        port: PortClassSlopes(
            idle_a=load_a[port],
            send_a=load_a[port] - bw,
            idle_b=load_b[port],
            send_b=load_b[port] - bw,
        )
        for port, bw in port_bw.items()
    }


def _compute_config_slopes(
    port_bw: dict[PortId, float],
    switch_cfg: SwitchConfig,
) -> dict[PortId, PortClassSlopes]:
    """Build per-port slopes from the fixed switch_config percentages (equal-split mode)."""
    result: dict[PortId, PortClassSlopes] = {}
    for port, bw in port_bw.items():
        idle = (switch_cfg.idle_slope_percent / 100.0) * bw
        send = idle - bw
        result[port] = PortClassSlopes(idle_a=idle, send_a=send, idle_b=idle, send_b=send)
    return result


def _schedule_frames(
    sim: TSNNetworkSimulator,
    streams: list[Stream],
    routes_by_path_id: dict[str, list[PortId]],
    path_ids_by_stream: dict[str, list[str]],
    class_a_pcps: set[int],
    class_b_pcps: set[int],
    duration_s: float,
) -> None:
    """Schedule periodic frame arrivals for all streams (all paths)."""
    frame_counter = 0
    for stream in streams:
        path_ids = path_ids_by_stream.get(stream.id, [])
        if not path_ids:
            LOGGER.warning("Skipping stream %s (no route)", stream.id)
            continue
        traffic_class = _traffic_class_for_pcp(stream.pcp, class_a_pcps, class_b_pcps)
        t = 0.0
        while t <= duration_s + 1e-12:
            for path_id in path_ids:
                path = routes_by_path_id.get(path_id, [])
                if not path:
                    continue
                frame = NetFrame(
                    frame_id=f"{stream.id}:{frame_counter}",
                    stream_id=path_id,
                    arrival_time=t,
                    size_bytes=stream.size_bytes,
                    traffic_class=traffic_class,
                    deadline_s=stream.deadline_s,
                    origin_time=t,
                    hop_index=0,
                )
                sim.schedule_arrival(path[0], frame)
            frame_counter += 1
            t += stream.period_s


def _run_simulation(
    streams: list[Stream],
    routes_by_path_id: dict[str, list[PortId]],
    path_ids_by_stream: dict[str, list[str]],
    port_bw: dict[PortId, float],
    port_delay: dict[PortId, float],
    switch_cfg: SwitchConfig,
    duration_s: float,
    strict_priority: bool,
) -> TSNNetworkSimulator:
    """Run the network simulator for SP or CBS."""
    sim = TSNNetworkSimulator()
    for port, bw in port_bw.items():
        idle = (switch_cfg.idle_slope_percent / 100.0) * bw
        send = -abs((switch_cfg.send_slope_percent / 100.0) * bw)
        sim.add_port(
            port,
            PortSimulator(
                port_id=port,
                link_bandwidth_bps=bw,
                class_a_cbs=CreditBasedShaper(idle_slope=idle, send_slope=send),
                class_b_cbs=CreditBasedShaper(idle_slope=idle, send_slope=send),
                strict_priority=strict_priority,
            ),
        )

    _schedule_frames(
        sim,
        streams,
        routes_by_path_id,
        path_ids_by_stream,
        switch_cfg.class_a_pcps,
        switch_cfg.class_b_pcps,
        duration_s,
    )
    sim.run(routes=routes_by_path_id, port_delays=port_delay, until_time=duration_s)
    return sim


def _compute_analytical(
    streams: list[Stream],
    routes: dict[str, list[list[PortId]]],
    port_bw: dict[PortId, float],
    port_delay: dict[PortId, float],
    switch_cfg: SwitchConfig,
    per_port_slopes: dict[PortId, PortClassSlopes],
    mtu_bytes: int,
) -> AnalyticalResults:
    """Compute analytical WCRT for each stream (SP and CBS)."""
    port_streams: dict[PortId, list[Stream]] = {}
    for stream in streams:
        for path in routes.get(stream.id, []):
            for port in path:
                port_streams.setdefault(port, []).append(stream)

    analytical_sp: dict[str, float] = {}
    analytical_cbs: dict[str, float] = {}

    for stream in streams:
        paths = routes.get(stream.id, [])
        if not paths:
            continue

        traffic_class = _traffic_class_for_pcp(stream.pcp, switch_cfg.class_a_pcps, switch_cfg.class_b_pcps)
        priority = _priority_value(traffic_class)

        sp_wcrts: list[float] = []
        cbs_wcrts: list[float] = []

        for path in paths:
            sp_total = 0.0
            cbs_total = 0.0

            for port in path:
                bw = port_bw[port]
                delay = port_delay.get(port, 0.0)
                competitors = port_streams.get(port, [])

                higher_or_equal: list[Stream] = []
                lower_sizes: list[int] = []
                same_priority: list[Stream] = []
                for other in competitors:
                    if other.id == stream.id:
                        continue
                    other_class = _traffic_class_for_pcp(other.pcp, switch_cfg.class_a_pcps, switch_cfg.class_b_pcps)
                    other_priority = _priority_value(other_class)
                    if other_priority > priority or other_priority == priority:
                        higher_or_equal.append(other)
                    if other_priority < priority:
                        lower_sizes.append(other.size_bytes)
                    if other_class == traffic_class:
                        same_priority.append(other)

                lower_max = max(lower_sizes) if lower_sizes else 0
                lower_max = max(lower_max, mtu_bytes)
                sp_link = wcrt_sp_single_link(
                    target_stream=stream,
                    higher_or_equal_priority_streams=higher_or_equal,
                    lower_priority_max_frame_bytes=lower_max,
                    link_bandwidth_bps=bw,
                )
                sp_total += sp_link + delay

                if traffic_class == "BE":
                    cbs_total += sp_link + delay
                    continue

                slopes = per_port_slopes[port]
                target_idle = slopes.idle_a if traffic_class == "A" else slopes.idle_b
                target_send = slopes.send_a if traffic_class == "A" else slopes.send_b
                class_shaper = ClassBShaperParams(idle_slope=target_idle, send_slope=target_send)

                if traffic_class == "B":
                    # Class A interference: estimate max credit Class A can build while Class B or BE is transmitting.
                    # Simplified: Max credit = idle_slope_A * (max_lower_frame / bandwidth)
                    # Also account for a single max-sized Class A frame that may be transmitted while draining credit.
                    max_blocking_time = (lower_max * 8.0) / bw
                    # Use Class A idle slope (same configured idle here) to estimate built up credit
                    a_built_up_credit = slopes.idle_a * max_blocking_time
                    # Find the largest Class A frame among competitors on this port and use its transmission time
                    class_a_frames = [other.size_bytes for other in competitors if _traffic_class_for_pcp(other.pcp, switch_cfg.class_a_pcps, switch_cfg.class_b_pcps) == "A"]
                    max_class_a_frame = max(class_a_frames) if class_a_frames else 0
                    extra_interference_s = (max_class_a_frame * 8.0) / bw if max_class_a_frame > 0 else 0.0
                    class_a_shaper = ClassAShaperParams(send_slope=slopes.send_a, built_up_credit=a_built_up_credit, extra_interference_s=extra_interference_s)
                else:
                    class_a_shaper = ClassAShaperParams(send_slope=0.0, built_up_credit=0.0, extra_interference_s=0.0)

                cbs_link = wcrt_single_link(
                    target_stream=stream,
                    same_priority_streams=same_priority,
                    lower_priority_max_frame_bytes=lower_max,
                    link_bandwidth_bps=bw,
                    class_b_shaper=class_shaper,
                    class_a_shaper=class_a_shaper,
                )
                cbs_total += cbs_link + delay

            sp_wcrts.append(sp_total)
            cbs_wcrts.append(cbs_total)

        analytical_sp[stream.id] = max(sp_wcrts) if sp_wcrts else 0.0
        analytical_cbs[stream.id] = max(cbs_wcrts) if cbs_wcrts else 0.0

    return AnalyticalResults(sp=analytical_sp, cbs=analytical_cbs)


def _format_wcrt_us(value_s: float) -> str:
    """Format a WCRT value in microseconds with comma decimal separator."""
    value_us = value_s * 1_000_000.0
    if abs(value_us - round(value_us)) < 1e-9:
        return f"{int(round(value_us))}"
    return f"{value_us:.1f}".replace(".", ",")


def _aggregate_sim_results(
    stream_id: str,
    path_ids_by_stream: dict[str, list[str]],
    sim: TSNNetworkSimulator,
) -> tuple[list[float], int]:
    """Aggregate per-path simulation results into a stream-level list."""
    times: list[float] = []
    miss_total = 0
    for path_id in path_ids_by_stream.get(stream_id, []):
        times.extend(sim.response_times_by_stream.get(path_id, []))
        miss_total += sim.deadline_miss_by_stream.get(path_id, 0)
    return times, miss_total


def _write_outputs(
    config: RunConfig,
    streams: list[Stream],
    routes: dict[str, list[list[PortId]]],
    path_ids_by_stream: dict[str, list[str]],
    port_delay: dict[PortId, float],
    util: UtilizationResults,
    switch_cfg: SwitchConfig,
    analytical: AnalyticalResults,
    sim_sp: TSNNetworkSimulator,
    sim_cbs: TSNNetworkSimulator,
) -> None:
    """Write comparison.csv and analytical_wcrt.csv outputs."""
    out_dir = config.output_dir / config.case_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)

    comparison_path = out_dir / "comparison.csv"
    with comparison_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "stream_id",
                "pcp",
                "period_s",
                "deadline_s",
                "analytical_sp_s",
                "analytical_cbs_s",
                "sim_sp_max_s",
                "sim_sp_avg_s",
                "sim_cbs_max_s",
                "sim_cbs_avg_s",
                "deadline_miss_sp",
                "deadline_miss_cbs",
                "sp_safe",
                "cbs_safe",
                "pessimism_sp",
                "pessimism_cbs",
                "max_link_util",
                "deadline_met",
                "infeasible",
            ]
        )
        sp_safe_all = True
        cbs_safe_all = True
        sp_miss_total = 0
        cbs_miss_total = 0
        infeasible_streams = 0
        for stream in streams:
            sp_times, sp_miss = _aggregate_sim_results(stream.id, path_ids_by_stream, sim_sp)
            cbs_times, cbs_miss = _aggregate_sim_results(stream.id, path_ids_by_stream, sim_cbs)
            sp_max = max(sp_times) if sp_times else 0.0
            cbs_max = max(cbs_times) if cbs_times else 0.0
            sp_safe = sp_max <= analytical.sp.get(stream.id, 0.0)
            cbs_safe = cbs_max <= analytical.cbs.get(stream.id, 0.0)
            sp_safe_all = sp_safe_all and sp_safe
            cbs_safe_all = cbs_safe_all and cbs_safe
            sp_miss_total += sp_miss
            cbs_miss_total += cbs_miss
            pessimism_sp = analytical.sp.get(stream.id, 0.0) / sp_max if sp_max > 0 else 0.0
            pessimism_cbs = analytical.cbs.get(stream.id, 0.0) / cbs_max if cbs_max > 0 else 0.0
            stream_paths = routes.get(stream.id, [])
            max_util = max(
                (max(util.port_utilization.get(port, 0.0) for port in path) for path in stream_paths),
                default=0.0,
            )
            deadline_met = sp_max <= stream.deadline_s and cbs_max <= stream.deadline_s
            infeasible = any(
                port in util.infeasible_ports for path in stream_paths for port in path
            )
            if infeasible:
                infeasible_streams += 1
            writer.writerow(
                [
                    stream.id,
                    stream.pcp,
                    stream.period_s,
                    stream.deadline_s,
                    analytical.sp.get(stream.id, 0.0),
                    analytical.cbs.get(stream.id, 0.0),
                    sp_max,
                    (sum(sp_times) / len(sp_times)) if sp_times else 0.0,
                    cbs_max,
                    (sum(cbs_times) / len(cbs_times)) if cbs_times else 0.0,
                    sp_miss,
                    cbs_miss,
                    "PASS" if sp_safe else "FAIL",
                    "PASS" if cbs_safe else "FAIL",
                    pessimism_sp,
                    pessimism_cbs,
                    max_util,
                    "YES" if deadline_met else "NO",
                    "YES" if infeasible else "NO",
                ]
            )
        writer.writerow(
            [
                "SUMMARY",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                sp_miss_total,
                cbs_miss_total,
                "PASS" if sp_safe_all else "FAIL",
                "PASS" if cbs_safe_all else "FAIL",
                "",
                "",
                "",
                "",
                infeasible_streams,
            ]
        )

    wcrt_path = out_dir / "analytical_wcrt.csv"
    with wcrt_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["stream_id", "wcrt_us"])
        for stream in streams:
            if stream.pcp not in switch_cfg.class_a_pcps and stream.pcp not in switch_cfg.class_b_pcps:
                continue
            base_wcrt = analytical.cbs.get(stream.id, 0.0)
            if not config.wcrt_include_propagation:
                stream_paths = routes.get(stream.id, [])
                if stream_paths:
                    max_propagation = max(
                        sum(port_delay.get(port, 0.0) for port in path) for path in stream_paths
                    )
                else:
                    max_propagation = 0.0
                base_wcrt = max(0.0, base_wcrt - max_propagation)
            writer.writerow([stream.id, _format_wcrt_us(base_wcrt)])

    LOGGER.info("Wrote %s and %s", comparison_path, wcrt_path)


def _parse_args() -> RunConfig:
    """Parse CLI args into a RunConfig."""
    parser = argparse.ArgumentParser(description="Run SP and CBS comparison for a test case.")
    parser.add_argument("--case-dir", required=True, help="Path to a test case directory.")
    parser.add_argument("--switch-config", default="switch_config.json", help="Path to switch_config.json.")
    parser.add_argument("--multicast-mode", default="min", choices=["min", "expand"], help="Multicast handling.")
    parser.add_argument("--hyperperiod-multiplier", type=int, default=1, help="Multiply hyperperiod for simulation.")
    parser.add_argument("--output-dir", default="results", help="Output directory for CSV files.")
    parser.add_argument(
        "--mtu-bytes",
        type=int,
        default=0,
        help="Optional MTU for LPI (0 = use only observed lower-priority frames).",
    )
    parser.add_argument(
        "--wcrt-include-propagation",
        action="store_true",
        help="Include link propagation delays in WCRTs.csv (default excludes).",
    )
    parser.add_argument(
        "--cbs-slope-mode",
        default="config",
        choices=["config", "utilization"],
        help=(
            "How to set CBS idle/send slopes for the analytical formula. "
            "'config' (default): use the fixed percentages from switch_config.json for both classes. "
            "'utilization': derive each class's idle_slope from its actual per-link traffic load; "
            "reduces HPI pessimism when class A carries much less traffic than class B."
        ),
    )
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging.")
    args = parser.parse_args()

    return RunConfig(
        case_dir=Path(args.case_dir),
        switch_config=Path(args.switch_config),
        multicast_mode=args.multicast_mode,
        hyperperiod_multiplier=args.hyperperiod_multiplier,
        output_dir=Path(args.output_dir),
        mtu_bytes=args.mtu_bytes,
        wcrt_include_propagation=args.wcrt_include_propagation,
        cbs_slope_mode=args.cbs_slope_mode,
        verbose=args.verbose,
    )


def _configure_logging(verbose: bool) -> None:
    """Configure logging level and format."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")


def _load_case(config: RunConfig) -> CaseData:
    """Load test-case JSON files and build helper maps."""
    _require_file(config.case_dir / "streams.json")
    _require_file(config.case_dir / "routes.json")
    _require_file(config.case_dir / "topology.json")
    _require_file(config.switch_config)

    streams = _sort_streams(load_generator_streams(config.case_dir / "streams.json", multicast_mode=config.multicast_mode))
    routes = _build_routes(config.case_dir)
    routes_by_path_id, path_ids_by_stream = _expand_routes_for_sim(streams, routes)
    link_map, port_delay = _load_link_map(config.case_dir / "topology.json")
    port_bandwidth = _build_port_bandwidths(routes, link_map)

    return CaseData(
        streams=streams,
        routes=routes,
        routes_by_path_id=routes_by_path_id,
        path_ids_by_stream=path_ids_by_stream,
        link_map=link_map,
        port_delay=port_delay,
        port_bandwidth=port_bandwidth,
    )


def _validate_case(case: CaseData) -> None:
    """Basic validations to catch common data errors early."""
    if not case.streams:
        raise ValueError("No streams loaded.")
    if not case.routes:
        raise ValueError("No routes loaded.")
    if not case.port_bandwidth:
        raise ValueError("No port bandwidths resolved from routes/topology.")
    if any(bw <= 0 for bw in case.port_bandwidth.values()):
        raise ValueError("Found non-positive link bandwidth.")


def main() -> None:
    """CLI entrypoint."""
    config = _parse_args()
    _configure_logging(config.verbose)

    case = _load_case(config)
    _validate_case(case)

    switch_cfg = load_switch_config(config.switch_config)
    util = _compute_link_utilization(case.streams, case.routes, case.port_bandwidth)
    if util.infeasible_ports:
        LOGGER.warning("Infeasible ports detected (utilization > 1.0): %s", sorted(util.infeasible_ports))
    hyperperiod_s = _compute_hyperperiod_s(case.streams)
    if hyperperiod_s <= 0:
        raise ValueError("Hyperperiod is zero. Check that streams have valid periods.")

    duration_s = hyperperiod_s * max(1, config.hyperperiod_multiplier)
    LOGGER.info("Sim duration: %.6f s", duration_s)

    if config.cbs_slope_mode == "utilization":
        per_port_slopes = _compute_per_port_class_slopes(
            streams=case.streams,
            routes=case.routes,
            port_bw=case.port_bandwidth,
            class_a_pcps=switch_cfg.class_a_pcps,
            class_b_pcps=switch_cfg.class_b_pcps,
        )
        LOGGER.info("CBS slope mode: utilization-based (idle_slope derived from per-link stream loads)")
    else:
        per_port_slopes = _compute_config_slopes(case.port_bandwidth, switch_cfg)
        LOGGER.info(
            "CBS slope mode: config (idle_slope=%.0f%% / send_slope=%.0f%% from switch_config.json)",
            switch_cfg.idle_slope_percent,
            switch_cfg.send_slope_percent,
        )

    analytical = _compute_analytical(
        streams=case.streams,
        routes=case.routes,
        port_bw=case.port_bandwidth,
        port_delay=case.port_delay,
        switch_cfg=switch_cfg,
        per_port_slopes=per_port_slopes,
        mtu_bytes=config.mtu_bytes,
    )

    sim_sp = _run_simulation(
        streams=case.streams,
        routes_by_path_id=case.routes_by_path_id,
        path_ids_by_stream=case.path_ids_by_stream,
        port_bw=case.port_bandwidth,
        port_delay=case.port_delay,
        switch_cfg=switch_cfg,
        duration_s=duration_s,
        strict_priority=True,
    )

    sim_cbs = _run_simulation(
        streams=case.streams,
        routes_by_path_id=case.routes_by_path_id,
        path_ids_by_stream=case.path_ids_by_stream,
        port_bw=case.port_bandwidth,
        port_delay=case.port_delay,
        switch_cfg=switch_cfg,
        duration_s=duration_s,
        strict_priority=False,
    )

    _write_outputs(
        config=config,
        streams=case.streams,
        routes=case.routes,
        path_ids_by_stream=case.path_ids_by_stream,
        port_delay=case.port_delay,
        util=util,
        switch_cfg=switch_cfg,
        analytical=analytical,
        sim_sp=sim_sp,
        sim_cbs=sim_cbs,
    )


if __name__ == "__main__":
    main()
