"""Finite Horn rules, unification and proofs for ground campus queries."""

from core.campus_data import ROLES

RULES = []
for role in ROLES:
    RULES.append(("Member_" + role, [("Role", "?user", role)], ("CampusMember", "?user")))
for service in ["Library", "Medical", "Student Services"]:
    RULES.append(("R1_" + service, [("CampusMember", "?user")], ("Authorized", "?user", service)))
RULES += [
    ("R2_Instructor", [("Role", "?user", "Instructor"), ("Permission", "?user")], ("Authorized", "?user", "AI Lab")),
    ("R2_Student", [("Role", "?user", "Student"), ("Permission", "?user"), ("EnrolledAI", "?user")], ("Authorized", "?user", "AI Lab")),
    ("R3", [("Role", "?user", "Instructor")], ("Authorized", "?user", "Instructor Resource")),
    ("R4", [("CampusMember", "?user"), ("Permission", "?user")], ("Authorized", "?user", "Restricted Room")),
    ("R5", [("Role", "?user", "Student"), ("CompletedPrerequisite", "?user")], ("Authorized", "?user", "Course Enrollment")),
    ("R6_Instructor", [("Role", "?user", "Instructor")], ("Authorized", "?user", "Seminar")),
    ("R6_Staff", [("Role", "?user", "Staff")], ("Authorized", "?user", "Seminar")),
    ("R6_Permission", [("CampusMember", "?user"), ("Permission", "?user")], ("Authorized", "?user", "Seminar")),
]


def atom_text(atom):
    # Format a predicate tuple in familiar logical notation for the proof trace.
    return atom[0] + "(" + ", ".join(atom[1:]) + ")"


def substitute(atom, bindings):
    # Replace bound variables with their ground values in a predicate tuple.
    return tuple(bindings.get(term, term) for term in atom)


def unify(pattern, fact, bindings=None):
    # Match a predicate pattern against a ground fact while preserving bindings.
    # Variables start with '?' and repeated variables must match the same value.
    bindings = dict(bindings or {})
    if len(pattern) != len(fact) or pattern[0] != fact[0]:
        return None
    for term, value in zip(pattern[1:], fact[1:]):
        if term.startswith("?"):
            if term in bindings and bindings[term] != value:
                return None
            bindings[term] = value
        elif term != value:
            return None
    return bindings


def match_all(premises, facts, bindings):
    # Join the facts that satisfy every premise of a Horn rule.
    # Return all consistent bindings; no external inference library is needed.
    if not premises:
        return [bindings]
    matches = []
    for fact in sorted(facts):
        extended = unify(premises[0], fact, bindings)
        if extended is not None:
            matches.extend(match_all(premises[1:], facts, extended))
    return matches


def forward_chain(facts):
    # Repeatedly add consequences until the finite rule set reaches a fixed point.
    # Retain the rule and premises responsible for each newly derived fact.
    known = set(facts)
    derivations = {}
    changed = True
    while changed:
        changed = False
        for rule, premises, conclusion in RULES:
            for bindings in match_all(premises, known, {}):
                new_fact = substitute(conclusion, bindings)
                if new_fact not in known:
                    known.add(new_fact)
                    derivations[new_fact] = (rule, [substitute(p, bindings) for p in premises])
                    changed = True
    return known, derivations


def backward_chain(goal, facts, trail=()):
    # Prove a ground goal by checking facts or recursively proving rule premises.
    # These range-restricted campus rules bind all premise variables in the head.
    if goal in facts:
        return [atom_text(goal) + " is a supplied fact."]
    if goal in trail or len(trail) > 20:
        return None
    for rule, premises, conclusion in RULES:
        bindings = unify(conclusion, goal)
        if bindings is None:
            continue
        proof = []
        for premise in premises:
            part = backward_chain(substitute(premise, bindings), facts, trail + (goal,))
            if part is None:
                break
            proof.extend(part)
        else:
            proof.append(atom_text(goal) + " follows by " + rule + ".")
            return proof
    return None


def request_facts(request):
    # Build facts only from validated role, permission and course information.
    # ANN features and priority have no place in authorization inference.
    name = request["name"]
    facts = set()
    if request["role"] in ROLES:
        facts.add(("Role", name, request["role"]))
    for field, predicate in [("has_permission", "Permission"), ("enrolled_in_ai", "EnrolledAI"), ("prerequisite_completed", "CompletedPrerequisite")]:
        if request.get(field) is True:
            facts.add((predicate, name))
    return facts
