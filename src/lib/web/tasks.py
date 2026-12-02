"""Story tasks (the player's progression) and the experience table, from the game config.

A task is one delivery: bring `amount` of `resource` within `seconds`. Tasks form
projects (a chain of steps given by one person) inside a region. A task opens at
`level` once the tasks in `requires` are done. Main regions open by player level;
event regions belong to past or running events.
"""
import json
import os
import re

from web import gamedata
from web.gamedata import CAT, humanize, nice, text
from web.i18n import _

_DIR = os.path.join(os.path.dirname(__file__), "gamedata")

try:
    with open(os.path.join(_DIR, "tasks.json"), encoding="utf-8") as f:
        TASKS = json.load(f)
except FileNotFoundError:
    TASKS = []

BY_ID = {t["id"]: t for t in TASKS}
LEVEL_EXP = {int(level): exp for level, exp in CAT.get("player_levels", {}).items()}
MAX_LEVEL = max(LEVEL_EXP, default=0)
# experience earned on reaching each level, from level 1
REACHED = {1: 0}
for _lv in range(1, MAX_LEVEL + 1):
    REACHED[_lv + 1] = REACHED[_lv] + LEVEL_EXP.get(_lv, 0)

# event regions whose own name is only the parent region's
EVENT_REGION_KEYS = {"baltimore_christmas": "event_christmas_2024_NAME",
                     "baltimore_thanksgiving_day": "event_thanksgiving_2024_NAME"}


def _main_regions():
    """Main regions with tasks, in unlock order: [(id, unlock level)]."""
    with_tasks = {t["region"] for t in TASKS}
    regions = CAT.get("regions", {})
    return sorted(((rid, r.get("level") or 0) for rid, r in regions.items() if rid in with_tasks),
                  key=lambda item: regions[item[0]].get("order") or 99)


MAIN_REGIONS = _main_regions()


def region_name(region_id):
    if region_id in CAT.get("regions", {}):
        return nice(text(region_id)) or humanize(region_id)
    for pass_id, p in CAT.get("passes", {}).items():
        if p.get("region") == region_id and text(p.get("name_key")):
            year = re.search(r"(20\d\d)", pass_id)
            return nice(text(p["name_key"])) + (f" {year.group(1)}" if year else "")
    key = EVENT_REGION_KEYS.get(region_id) or (CAT.get("event_regions", {}).get(region_id) or {}).get("name_key")
    name = nice(text(key)) if key else None
    year = re.search(r"(20\d\d)", key or "")
    return (name + (f" {year.group(1)}" if year else "")) if name else humanize(region_id)


def is_main(region_id):
    return any(rid == region_id for rid, _unlock in MAIN_REGIONS)


def resource(resource_id):
    info = CAT.get("resources", {}).get(resource_id) or {}
    return {"id": resource_id, "name": nice(text(resource_id)) or humanize(resource_id),
            "picture": f"/static/resources/{info['file']}" if info.get("file") else None}


def person(person_id):
    info = CAT.get("persons", {}).get(person_id) or {}
    name_key = info.get("name_key") or (person_id or "").replace("_person", "")
    return {"id": person_id, "name": nice(text(name_key)) or humanize(name_key),
            "picture": f"/static/persons/{info['file']}" if info.get("file") else None}


def loco_type(type_id):
    return gamedata.loco_type(type_id)


def project_name(project_id):
    return nice(text(project_id) or text(f"generate_Mission_{project_id}")) or humanize(project_id)


class Project:
    """A chain of tasks from one person in one region, with totals. Names are looked up
    when shown, in the language of the request."""

    def __init__(self, pid, region, steps):
        steps.sort(key=lambda t: (t["step"] or 0, t["level"]))
        self.id, self.region, self.steps = pid, region, steps
        self.level = min(t["level"] for t in steps)
        self.max_level = max(t["level"] for t in steps)
        self.person_id = steps[0]["person"]
        self.exp = sum(t["rewards"].get("Experience", 0) for t in steps)
        self.keys = sum(t["rewards"].get("Keys", 0) for t in steps)
        self.seconds = sum(t["seconds"] for t in steps)
        # prerequisites outside the project: what opens it
        self.after = sorted({r for t in steps for r in t["requires"]
                             if BY_ID.get(r, {}).get("project") != pid})

    @property
    def name(self):
        return project_name(self.id)

    @property
    def person(self):
        return person(self.person_id)


def _projects():
    grouped = {}
    for t in TASKS:
        grouped.setdefault((t["region"], t["project"]), []).append(t)
    return {pid: Project(pid, region, steps) for (region, pid), steps in grouped.items()}


PROJECTS = _projects()


def regions_overview():
    """Every region with its task numbers, main regions first in unlock order."""
    out = []
    for rid in [r for r, _unlock in MAIN_REGIONS] + sorted({t["region"] for t in TASKS} - {r for r, _unlock in MAIN_REGIONS}):
        tasks = [t for t in TASKS if t["region"] == rid]
        out.append({"id": rid, "name": region_name(rid), "main": is_main(rid),
                    "unlock": dict(MAIN_REGIONS).get(rid),
                    "tasks": len(tasks), "projects": len({t["project"] for t in tasks}),
                    "levels": (min(t["level"] for t in tasks), max(t["level"] for t in tasks)),
                    "exp": sum(t["rewards"].get("Experience", 0) for t in tasks)})
    return out


