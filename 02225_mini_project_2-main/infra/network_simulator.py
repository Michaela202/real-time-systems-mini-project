from __future__ import annotations

"""End-to-end network simulator with per-port scheduling."""

from dataclasses import dataclass, field
from collections import defaultdict, deque
from enum import Enum, auto
import heapq
import itertools

from cbs import CreditBasedShaper


PortId = tuple[str, int]


class EventType(Enum):
    """Simulation event types."""

    FRAME_ARRIVAL = auto()
    FRAME_DEPARTURE = auto()


@dataclass(slots=True)
class Frame:
    """Represents a single frame in the network simulation."""

    frame_id: str
    stream_id: str
    arrival_time: float
    size_bytes: int
    traffic_class: str  # "A", "B", "BE"
    deadline_s: float
    origin_time: float
    hop_index: int


@dataclass(order=True, slots=True)
class Event:
    """Event wrapper for the per-port event queue."""

    time: float
    sequence: int
    event_type: EventType = field(compare=False)
    frame: Frame = field(compare=False)


class PortSimulator:
    """Simulates one output port with SP or CBS behavior."""

    def __init__(
        self,
        port_id: PortId,
        link_bandwidth_bps: float,
        class_a_cbs: CreditBasedShaper,
        class_b_cbs: CreditBasedShaper,
        strict_priority: bool,
    ) -> None:
        self.port_id = port_id
        self.link_bandwidth_bps = float(link_bandwidth_bps)
        self.class_a_cbs = class_a_cbs
        self.class_b_cbs = class_b_cbs
        self.strict_priority = strict_priority

        self.queue_a: deque[Frame] = deque()
        self.queue_b: deque[Frame] = deque()
        self.queue_be: deque[Frame] = deque()

        self.event_queue: list[Event] = []
        self._sequence_counter = itertools.count()

        self.current_time: float = 0.0
        self.last_credit_update_time: float = 0.0
        self.busy: bool = False
        self.current_tx_frame: Frame | None = None

    def schedule_frame_arrival(self, frame: Frame) -> None:
        """Schedule a frame arrival event at this port."""
        self._push_event(frame.arrival_time, EventType.FRAME_ARRIVAL, frame)

    def peek_next_event_time(self) -> float | None:
        """Peek at the next event time for this port."""
        if not self.event_queue:
            return None
        return self.event_queue[0].time

    def _push_event(self, time: float, event_type: EventType, frame: Frame) -> None:
        event = Event(time=time, sequence=next(self._sequence_counter), event_type=event_type, frame=frame)
        heapq.heappush(self.event_queue, event)

    def _update_credits(self, now: float) -> None:
        dt = now - self.last_credit_update_time
        if dt <= 0:
            return

        tx_class = self.current_tx_frame.traffic_class if self.current_tx_frame else None
        has_pending_a = bool(self.queue_a)
        has_pending_b = bool(self.queue_b)

        self.class_a_cbs.update_credit(dt, is_transmitting=(tx_class == "A"), has_pending_frames=has_pending_a)
        self.class_b_cbs.update_credit(dt, is_transmitting=(tx_class == "B"), has_pending_frames=has_pending_b)

        self.last_credit_update_time = now

    def _enqueue_frame(self, frame: Frame) -> None:
        if frame.traffic_class == "A":
            self.queue_a.append(frame)
        elif frame.traffic_class == "B":
            self.queue_b.append(frame)
        else:
            self.queue_be.append(frame)

    def _can_send_a(self) -> bool:
        if not self.queue_a:
            return False
        if self.strict_priority:
            return True
        return self.class_a_cbs.current_credit >= 0.0

    def _can_send_b(self) -> bool:
        if not self.queue_b:
            return False
        if self.strict_priority:
            return True
        return self.class_b_cbs.current_credit >= 0.0

    def _start_next_transmission_if_possible(self) -> None:
        if self.busy:
            return

        next_frame: Frame | None = None
        if self._can_send_a():
            next_frame = self.queue_a.popleft()
        elif self._can_send_b():
            next_frame = self.queue_b.popleft()
        elif self.queue_be:
            next_frame = self.queue_be.popleft()

        if next_frame is None:
            return

        self.busy = True
        self.current_tx_frame = next_frame

        tx_time = (next_frame.size_bytes * 8.0) / self.link_bandwidth_bps
        departure_time = self.current_time + tx_time
        self._push_event(departure_time, EventType.FRAME_DEPARTURE, next_frame)

    def pop_next_event(self) -> Event | None:
        """Pop and process the next event for this port."""
        if not self.event_queue:
            return None
        event = heapq.heappop(self.event_queue)
        self._update_credits(event.time)
        self.current_time = event.time

        if event.event_type == EventType.FRAME_ARRIVAL:
            self._enqueue_frame(event.frame)
            self._start_next_transmission_if_possible()
            return event

        if event.event_type == EventType.FRAME_DEPARTURE:
            self.busy = False
            self.current_tx_frame = None
            self._start_next_transmission_if_possible()
            return event

        return event


class TSNNetworkSimulator:
    """Simulates a routed network of output ports."""

    def __init__(self) -> None:
        self.ports: dict[PortId, PortSimulator] = {}
        self.next_event_heap: list[tuple[float, int, PortId]] = []
        self._sequence = itertools.count()

        self.response_times_by_stream: dict[str, list[float]] = defaultdict(list)
        self.deadline_miss_by_stream: dict[str, int] = defaultdict(int)

    def add_port(self, port: PortId, simulator: PortSimulator) -> None:
        """Register an output port simulator."""
        self.ports[port] = simulator

    def schedule_arrival(self, port: PortId, frame: Frame) -> None:
        """Schedule a frame arrival in the network."""
        self.ports[port].schedule_frame_arrival(frame)
        self._sync_port_event(port)

    def _sync_port_event(self, port: PortId) -> None:
        next_time = self.ports[port].peek_next_event_time()
        if next_time is None:
            return
        heapq.heappush(self.next_event_heap, (next_time, next(self._sequence), port))

    def run(
        self,
        routes: dict[str, list[PortId]],
        port_delays: dict[PortId, float],
        until_time: float,
    ) -> None:
        """Run the simulation up to the provided time limit."""
        while self.next_event_heap:
            time, _, port_id = heapq.heappop(self.next_event_heap)
            port = self.ports[port_id]
            if port.peek_next_event_time() is None or port.peek_next_event_time() != time:
                continue
            if time > until_time:
                break

            event = port.pop_next_event()
            if event is None:
                continue

            if event.event_type == EventType.FRAME_DEPARTURE:
                frame = event.frame
                path = routes.get(frame.stream_id, [])
                if frame.hop_index >= len(path) - 1:
                    response_time = event.time - frame.origin_time
                    self.response_times_by_stream[frame.stream_id].append(response_time)
                    if response_time > frame.deadline_s:
                        self.deadline_miss_by_stream[frame.stream_id] += 1
                else:
                    next_hop = path[frame.hop_index + 1]
                    delay = port_delays.get((path[frame.hop_index]), 0.0)
                    next_frame = Frame(
                        frame_id=frame.frame_id,
                        stream_id=frame.stream_id,
                        arrival_time=event.time + delay,
                        size_bytes=frame.size_bytes,
                        traffic_class=frame.traffic_class,
                        deadline_s=frame.deadline_s,
                        origin_time=frame.origin_time,
                        hop_index=frame.hop_index + 1,
                    )
                    self.schedule_arrival(next_hop, next_frame)

            self._sync_port_event(port_id)
