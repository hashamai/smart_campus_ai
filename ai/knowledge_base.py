"""Small IF-THEN rule system; it alone decides eligibility and authorization."""

from ai.logic_engine import atom_text, backward_chain, forward_chain, request_facts


def check_eligibility(request):
    # Evaluate role and service facts in a predictable rule order.
    # Priority is deliberately not read here: even critical requests need permission.
    role = request["role"]
    service = request["service"]
    permission = request["has_permission"]
    approved = True
    rule = "R1"
    reason = "Campus members may use the library, medical and student services."
    if service == "AI Lab":
        rule = "R2"
        approved = permission and (role == "Instructor" or
                                   (role == "Student" and request["enrolled_in_ai"]))
        reason = ("AI Lab requires permission and either an instructor role or a student enrolled in AI.")
    elif service == "Instructor Resource":
        rule = "R3"
        approved = role == "Instructor"
        reason = "Instructor resources are available only to instructors."
    elif service == "Restricted Room":
        rule = "R4"
        approved = permission
        reason = "Restricted room booking requires explicit permission for every role."
    elif service == "Course Enrollment":
        rule = "R5"
        approved = role == "Student" and request["prerequisite_completed"]
        reason = "AI course enrollment requires a student role and the completed prerequisite."
    elif service == "Seminar":
        rule = "R6"
        approved = role in ("Instructor", "Staff") or permission
        reason = "Instructors and staff may book seminars; students need permission."
    elif service not in ("Library", "Medical", "Student Services") or role not in ("Student", "Instructor", "Staff"):
        rule = "R0"
        approved = False
        reason = "No campus rule supports this role and service combination."
    facts = request_facts(request)
    goal = ("Authorized", request["name"], service)
    proof = backward_chain(goal, facts)
    known, derived = forward_chain(facts)
    approved = proof is not None and goal in known
    return {"approved": approved, "decision": "Approved" if approved else "Rejected",
            "rule": rule, "reason": reason, "query": atom_text(goal),
            "facts": sorted(atom_text(fact) for fact in facts), "proof": proof or [],
            "derived_facts": sorted(atom_text(fact) for fact in derived),
            "checks": {"role": role, "permission": permission,
                       "enrolled_in_ai": request.get("enrolled_in_ai", False),
                       "prerequisite_completed": request.get("prerequisite_completed", False)}}
