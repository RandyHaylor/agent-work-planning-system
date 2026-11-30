"""Shared setup for the in-process end-to-end tests: every node is a GSN Goal and is a draft until submitted, and no
node can be added while a node is in draft or a review is open (build log #124). These helpers build the levels the
way a planner does: create the node with its goal statement, submit it, and have the standing review task pass its
reviews."""
ADMIN_PASSWORD = "correct horse battery"
CHAIN = (("Plan", "high-level plan"), ("Design", "design"), ("Modules", "module specs"))


class Reviews:
    """The /reviews routes over raw HTTP (the api_client's review methods are built by the client side)."""

    def __init__(self, http, token):
        self._http, self._headers = http, {"Authorization": f"Bearer {token}"}

    def list(self, project_id, status=None):
        params = {"project_id": project_id, **({"status": status} if status else {})}
        return self._http.get("/reviews", params=params, headers=self._headers)

    def take(self, project_id):
        return self._http.post("/reviews/take", json={"project_id": project_id}, headers=self._headers)

    def verdict(self, review_id, passed, reason, suggested_title=None, findings=()):
        return self._http.post(f"/reviews/{review_id}/verdict", headers=self._headers,
                               json={"passed": passed, "reason": reason, "suggested_title": suggested_title,
                                     "findings": list(findings)})


def decide_all(reviewer, project_id, decide):
    """Takes every pending review; decide(packet) -> (passed, reason, findings)."""
    decided = []
    while True:
        taken = reviewer.take(project_id)
        if taken.status_code == 204:
            return decided
        packet = taken.json()
        passed, reason, findings = decide(packet)
        assert reviewer.verdict(packet["review_id"], passed, reason, None, findings).status_code == 200
        decided.append(packet)


def pass_all(reviewer, project_id):
    return decide_all(reviewer, project_id, lambda p: (True, "supported", []))


def passed_node(client, reviewer, parent_id, title, level, summary, project_id, **kw):
    """A node created with its goal statement, submitted, and its reviews passed."""
    node = client.create_node(parent_id, title, level, summary, goal_statement=f"{title} is settled.", **kw)
    client.submit_node(node["id"])
    pass_all(reviewer, project_id)
    return node


def start(api, http, title="Cache service", summary="We are building a caching service."):
    """admin, project (submitted and passed), reviewer (the standing review task's worker)."""
    admin = api.with_token(api.start_admin_session(ADMIN_PASSWORD)["token"])
    project = admin.create_project(title, summary)
    admin.update_node(project["id"], goal_statement=f"We build a {title.lower()}.")
    review_task = admin.create_node(project["id"], "citation review", "build", "Review claims.", labels=["review"])
    reviewer = Reviews(http, admin.assign(review_task["id"], "reviewer-1", "main")["worker_token"])
    admin.set_state(review_task["id"], "in_progress")
    admin.submit_node(project["id"])
    pass_all(reviewer, project["id"])
    return admin, project, reviewer


def chain(admin, reviewer, project, levels=CHAIN):
    """Levels 2-4 under the project, each submitted and passed; returns the last."""
    parent = project
    for title, level in levels:
        parent = passed_node(admin, reviewer, parent["id"], title, level, f"{title} for the cache.", project["id"])
    return parent
