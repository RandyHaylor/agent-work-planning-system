"""node_argument: the node tree as one GSN argument (05-spec-gsn-node-tree.md). Each node is a Goal, parent -> child
is SupportedBy, a node's content elements hang under its Goal, plus the links a planner adds by hand; built with the
standalone assurance_case core, which checks every GSN rule. Public: NodeArgument (ABC), NodeArgumentService,
ArgumentLinkStoragePort, ArgumentLink, ProjectArgument, node_goal_id, element_type, relationship_type."""
from .element_naming import element_type, id_prefix, node_goal_id, relationship_type
from .interface import NodeArgument
from .node_argument import NodeArgumentService
from .ports import ArgumentLinkStoragePort
from .types import ArgumentLink, ProjectArgument

__all__ = ["ArgumentLink", "ArgumentLinkStoragePort", "NodeArgument", "NodeArgumentService", "ProjectArgument",
           "element_type", "id_prefix", "node_goal_id", "relationship_type"]
