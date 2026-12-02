"""permission_policy: the real rules (spec: planning/05-spec-access.md).

Carried from the old server's permissions.py approach: pure predicates over the principal and
the tree facts the caller passes in. A worker reads its ancestors' context summaries through
context_assembly, not by reading the ancestor nodes, so can_read_node grants a worker its own
task only.
"""
from .interface import PermissionPolicy
from .types import ADMIN, PLANNER, QUOTE_CLIENT, REVIEW_TASK_LABEL, USER_QUOTE_ORIGINS, WORKER, CAPTURED_EVIDENCE_ORIGINS

IN_PROGRESS = "in_progress"

MINTABLE_BY_ADMIN = frozenset({PLANNER, WORKER, QUOTE_CLIENT})
MINTABLE_BY_PLANNER = frozenset({PLANNER, WORKER})   # decision #20: a planner may mint a dev manager


def _is_admin(p):
    return p.role == ADMIN


def _plans_project(p, project_id):
    return p.role == PLANNER and p.project_id is not None and p.project_id == project_id


def _works_on(p, node):
    return p.role == WORKER and p.scope_node_id is not None and p.scope_node_id == node.node_id


def _manages(p, node):
    """Admin, or a planner inside the node's project."""
    return _is_admin(p) or _plans_project(p, node.project_id)


class RulePermissionPolicy(PermissionPolicy):
    # reading
    def can_read_node(self, p, node, ancestors):
        return _manages(p, node) or _works_on(p, node)

    def can_read_reference(self, p, ref, nodes_citing_it):
        if _is_admin(p):
            return True
        if p.role == PLANNER and ref.origin in USER_QUOTE_ORIGINS + CAPTURED_EVIDENCE_ORIGINS:
            return True   # a planner reads any user quote or captured evidence before it is cited anywhere, so it
            # can pick the lines to cite (build log #153)
        if ref.origin in CAPTURED_EVIDENCE_ORIGINS and p.agent_id is not None and p.agent_id == ref.owner:
            return True
        return any(self.can_read_node(p, n, ()) for n in nodes_citing_it)

    def can_read_temp_entry(self, p, entry):
        return _is_admin(p) or (p.agent_id is not None and p.agent_id == entry.owner)

    def can_read_knowledge_base(self, p, kb):
        """Admin; any planner (access spec); a worker only a KB its node shows: the node's whitelist, else the
        project's worker defaults (roadmap step 13)."""
        if p.role in (ADMIN, PLANNER):
            return True
        return p.role == WORKER and kb.shown_to_worker

    def can_write_knowledge_base(self, p, kb):
        """Admin any KB; a planner the KBs exposed to its project (user: "Planner, admin can too")."""
        return _is_admin(p) or (p.role == PLANNER and p.project_id is not None
                                and p.project_id in kb.exposed_project_ids)

    # tree writes
    def can_create_node(self, p, parent):
        return _manages(p, parent)

    def can_edit_node(self, p, node):
        return _manages(p, node)

    def can_set_state(self, p, node, new_state):
        return _manages(p, node)

    def can_assign(self, p, node):
        return _manages(p, node)

    def can_create_supplementary_task(self, p, task):
        return _manages(p, task) or _works_on(p, task)

    def can_answer_requirement_request(self, p, request):
        return _is_admin(p) or (p.agent_id is not None and p.agent_id == request.assignee)

    def can_add_content(self, p, node):
        return _manages(p, node) or _works_on(p, node)

    # content review
    def can_review(self, p, project_id, own_task):
        if _is_admin(p) or _plans_project(p, project_id):
            return True
        return (own_task is not None and _works_on(p, own_task) and own_task.project_id == project_id
                and REVIEW_TASK_LABEL in own_task.labels and own_task.state == IN_PROGRESS)

    # supersede (build log #100)
    def can_supersede_document(self, p, project_id):
        return _is_admin(p) or _plans_project(p, project_id)

    # the GSN argument (build log #124)
    def can_edit_argument(self, p, project_id):
        return _is_admin(p) or _plans_project(p, project_id)

    # references
    def can_submit_user_quote(self, p):
        return p.role == QUOTE_CLIENT

    def can_store_proposal_response(self, p):
        return _is_admin(p)

    # credentials
    def can_mint(self, p, scope, role):
        if _is_admin(p):
            return role in MINTABLE_BY_ADMIN
        return role in MINTABLE_BY_PLANNER and _plans_project(p, scope.project_id)

    def can_revoke(self, p, token_scope):
        return _is_admin(p) or _plans_project(p, token_scope.project_id)

    def can_rotate(self, p, token):
        return _is_admin(p) or _plans_project(p, token.project_id)
