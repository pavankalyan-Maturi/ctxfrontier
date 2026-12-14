"""Workload registry. W6 (coding) is documented as future work."""
from .base import Workload
from .w1_tabular import TabularQA
from .w2_support import SupportChat
from .w3_multihop import MultiHop
from .w4_agent import ToolAgent
from .w5_handoff import Handoff

WORKLOADS: dict[str, type[Workload]] = {c.name: c for c in [TabularQA, SupportChat, MultiHop, ToolAgent, Handoff]}


def make_workload(name: str) -> Workload:
    return WORKLOADS[name]()
