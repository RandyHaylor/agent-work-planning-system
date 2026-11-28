"""level_placement_rules: levels 1-4 linear, branching from 5; side tasks (supplementary tasks and the standing
review task) exempt at any level."""
from planning_system.errors import Invalid

from .types import ABANDONED, LINEAR_LEVELS, SIDE_TASK_LABELS


def _is_supplementary(labels):
    return bool(frozenset(labels) & SIDE_TASK_LABELS)


def _is_main_child(node):
    """A child that holds the parent's one main slot (abandoned ones give it up)."""
    return not _is_supplementary(node.labels) and node.state != ABANDONED


class LevelPlacementRules:
    def check(self, parent_depth, existing_children, labels):
        """Raises Invalid when a second main child would go under a node at levels 1-3.

        parent_depth: 1 for a project node. existing_children: the parent's current children.
        """
        child_level = parent_depth + 1
        if child_level > LINEAR_LEVELS or _is_supplementary(labels):
            return
        if any(_is_main_child(c) for c in existing_children):
            raise Invalid(f"level {child_level} takes one main child; branching starts at level "
                          f"{LINEAR_LEVELS + 1}")
