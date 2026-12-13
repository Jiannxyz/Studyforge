# ruff: noqa: E501
# ==============================================================================
# CS 3110: Software Engineering 1
# Source   : CS 3110: Laboratory Learning Task 7
# Section  : THE PROJECT MANAGEMENT TOOLKIT
# File     : pm_toolkit.py
# Purpose  : Function Points, COCOMO, PERT, CPM, and risk register toolkit
# ==============================================================================

"""
CS 3110: Software Engineering 1
Tool: Project Management Toolkit (Function Points, COCOMO, PERT, CPM, Risk)
Usage:
  python tools/pm_toolkit.py fp     docs/planning/function_points.json
  python tools/pm_toolkit.py cocomo <KLOC> [organic|semi-detached|embedded]
  python tools/pm_toolkit.py pert   docs/planning/pert.csv     (task,o,m,p)
  python tools/pm_toolkit.py cpm    docs/planning/schedule.csv (id,task,days,predecessors)
  python tools/pm_toolkit.py risk   docs/planning/risks.csv
        (id,risk,category,probability,impact,probability_pct,cost_hours)
Predecessors are separated by ';'. Probability and impact are rated 1 to 5.
"""

import csv
import json
import math
import sys

FP_WEIGHTS = {
    "EI": {"simple": 3, "average": 4, "complex": 6},
    "EO": {"simple": 4, "average": 5, "complex": 7},
    "EQ": {"simple": 3, "average": 4, "complex": 6},
    "ILF": {"simple": 7, "average": 10, "complex": 15},
    "EIF": {"simple": 5, "average": 7, "complex": 10},
}
COCOMO = {
    "organic": (2.4, 1.05, 2.5, 0.38),
    "semi-detached": (3.0, 1.12, 2.5, 0.35),
    "embedded": (3.6, 1.20, 2.5, 0.32),
}


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return [
            {k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(handle)
        ]


def cmd_fp(path):
    data = json.load(open(path, encoding="utf-8"))
    ufp, per_type = 0, {}
    for item in data["functions"]:
        kind, level = item["type"].upper(), item["complexity"].lower()
        weight = FP_WEIGHTS[kind][level]
        per_type[kind] = per_type.get(kind, 0) + weight
        ufp += weight
    gsc = data["gsc"]
    if len(gsc) != 14 or not all(0 <= value <= 5 for value in gsc.values()):
        raise ValueError("gsc must rate exactly 14 characteristics from 0 to 5")
    tdi = sum(gsc.values())
    vaf = 0.65 + 0.01 * tdi
    for kind in FP_WEIGHTS:
        if kind in per_type:
            print(f"{kind:<4}{per_type[kind]:>5} FP")
    print(f"UFP = {ufp}, TDI = {tdi}, VAF = {vaf:.2f}, AFP = {ufp * vaf:.1f}")
    if "loc_per_fp" in data:
        loc = ufp * vaf * data["loc_per_fp"]
        print(f"Size at {data['loc_per_fp']} LOC/FP = {loc:,.0f} LOC ({loc / 1000:.2f} KLOC)")


def cmd_cocomo(kloc, mode="organic"):
    if mode not in COCOMO:
        raise ValueError(f"unknown mode '{mode}'; use organic, semi-detached, or embedded")
    a, b, c, d = COCOMO[mode]
    effort = a * float(kloc) ** b
    duration = c * effort**d
    print(f"Basic COCOMO ({mode}), {float(kloc):.2f} KLOC")
    print(f"Effort   = {effort:.2f} person-months ({effort * 152:,.0f} hours)")
    print(f"Duration = {duration:.2f} months, average staff = {effort / duration:.1f}")


def cmd_pert(path):
    total, variance = 0.0, 0.0
    for row in read_csv(path):
        optimistic, likely, pessimistic = float(row["o"]), float(row["m"]), float(row["p"])
        if not optimistic <= likely <= pessimistic:
            raise ValueError(f"{row['task']}: need o <= m <= p")
        expected = (optimistic + 4 * likely + pessimistic) / 6
        deviation = (pessimistic - optimistic) / 6
        total, variance = total + expected, variance + deviation**2
        print(f"{row['task']:<32} TE={expected:7.2f}  SD={deviation:5.2f}")
    total_deviation = math.sqrt(variance)
    print(
        f"Total TE = {total:.1f}, SD = {total_deviation:.2f}, about 95% within {total + 1.645 * total_deviation:.1f}"
    )


def cmd_cpm(path):
    rows = read_csv(path)
    tasks = {
        row["id"]: (
            row["task"],
            float(row["days"]),
            [item.strip() for item in row["predecessors"].split(";") if item.strip()],
        )
        for row in rows
    }
    for task_id, (_, _, predecessors) in tasks.items():
        for predecessor in predecessors:
            if predecessor not in tasks:
                raise ValueError(f"task {task_id}: unknown predecessor {predecessor}")
    order, placed = [], set()
    while len(order) < len(tasks):
        ready = [
            task_id
            for task_id in tasks
            if task_id not in placed and all(item in placed for item in tasks[task_id][2])
        ]
        if not ready:
            raise ValueError(
                "dependency cycle among: "
                + ", ".join(task_id for task_id in tasks if task_id not in placed)
            )
        order.extend(ready)
        placed.update(ready)
    earliest_start, earliest_finish = {}, {}
    for task_id in order:
        earliest_start[task_id] = max(
            (earliest_finish[item] for item in tasks[task_id][2]), default=0.0
        )
        earliest_finish[task_id] = earliest_start[task_id] + tasks[task_id][1]
    end = max(earliest_finish.values())
    latest_start, latest_finish = {}, {}
    for task_id in reversed(order):
        successors = [item for item in tasks if task_id in tasks[item][2]]
        latest_finish[task_id] = min((latest_start[item] for item in successors), default=end)
        latest_start[task_id] = latest_finish[task_id] - tasks[task_id][1]
    print(f"{'ID':<5}{'Task':<30}{'Days':>5}{'ES':>6}{'EF':>6}{'LS':>6}{'LF':>6}{'Slack':>7}")
    for task_id in order:
        slack = latest_start[task_id] - earliest_start[task_id]
        mark = "  *" if abs(slack) < 1e-9 else ""
        print(
            f"{task_id:<5}{tasks[task_id][0]:<30}{tasks[task_id][1]:>5g}{earliest_start[task_id]:>6g}{earliest_finish[task_id]:>6g}{latest_start[task_id]:>6g}{latest_finish[task_id]:>6g}{slack:>7g}{mark}"
        )
    critical = [
        task_id for task_id in order if abs(latest_start[task_id] - earliest_start[task_id]) < 1e-9
    ]
    print(f"Critical path: {' -> '.join(critical)}; duration {end:g} days")


def cmd_risk(path):
    risks = read_csv(path)
    for risk in risks:
        risk["p"], risk["i"] = int(risk["probability"]), int(risk["impact"])
        if not (1 <= risk["p"] <= 5 and 1 <= risk["i"] <= 5):
            raise ValueError(f"{risk['id']}: probability and impact must be 1 to 5")
        risk["re"] = float(risk["probability_pct"]) / 100 * float(risk["cost_hours"])
    risks.sort(key=lambda risk: (-risk["p"] * risk["i"], -risk["re"]))
    print(f"{'ID':<5}{'Score':>6}{'RE(h)':>8}  Risk")
    for risk in risks:
        print(
            f"{risk['id']:<5}{risk['p'] * risk['i']:>6}{risk['re']:>8.1f}  {risk['risk']} [{risk['category']}]"
        )
    print("\nHeat map (rows: probability 5..1, columns: impact 1..5)")
    for probability in range(5, 0, -1):
        cells = [
            ",".join(
                risk["id"] for risk in risks if risk["p"] == probability and risk["i"] == impact
            )
            or "."
            for impact in range(1, 6)
        ]
        print(f"  P{probability} |" + "|".join(f"{cell:^7}" for cell in cells) + "|")
    top = sorted(risks, key=lambda risk: -risk["re"])[:5]
    print(
        f"\nContingency reserve (top {len(top)} by exposure): {sum(risk['re'] for risk in top):.1f} hours"
    )


def main(argv):
    if len(argv) < 3 or argv[1] not in ("fp", "cocomo", "pert", "cpm", "risk"):
        print(__doc__)
        return 2
    try:
        {"fp": cmd_fp, "cocomo": cmd_cocomo, "pert": cmd_pert, "cpm": cmd_cpm, "risk": cmd_risk}[
            argv[1]
        ](*argv[2:])
    except KeyError as error:
        print(f"ERROR: missing or unknown field {error}")
        return 1
    except (ValueError, FileNotFoundError) as error:
        print(f"ERROR: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
