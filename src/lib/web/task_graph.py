"""Dependency graph of the projects of one region, laid out for an inline SVG.

A project opens after the last step of the projects it requires (the game has no other
kind of link between projects, and none between regions). Projects go in rows by their
depth (the longest chain of requirements before them), top to bottom; inside a row
they are ordered to keep arrows short and crossings few.
"""
from web.tasks import BY_ID, projects_in

NODE_W, NODE_H = 200, 56
GAP_X, GAP_Y = 22, 46
PAD = 8


def requirements(region_id):
    """{project id: [ids of the projects it requires]} for one region."""
    projects = projects_in(region_id)
    ids = {p.id for p in projects}
    return {p.id: sorted({BY_ID[r]["project"] for r in p.after
                          if r in BY_ID and BY_ID[r]["project"] in ids}) for p in projects}


def _depths(needs):
    depth = {}

    def walk(pid, path=()):
        if pid in depth:
            return depth[pid]
        if pid in path:  # a cycle would be a data error; cut it
            return 0
        depth[pid] = 1 + max((walk(q, path + (pid,)) for q in needs[pid]), default=-1)
        return depth[pid]

    for pid in needs:
        walk(pid)
    return depth


def _order(rows, needs, rounds=6):
    """Barycenter ordering: each project moves toward the mean place of its neighbours."""
    users = {pid: [] for pid in needs}
    for pid, reqs in needs.items():
        for q in reqs:
            users[q].append(pid)
    for k in range(rounds):
        forward = k % 2 == 0
        span = range(1, len(rows)) if forward else range(len(rows) - 2, -1, -1)
        for r in span:
            pos = {pid: i for row in rows for i, pid in enumerate(row)}
            def key(pid, i):
                near = needs[pid] if forward else users[pid]
                return (sum(pos[q] for q in near) / len(near)) if near else i
            rows[r] = [pid for _, pid in sorted(((key(pid, i), pid) for i, pid in enumerate(rows[r])),
                                                key=lambda item: item[0])]
    return rows


def in_order(region_id, projects):
    """Projects sorted the way the graph reads: by depth, then level and name."""
    depth = _depths(requirements(region_id))
    return sorted(projects, key=lambda p: (depth.get(p.id, 0), p.level, p.name))


def layout(region_id, states=None, stages=None):
    """{width, height, nodes, edges}. states/stages: per project id, from a player's marks
    (stage: 0 not open, k on step k, steps + 1 done)."""
    projects = {p.id: p for p in projects_in(region_id)}
    needs = requirements(region_id)
    depth = _depths(needs)
    rows = [[] for _ in range(max(depth.values(), default=-1) + 1)]
    for pid in sorted(projects, key=lambda pid: (projects[pid].level, projects[pid].name)):
        rows[depth[pid]].append(pid)
    rows = _order(rows, needs)
    widest = max((len(row) for row in rows), default=0)
    width = widest * (NODE_W + GAP_X) - GAP_X + 2 * PAD
    nodes, where = [], {}
    for r, row in enumerate(rows):
        left = PAD + (width - 2 * PAD - (len(row) * (NODE_W + GAP_X) - GAP_X)) / 2
        for i, pid in enumerate(row):
            x, y = left + i * (NODE_W + GAP_X), PAD + r * (NODE_H + GAP_Y)
            where[pid] = (x, y)
            p = projects[pid]
            stage = (stages or {}).get(pid)
            nodes.append({"project": p, "x": x, "y": y, "state": (states or {}).get(pid, ""),
                          "stage": stage, "steps": len(p.steps),
                          "done": None if stage is None else max(0, min(stage - 1, len(p.steps)))})
    edges = []
    for pid, reqs in needs.items():
        x2, y2 = where[pid][0] + NODE_W / 2, where[pid][1]
        for q in reqs:
            x1, y1 = where[q][0] + NODE_W / 2, where[q][1] + NODE_H
            bend = max(18, (y2 - y1) / 2)
            edges.append({"d": f"M{x1:.0f},{y1:.0f} C{x1:.0f},{y1 + bend:.0f} {x2:.0f},{y2 - bend:.0f} {x2:.0f},{y2:.0f}",
                          "state": (states or {}).get(q, "")})
    height = PAD * 2 + len(rows) * (NODE_H + GAP_Y) - GAP_Y
    return {"width": width, "height": height, "nodes": nodes, "edges": edges,
            "node_w": NODE_W, "node_h": NODE_H}
