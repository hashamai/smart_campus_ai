"""Two-variable CSP with explicit backtracking and an in-memory booking list."""

from core.campus_data import ROOMS, TIME_SLOTS


def constraints_satisfied(assignment, request, bookings):
    # Check partial assignments so backtracking can reject invalid choices early.
    # Complete assignments must also avoid room and same-user time conflicts.
    if "room" in assignment:
        room = ROOMS[assignment["room"]]
        if room["service"] != request["service"] or room["capacity"] < request["attendees"]:
            return False
    if "time_slot" in assignment:
        if request["time_slot"] != "Any" and assignment["time_slot"] != request["time_slot"]:
            return False
    if "room" in assignment and "time_slot" in assignment:
        for booking in bookings:
            if booking["time_slot"] == assignment["time_slot"]:
                same_room = booking["room"] == assignment["room"]
                same_user = booking["name"].casefold() == request["name"].casefold()
                if same_room or same_user:
                    return False
    return True


def backtrack(assignment, variables, domains, request, bookings, statistics=None):
    # Assign the next variable and recurse; remove a choice if it cannot succeed.
    # Return the first complete valid assignment, or None after exhausting domains.
    if len(assignment) == len(variables):
        return assignment.copy()
    variable = variables[len(assignment)]
    for value in domains[variable]:
        assignment[variable] = value
        if statistics is not None:
            statistics["choices_tried"] += 1
        if constraints_satisfied(assignment, request, bookings):
            if statistics is not None and len(statistics["trace"]) < 20:
                statistics["trace"].append(f"Accepted partial choice: {variable} = {value}")
            result = backtrack(assignment, variables, domains, request, bookings, statistics)
            if result is not None:
                return result
        if statistics is not None:
            statistics["backtracks"] += 1
            if len(statistics["trace"]) < 20:
                statistics["trace"].append(f"Rejected or undid: {variable} = {value}")
        del assignment[variable]
    return None


def schedule_request(request, bookings, logic_result):
    # Enforce the KB gate again, then solve without changing existing bookings.
    # The router commits a successful assignment only after dependent work succeeds.
    if not logic_result.get("approved"):
        return {"success": False, "reason": "Scheduling requires knowledge-base approval."}
    variables = ["room", "time_slot"]
    domains = {"room": list(ROOMS), "time_slot": TIME_SLOTS}
    statistics = {"choices_tried": 0, "backtracks": 0, "trace": []}
    assignment = backtrack({}, variables, domains, request, bookings, statistics)
    if assignment is None:
        suitable = [name for name, room in ROOMS.items() if room["service"] == request["service"] and room["capacity"] >= request["attendees"]]
        reason = "No matching room has enough capacity." if not suitable else "Suitable rooms or the requester are unavailable in the requested time slots."
        return {"success": False, "reason": reason, "statistics": statistics}
    assignment["name"] = request["name"]
    assignment["location"] = ROOMS[assignment["room"]]["location"]
    return {"success": True, "assignment": assignment,
            "reason": "A conflict-free room and time slot was found.", "statistics": statistics,
            "constraints": ["Service matches the room", "Room capacity covers attendees", "Requested slot is respected", "Room is free at that time", "User has no simultaneous booking"]}
