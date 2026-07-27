from __future__ import annotations

"""Analytical WCRT helpers for SP and CBS (single-link)."""

from dataclasses import dataclass
import math

from tsn_models import Stream


@dataclass(slots=True)
class ClassBShaperParams:
    """CBS parameters for the target class."""

    idle_slope: float
    send_slope: float


@dataclass(slots=True)
class ClassAShaperParams:
    """CBS parameters for the higher-priority class."""

    send_slope: float
    built_up_credit: float = 0.0
    extra_interference_s: float = 0.0


def transmission_time(size_bytes: int, link_bandwidth_bps: float) -> float:
    """Compute transmission time for a frame size on a link."""
    return (size_bytes * 8.0) / link_bandwidth_bps


def same_priority_interference(
    same_priority_streams: list[Stream],
    link_bandwidth_bps: float,
    class_b_shaper: ClassBShaperParams,
) -> float:
    """Compute same-priority interference term for CBS."""
    if not same_priority_streams:
        return 0.0
    factor = 1.0 + (abs(class_b_shaper.send_slope) / class_b_shaper.idle_slope)
    spi = 0.0
    for stream in same_priority_streams:
        c_j = transmission_time(stream.size_bytes, link_bandwidth_bps)
        spi += c_j * factor
    return spi


def higher_priority_interference(class_a_shaper: ClassAShaperParams) -> float:
    """Compute higher-priority interference term for CBS."""
    if class_a_shaper.send_slope == 0:
        return class_a_shaper.extra_interference_s
    credit_drain = class_a_shaper.built_up_credit / abs(class_a_shaper.send_slope)
    return max(0.0, credit_drain) + max(0.0, class_a_shaper.extra_interference_s)


def lower_priority_interference(lower_priority_max_frame_bytes: int, link_bandwidth_bps: float) -> float:
    """Compute non-preemptive blocking from lower priority traffic."""
    return transmission_time(lower_priority_max_frame_bytes, link_bandwidth_bps)


def wcrt_single_link(
    target_stream: Stream,
    same_priority_streams: list[Stream],
    lower_priority_max_frame_bytes: int,
    link_bandwidth_bps: float,
    class_b_shaper: ClassBShaperParams,
    class_a_shaper: ClassAShaperParams,
) -> float:
    """Compute a simplified CBS WCRT bound for a single link."""
    c_i = transmission_time(target_stream.size_bytes, link_bandwidth_bps)
    lpi = lower_priority_interference(lower_priority_max_frame_bytes, link_bandwidth_bps)
    spi = same_priority_interference(same_priority_streams, link_bandwidth_bps, class_b_shaper)
    hpi = higher_priority_interference(class_a_shaper)
    return spi + hpi + lpi + c_i


def wcrt_sp_single_link(
    target_stream: Stream,
    higher_or_equal_priority_streams: list[Stream],
    lower_priority_max_frame_bytes: int,
    link_bandwidth_bps: float,
    max_iterations: int = 1000,
) -> float:
    """Compute SP WCRT for a single link using fixed-point iteration."""
    c_i = transmission_time(target_stream.size_bytes, link_bandwidth_bps)
    b_i = lower_priority_interference(lower_priority_max_frame_bytes, link_bandwidth_bps)
    r = c_i + b_i
    for _ in range(max_iterations):
        interference = 0.0
        for stream in higher_or_equal_priority_streams:
            c_j = transmission_time(stream.size_bytes, link_bandwidth_bps)
            ratio = r / stream.period_s
            if math.isinf(ratio):
                return math.inf
            interference += math.ceil(ratio) * c_j
        r_next = c_i + b_i + interference
        if abs(r_next - r) < 1e-12:
            return r_next
        r = r_next
    return r
