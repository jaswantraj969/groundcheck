"""Power state (AC / battery / unknown) for labelling timed results.

Latency is quoted only from runs where every timing was on AC. Windows exposes the current
state through GetSystemPowerStatus; elsewhere the state is "unknown", never assumed.
"""

from __future__ import annotations

import sys
from typing import Literal

PowerState = Literal["ac", "battery", "unknown"]


def power_state() -> PowerState:
    if sys.platform != "win32":
        return "unknown"
    import ctypes

    class SystemPowerStatus(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_ubyte),
            ("BatteryFlag", ctypes.c_ubyte),
            ("BatteryLifePercent", ctypes.c_ubyte),
            ("SystemStatusFlag", ctypes.c_ubyte),
            ("BatteryLifeTime", ctypes.c_ulong),
            ("BatteryFullLifeTime", ctypes.c_ulong),
        ]

    status = SystemPowerStatus()
    windll = getattr(ctypes, "windll", None)
    if windll is None or not windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return "unknown"
    mapping: dict[int, PowerState] = {0: "battery", 1: "ac"}
    return mapping.get(int(status.ACLineStatus), "unknown")


class PowerTracker:
    """Samples the power state at each timed item; the run is AC-only if every sample was AC."""

    def __init__(self) -> None:
        self.samples: list[PowerState] = []

    def sample(self) -> PowerState:
        state = power_state()
        self.samples.append(state)
        return state

    def label(self) -> PowerState | Literal["mixed"]:
        states = set(self.samples)
        if not states:
            return "unknown"
        if len(states) == 1:
            return next(iter(states))
        return "mixed"

    def as_dict(self) -> dict[str, object]:
        return {
            "label": self.label(),
            "ac": self.samples.count("ac"),
            "battery": self.samples.count("battery"),
            "unknown": self.samples.count("unknown"),
            "latency_quotable": self.label() == "ac",
        }
