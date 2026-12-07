"""Format a coherent user-facing result for every pipeline."""


def format_response(result, detailed=False):
    # Combine only the module outputs that exist in this request's result.
    # Keep errors visible without assuming preprocessing succeeded.
    lines = ["\n" + "=" * 66, "SMART CAMPUS RESULT", "=" * 66]
    request = result.get("request")
    if request:
        lines += [f"User: {request['name']} ({request['role']})", f"Request: {request['request_type']}"]
        if "service" in request:
            lines.append("Service: " + request["service"])
    lines.append("Modules: " + " -> ".join(result["modules"] + ["Final Response"]))
    if "ann" in result:
        ann = result["ann"]
        lines += [f"Perceptron: {ann['binary']}", f"MLP priority: {ann['priority']}", ann["reason"]]
        lines.append("MLP outputs: " + " | ".join(f"{name} {value:.1%}" for name, value in ann["probabilities"].items()))
        lines.append("These are model outputs, not calibrated confidence scores.")
        if detailed:
            lines.append("Normalized features: " + ", ".join(f"{key}={value:.3f}" for key, value in ann.get("features", {}).items()))
    if "logic" in result:
        logic = result["logic"]
        lines += [f"Eligibility: {logic['decision']} ({logic['rule']})", logic["reason"]]
        if detailed:
            lines += ["Facts: " + "; ".join(logic.get("facts", [])), "Query: " + logic.get("query", "")]
            lines += ["  Proof: " + step for step in logic.get("proof", [])]
            if not logic["approved"]:
                lines.append("The required authorization could not be proved from the supplied facts.")
    if "csp" in result and result["csp"]["success"]:
        assignment = result["csp"]["assignment"]
        lines += [f"Room: {assignment['room']}", f"Time: {assignment['time_slot']}"]
        if not result["success"]:
            lines.append("Allocation was not committed because a later stage failed.")
        if detailed:
            lines.extend("  Constraint satisfied: " + item for item in result["csp"].get("constraints", []))
    if detailed and "csp" in result:
        stats = result["csp"].get("statistics", {})
        lines.append(f"CSP work: {stats.get('choices_tried', 0)} choices, {stats.get('backtracks', 0)} rejected/undone choices")
        lines.extend("  CSP trace: " + step for step in stats.get("trace", []))
    if "search" in result and result["search"]["success"]:
        route = result["search"]
        lines += [f"Algorithm: {route['algorithm']}", "Route: " + " -> ".join(route["path"]),
                  f"Total: {route['cost']} {route['unit']}"]
        lines.append(f"Path segments: {route.get('hops', len(route['path'])-1)} | Weighted cost: {route.get('weighted_cost', route['cost'])} | Nodes expanded: {route.get('nodes_expanded', '-')}")
        if detailed:
            lines.append("Expansion order: " + " -> ".join(route.get("expanded_order", [])))
    lines += ["Status: " + ("SUCCESS" if result["success"] else "FAILED"), result["reason"], "=" * 66]
    return "\n".join(lines)
