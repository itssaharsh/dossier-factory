"""Spending ledgers (stage 4: "Spending never exceeds a budget that this specification or the caller sets").

Protocol used by the engine for EVERY provider call (search, extract, extract of an original, research):

    token = ledger.reserve(units, info)   # before the call; None = a cap would be exceeded: do not call
    ...make the call...
    ledger.settle(token, billed)          # 0 when the provider refused it, ``units`` when it answered
                                          # (also no_page) or the call timed out / lost its connection

``Budget`` is one build's ledger (at most ``per_build`` <= 80 units) and may chain to a ``parent`` (a batch's
``SharedLedger``) that enforces its own cap.  Both are thread-safe and may be subclassed: ``reserve`` /
``settle`` are the hooks (e.g. to write a durable intent before returning and the outcome after).
``info`` is a dict describing the call (provider, kind, query or urls, depth, render).
"""
from __future__ import annotations

import threading
from typing import Any, Optional


class Reservation:
    """What a successful ``reserve`` returns (truthy)."""

    __slots__ = ("units", "info", "parent", "settled")

    def __init__(self, units: int, info: Optional[dict] = None, parent: Optional["Reservation"] = None):
        self.units = units
        self.info = info or {}
        self.parent = parent
        self.settled = False


class Ledger:
    """A capped, thread-safe ledger.  ``cap`` units at most; chained to an optional ``parent`` ledger."""

    def __init__(self, cap: int, parent: Optional["Ledger"] = None, spent: int = 0):
        self.cap = int(cap)
        self.parent = parent
        self._spent = int(spent)
        self._lock = threading.Lock()

    # -- protocol --------------------------------------------------------------------------------
    def reserve(self, units: int, info: Optional[dict] = None) -> Optional[Reservation]:
        with self._lock:
            if units < 0 or self._spent + units > self.cap:
                return None
            ptoken = None
            if self.parent is not None:
                ptoken = self.parent.reserve(units, info)
                if ptoken is None:
                    return None
            self._spent += units
            return Reservation(units, info, ptoken)

    def settle(self, token: Optional[Reservation], billed: int) -> None:
        """The call cost ``billed`` units (never more than reserved): give back the difference."""
        if token is None or token.settled:
            return
        token.settled = True
        back = max(0, token.units - int(billed))
        if back:
            with self._lock:
                self._spent = max(0, self._spent - back)
        if self.parent is not None and token.parent is not None:
            self.parent.settle(token.parent, billed)

    # -- conveniences ----------------------------------------------------------------------------
    def refund(self, units: int) -> None:
        with self._lock:
            self._spent = max(0, self._spent - units)
        if self.parent is not None:
            self.parent.refund(units)

    def can_afford(self, units: int) -> bool:
        with self._lock:
            if self._spent + units > self.cap:
                return False
        return self.parent is None or self.parent.can_afford(units)

    @property
    def spent(self) -> int:
        with self._lock:
            return self._spent

    @property
    def remaining(self) -> int:
        with self._lock:
            r = self.cap - self._spent
        if self.parent is not None:
            r = min(r, self.parent.remaining)
        return max(0, r)


class SharedLedger(Ledger):
    """A batch's budget, shared by the builds that run under it."""

    def __init__(self, total: int, spent: int = 0):
        super().__init__(total, None, spent)

    @property
    def total(self) -> int:
        return self.cap


class Budget(Ledger):
    """One build's ledger: at most ``per_build`` (<= 80) units, chained to an optional shared parent."""

    def __init__(self, per_build: int = 80, shared: Optional[Ledger] = None, spent: int = 0):
        super().__init__(min(int(per_build), 80), shared, spent)

    @property
    def per_build(self) -> int:
        return self.cap

    @property
    def shared(self) -> Optional[Ledger]:
        return self.parent