def rewards(task):
    """A task's rewards split for display: experience, keys, season pass points, event pass
    points (every task carries points for each event; they count only while it runs) and
    anything else (gems, resources)."""
    out = {"exp": 0, "keys": 0, "season": 0, "events": {}, "other": []}
    for rid, amount in task["rewards"].items():
        if rid == "Experience":
            out["exp"] = amount
        elif rid == "Keys":
            out["keys"] = amount
        elif rid == "PassPoints_SeasonPass":
            out["season"] = amount
        elif rid.startswith("PassPoints_") or rid.startswith("EventPassPoints"):
            out["events"][humanize(rid.replace("PassPoints_", "").replace("_reward", ""))] = amount
        elif rid == "Hard":
            out["other"].append((_("gems"), amount))
        else:
            out["other"].append((resource(rid.replace("_resource", ""))["name"], amount))
    return out


def task_label(task_id):
    """'road_to_albany_3' -> 'Road to Albany · step 3'."""
    t = BY_ID.get(task_id)
    if not t:
        return humanize(task_id)
    return _("%(project)s · step %(step)s", project=project_name(t["project"]), step=t["step"])


def projects_in(region_id):
    return sorted((p for p in PROJECTS.values() if p.region == region_id),
                  key=lambda p: (p.level, p.name))


def total_exp(level, exp_in_level=0):
    """Experience earned since level 1: every finished level plus the progress inside this one."""
    return REACHED.get(level or 1, 0) + (exp_in_level or 0)


def exp_to(level, exp_in_level, target):
    """Experience still needed from (level, progress inside it) to reach `target`."""
    if not level or target <= level:
        return 0
    return max(0, total_exp(target) - total_exp(level, exp_in_level))


def level_steps(level, exp_in_level, target):
    """One row per level on the way to `target`: experience to the next level and the
    running total from the current position."""
    rows, total = [], 0
    for lv in range(max(1, level), min(target, MAX_LEVEL + 1)):
        need = LEVEL_EXP.get(lv, 0) - ((exp_in_level or 0) if lv == level else 0)
        total += max(0, need)
        rows.append({"reach": lv + 1, "exp": LEVEL_EXP.get(lv, 0), "need": max(0, need), "total": total})
    return rows


def pace(points, days=30):
    """Experience per day from history points [{at, level, experience}] of the last `days`.
    None if the history is shorter than a day."""
    points = sorted((p for p in points if p.get("level")), key=lambda p: p["at"])
    if len(points) < 2:
        return None
    last = points[-1]
    window = [p for p in points if p["at"] >= last["at"] - days * 86400]
    first = window[0]
    span = last["at"] - first["at"]
    if span < 86400:
        return None
    gained = total_exp(last["level"], last.get("experience")) - total_exp(first["level"], first.get("experience"))
    return {"per_day": max(0, gained) / (span / 86400), "days": round(span / 86400, 1),
            "levels": last["level"] - first["level"], "since": first["at"]}


def eta_days(exp_needed, rate):
    if not exp_needed:
        return 0
    if not rate or not rate.get("per_day"):
        return None
    return exp_needed / rate["per_day"]


def progress(level, exp_in_level=0, completed=()):
    """Where a player stands in the main story: the region they are in (the first one not
    completed), what its tasks offer at their level and what opens next."""
    if not level:
        return None
    main = [rid for rid, _unlock in MAIN_REGIONS]
    unlock = dict(MAIN_REGIONS)
    done = [rid for rid in main if rid in set(completed or ())]
    current = next((rid for rid in main if rid not in done), None)
    out = {"level": level, "exp": exp_in_level or 0, "level_exp": LEVEL_EXP.get(level, 0),
           "done": done, "region": None, "next_region": None}
    if not current:
        return out
    tasks = [t for t in TASKS if t["region"] == current]
    open_tasks = [t for t in tasks if t["level"] <= level]
    upcoming = sorted((p for p in projects_in(current) if p.level > level),
                      key=lambda p: (p.level, p.name))
    out["region"] = {
        "id": current, "name": region_name(current), "unlock": unlock[current],
        "tasks": len(tasks), "open": len(open_tasks),
        "projects": len({t["project"] for t in tasks}),
        "open_projects": len({t["project"] for t in open_tasks}),
        "last_level": max((t["level"] for t in tasks), default=0),
        "exp": sum(t["rewards"].get("Experience", 0) for t in tasks),
        "upcoming": [{"project": p, "exp": exp_to(level, exp_in_level, p.level)} for p in upcoming[:3]],
        "upcoming_total": len(upcoming),
    }
    after = main.index(current) + 1
    if after < len(main):
        nxt = main[after]
        out["next_region"] = {"id": nxt, "name": region_name(nxt), "level": unlock[nxt],
                              "exp": exp_to(level, exp_in_level, unlock[nxt])}
    return out


