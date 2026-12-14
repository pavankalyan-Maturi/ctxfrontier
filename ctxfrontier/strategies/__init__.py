"""Strategy registry. A strategy spec is `name` or `name:arg` (e.g. `full:json`, `rag:8`)."""
from __future__ import annotations

from ..store import ContextStore
from .basic import CacheLayout, Full, Window
from .compress import Lingua, LinguaQI
from .memory import RollingSummary, TypedSlots
from .retrieval import Hierarchical, Rag, TocFetch
from .tabular import SchemaCard

REGISTRY: dict[str, type[ContextStore]] = {c.name: c for c in [
    Full, Window, CacheLayout, Rag, Hierarchical, TocFetch, Lingua, LinguaQI,
    RollingSummary, TypedSlots, SchemaCard]}


def make_strategy(spec: str) -> ContextStore:
    name, _, arg = spec.partition(":")
    if name not in REGISTRY:
        raise KeyError(f"unknown strategy {name!r}; known: {sorted(REGISTRY)}")
    return REGISTRY[name](arg or None)


def supports(spec: str, workload: str) -> bool:
    cls = REGISTRY[spec.partition(":")[0]]
    return cls.workloads is None or workload in cls.workloads
