"""Spending ledgers (stage 4: "Spending never exceeds a budget that this specification or the caller sets").

``Budget`` is one build's ledger: at most ``per_build`` units, and, when a ``SharedLedger`` is given
(a batch), also never more than the batch's remaining units.  A call is reserved BEFORE it is made;
a call the provider refuses with an error status is refunded (it costs nothing); a call that times out
or loses its connection keeps its full price.  Everything is thread-safe.
"""
from __future__ import annotations

import threading
from typing import Optional


class SharedLedger:
    """A batch's budget, shared by the builds that run under it."""

    def __init__(self, total: int, spent: int = 0):
        self.total = int(total)
        self._spent = int(spent)
        self._lock = threading.Lock()

    def reserve(self, units: int) -> bool:
        with self._lock:
            if units < 0 or self._spent + units > self.total:
                return False
            self._spent += units
            return True

    def refund(self, units: int) -> None:
        with self._lock:
            self._spent = max(0, self._spent - units)

    @property
    def spent(self) -> int:
        with self._lock:
            return self._spent

    @property
    def remaining(self) -> int:
        with self._lock:
            return self.total - self._spent


class Budget:
    def __init__(self, per_build: int = 80, shared: Optional[SharedLedger] = None, spent: int = 0):
        self.per_build = min(int(per_build), 80)
        self.shared = shared
        self._spent = int(spent)  # units already spent by this build (e.g. before a restart)
        self._lock = threading.Lock()

    def reserve(self, units: int) -> bool:
        """Take ``units`` for a call about to be made; False (nothing taken) when a cap would be exceeded."""
        with self._lock:
            if units < 0 or self._spent + units > self.per_build:
                return False
            if self.shared is not None and not self.shared.reserve(units):
                return False
            self._spent += units
            return True

    def refund(self, units: int) -> None:
        """Give back a reservation (the provider refused the call)."""
        with self._lock:
            self._spent = max(0, self._spent - units)
        if self.shared is not None:
            self.shared.refund(units)

    def settle(self, reserved: int, actual: int) -> None:
        """The call turned out to cost ``actual`` (never more than reserved): return the difference."""
        if actual < reserved:
            self.refund(reserved - actual)

    def can_afford(self, units: int) -> bool:
        with self._lock:
            if self._spent + units > self.per_build:
                return False
        return self.shared is None or self.shared.remaining >= units

    @property
    def spent(self) -> int:
        with self._lock:
            return self._spent

    @property
    def remaining(self) -> int:
        with self._lock:
            r = self.per_build - self._spent
        if self.shared is not None:
            r = min(r, self.shared.remaining)
        return max(0, r)