# Marks: for each project of the current region the owner picks its stage:
#   0        not open yet
#   1..N     on step k: steps before it are done, step k is the current one
#   N + 1    done
# Being on a step means what it requires is done, so marking the current steps is enough.

def allowed_steps(project, level):
    """Steps a player of `level` can have done: the leading steps open at that level."""
    n = 0
    for step in project.steps:
        if step["level"] > level:
            break
        n += 1
    return n


def max_stage(project, level):
    """The furthest stage possible at `level`: done if every step is open, else the first
    step still closed by level (the player waits there)."""
    allowed = allowed_steps(project, level)
    return len(project.steps) + 1 if allowed == len(project.steps) else allowed + 1


def done_steps(project, stage):
    return max(0, min(stage - 1, len(project.steps)))


def stages_from_counts(counts):
    """Marks saved as "steps done" (the first version) to stages."""
    out = {}
    for pid, n in (counts or {}).items():
        p = PROJECTS.get(pid)
        if p:
            n = int(n or 0)
            out[pid] = len(p.steps) + 1 if n >= len(p.steps) else (n + 1 if n else 0)
    return out


def normalize_stages(region_id, stages, level):
    """Stages of one region made consistent: no further than the level allows, and every
    step a project has reached has the steps it requires (in other projects) done."""
    def number(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    projects = {p.id: p for p in projects_in(region_id)}
    stage = {pid: max(0, min(number((stages or {}).get(pid)), max_stage(p, level)))
             for pid, p in projects.items()}
    changed = True
    while changed:
        changed = False
        for pid, p in projects.items():
            reached = p.steps[:min(stage[pid], len(p.steps))]  # done steps plus the current one
            for step in reached:
                for req in step["requires"]:
                    src = BY_ID.get(req)
                    if not src or src["project"] not in stage:
                        continue
                    need = src["step"] + 1  # that step done
                    if src["project"] != pid and stage[src["project"]] < need:
                        stage[src["project"]] = need
                        changed = True
    return stage


def step_ready(step, done):
    """True if the steps a step requires are done (by the `done` counts)."""
    for req in step["requires"]:
        src = BY_ID.get(req)
        if src and done.get(src["project"], 0) < src["step"]:
            return False
    return True


def project_state(project, stage, done, level):
    """done | progress (on a step) | available | blocked (waits for other projects) |
    locked (level)."""
    if stage > len(project.steps):
        return "done"
    if stage:
        return "progress"
    first = project.steps[0]
    if first["level"] > level:
        return "locked"
    return "available" if step_ready(first, done) else "blocked"


def plan(level, exp_in_level, completed, stages):
    """The calculator for a player whose owner marked the stages: what is left in the
    current region, what can be done right now and what it takes."""
    base = progress(level, exp_in_level, completed)
    if not base or not base["region"]:
        return None
    region = base["region"]["id"]
    projects = projects_in(region)
    stage = normalize_stages(region, stages, level)
    done = {p.id: done_steps(p, stage[p.id]) for p in projects}
    rows, now_steps, left = [], [], []
    for p in projects:
        n = done[p.id]
        nxt = p.steps[n] if n < len(p.steps) else None
        ready = bool(nxt) and nxt["level"] <= level and step_ready(nxt, done)
        if ready:
            now_steps.append({"project": p, "step": nxt})
        left += p.steps[n:]
        rows.append({"project": p, "stage": stage[p.id], "done": n, "max_stage": max_stage(p, level),
                     "state": project_state(p, stage[p.id], done, level), "next": nxt, "ready": ready})
    exp = lambda ts: sum(t["rewards"].get("Experience", 0) for t in ts)
    left_open = [t for t in left if t["level"] <= level]
    resources = {}
    for t in left:
        r = resources.setdefault(t["resource"], {"resource": resource(t["resource"]), "open": 0, "later": 0})
        r["open" if t["level"] <= level else "later"] += t["amount"] or 0
    finished = [t for p in projects for t in p.steps[:done[p.id]]]
    story_done = exp(finished) + sum(t["rewards"].get("Experience", 0) for t in TASKS
                                     if t["region"] in base["done"])
    last_level = base["region"]["last_level"]
    return {
        **base, "stages": stage, "done_counts": done, "rows": rows, "now": now_steps,
        "tasks_done": len(finished), "tasks_total": sum(len(p.steps) for p in projects),
        "left_open": len(left_open), "left_later": len(left) - len(left_open),
        "exp_left_open": exp(left_open), "exp_left_later": exp(left) - exp(left_open),
        "resources": sorted(resources.values(), key=lambda r: -(r["open"] + r["later"])),
        "last_level": last_level, "exp_to_last": exp_to(level, exp_in_level, last_level),
        # marks claim more story experience than the player has ever earned
        "too_much": story_done > total_exp(level, exp_in_level),
    }
