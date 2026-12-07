"""An illustrative six-group exam CSP with MRV and forward checking."""

from core.campus_data import TIME_SLOTS

GROUPS = {"G1": 45, "G2": 40, "G3": 55, "G4": 30, "G5": 50, "G6": 35}
CLASHES = [("G1", "G2"), ("G1", "G4"), ("G2", "G4"),
           ("G3", "G5"), ("G3", "G6"), ("G5", "G6"),
           ("G1", "G3"), ("G2", "G5")]
EXAM_ROOMS = {"Exam Hall": 120, "Seminar Room": 60, "Science Room": 50}


def compatible(group, value, other, other_value):
    # Enforce shared-student clashes, unique room/time pairs and G4 before G3.
    # Value is a tuple of slot index and room name.
    if value == other_value:
        return False
    if (group, other) in CLASHES or (other, group) in CLASHES:
        if value[0] == other_value[0]:
            return False
    if group == "G4" and other == "G3":
        return value[0] < other_value[0]
    if group == "G3" and other == "G4":
        return value[0] > other_value[0]
    return True


def exam_backtrack(assignment, domains, statistics):
    # Choose the smallest remaining domain and forward-check each choice.
    # Undo failed choices and count work so the user can explain the search.
    if len(assignment) == len(domains):
        return dict(assignment)
    variable = min((g for g in domains if g not in assignment), key=lambda g: (len(domains[g]), g))
    for value in domains[variable]:
        statistics["choices_tried"] += 1
        if not all(compatible(variable, value, g, v) for g, v in assignment.items()):
            continue
        assignment[variable] = value
        reduced = {g: list(values) for g, values in domains.items()}
        for group in domains:
            if group not in assignment:
                reduced[group] = [v for v in domains[group] if compatible(variable, value, group, v)]
                statistics["values_pruned"] += len(domains[group]) - len(reduced[group])
        if all(reduced[g] for g in domains if g not in assignment):
            result = exam_backtrack(assignment, reduced, statistics)
            if result is not None:
                return result
        del assignment[variable]
        statistics["backtracks"] += 1
    return None


def solve_exam_schedule():
    # Build domains with sufficient room capacity and solve the illustrative CSP.
    # This demonstration uses its own resources and does not alter service bookings.
    domains = {g: [(slot, room) for slot in range(len(TIME_SLOTS)) for room, capacity in EXAM_ROOMS.items() if capacity >= size] for g, size in GROUPS.items()}
    statistics = {"choices_tried": 0, "backtracks": 0, "values_pruned": 0}
    assignment = exam_backtrack({}, domains, statistics)
    rows = [] if assignment is None else [{"group": g, "students": GROUPS[g], "time_slot": TIME_SLOTS[v[0]], "room": v[1]} for g, v in sorted(assignment.items())]
    return {"success": assignment is not None, "assignment": assignment, "rows": rows, "statistics": statistics}
