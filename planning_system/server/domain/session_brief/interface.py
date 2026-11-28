"""Public interface of session_brief."""
from abc import ABC, abstractmethod
from typing import Sequence

from .types import NodeId, SessionBrief


class SessionBriefs(ABC):
    @abstractmethod
    def brief(self, node_id: NodeId, role: str, level_names: Sequence[str] = ()) -> SessionBrief:
        """The short start prompt for a `role` session on `node_id` (build log #71): role + node, the node's own
        summary and content with cited quotes, ancestors' summaries, how to turn in / plan, where the rules are.
        level_names: the planning levels (planner brief only). Raises Invalid for a role other than
        worker / planner."""
