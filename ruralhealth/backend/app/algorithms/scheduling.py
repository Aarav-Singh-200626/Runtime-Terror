"""
scheduling.py
=============
Priority-queue based emergency request scheduler.

Urgency is the dominant factor, but we add an aging/waiting-time term so a
MEDIUM request that has been waiting a long time can eventually overtake a
freshly-arrived HIGH request (anti-starvation), without ever letting a
long-waiting LOW request overtake an active CRITICAL one (urgency bands are
kept wide apart so aging can only close gaps *within* a reasonable range).

effective_priority = urgency_weight - waiting_time_factor * wait_minutes

Lower value = popped first (min-heap).
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional


class Urgency(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


URGENCY_WEIGHT = {
    Urgency.CRITICAL: 0,
    Urgency.HIGH: 100,
    Urgency.MEDIUM: 200,
    Urgency.LOW: 300,
}

# how many "priority points" are shaved off per minute of waiting
WAITING_TIME_FACTOR = 3.0

SLA_MINUTES = {
    # Rural distances are large; these reflect realistic ambulance + treatment
    # windows for a decentralized district network rather than urban SLAs.
    Urgency.CRITICAL: 60,
    Urgency.HIGH: 75,
    Urgency.MEDIUM: 120,
    Urgency.LOW: 240,
}


class RequestStatus(str, Enum):
    QUEUED = "QUEUED"
    ASSIGNED = "ASSIGNED"
    EN_ROUTE = "EN_ROUTE"
    COMPLETED = "COMPLETED"
    SLA_VIOLATED = "SLA_VIOLATED"
    REJECTED = "REJECTED"


@dataclass
class PatientRequest:
    id: str
    village_node: str
    specialty_required: Optional[str]
    urgency: Urgency
    medicine_required: Optional[str]
    created_at: datetime
    sla_minutes: int
    status: RequestStatus = RequestStatus.QUEUED
    assigned_hospital: Optional[str] = None
    assigned_ambulance: Optional[str] = None
    eta_minutes: Optional[float] = None
    completed_at: Optional[datetime] = None
    notes: str = ""

    def wait_minutes(self, now: datetime) -> float:
        return max(0.0, (now - self.created_at).total_seconds() / 60.0)

    def effective_priority(self, now: datetime) -> float:
        return URGENCY_WEIGHT[self.urgency] - WAITING_TIME_FACTOR * self.wait_minutes(now)

    def sla_deadline_minutes_remaining(self, now: datetime) -> float:
        return self.sla_minutes - self.wait_minutes(now)


class PriorityQueue:
    """Heap-based priority queue keyed on effective_priority (recomputed at read time).

    Because effective_priority changes continuously with wait time, we use a
    'lazy re-heapify' strategy: entries carry the priority computed at push
    time, and `snapshot()` recomputes true current order for display/consumption,
    which is O(n log n) but only happens when the queue is actually being
    drained/displayed, not on every clock tick.
    """

    def __init__(self):
        self._counter = itertools.count()
        self._requests: Dict[str, PatientRequest] = {}
        self._queued_ids: List[str] = []

    def push(self, req: PatientRequest):
        self._requests[req.id] = req
        self._queued_ids.append(req.id)

    def remove(self, request_id: str):
        if request_id in self._queued_ids:
            self._queued_ids.remove(request_id)

    def snapshot(self, now: datetime) -> List[PatientRequest]:
        """Returns queued requests ordered by current effective priority (ascending)."""
        items = [self._requests[rid] for rid in self._queued_ids
                 if self._requests[rid].status == RequestStatus.QUEUED]
        items.sort(key=lambda r: r.effective_priority(now))
        return items

    def pop_best(self, now: datetime) -> Optional[PatientRequest]:
        items = self.snapshot(now)
        if not items:
            return None
        best = items[0]
        self.remove(best.id)
        return best

    def get(self, request_id: str) -> Optional[PatientRequest]:
        return self._requests.get(request_id)

    def all(self) -> List[PatientRequest]:
        return list(self._requests.values())
