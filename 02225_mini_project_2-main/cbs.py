"""Credit-Based Shaper model."""

from dataclasses import dataclass


@dataclass
class CreditBasedShaper:
    """Simple CBS credit update model."""

    idle_slope: float
    send_slope: float
    current_credit: float = 0.0

    def update_credit(self, time_delta: float, is_transmitting: bool, has_pending_frames: bool) -> float:
        """Update credit based on transmission state and pending frames."""
        if is_transmitting:
            self.current_credit += self.send_slope * time_delta
        elif has_pending_frames or self.current_credit < 0:
            self.current_credit += self.idle_slope * time_delta
        elif not has_pending_frames and self.current_credit > 0:
            self.current_credit = 0.0

        return self.current_credit
