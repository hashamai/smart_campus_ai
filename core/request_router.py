"""Connect the modules and stop immediately after any failed dependency."""

from ai.ann_module import get_model, predict_priority
from ai.csp_scheduler import schedule_request
from core.input_preprocessing import preprocess_request
from ai.knowledge_base import check_eligibility
from ai.search_navigation import navigate


def process_request(raw, bookings, model=None):
    # Validate input, execute the chosen pipeline, and collect a single result.
    # Commit a booking only after all dependent stages have succeeded.
    result = {"success": False, "modules": ["Input & Preprocessing"], "request": None}
    prepared = preprocess_request(raw)
    if not prepared["ok"]:
        result["reason"] = "; ".join(prepared["errors"])
        return result
    request = prepared["request"]
    result["request"] = request
    result["modules"].append("Request Router")
    kind = request["request_type"]
    if kind in ("Urgent_Service_Request", "Full_Service_Request"):
        result["modules"].append("ANN")
        try:
            result["ann"] = predict_priority(request["features"], model if model is not None else get_model())
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as error:
            result["reason"] = f"Priority model unavailable: {error}"
            return result
    if kind != "Navigation_Only":
        result["modules"].append("Logic / KB")
        result["logic"] = check_eligibility(request)
        if not result["logic"]["approved"]:
            result["reason"] = result["logic"]["reason"]
            return result
    if kind in ("Booking_or_Scheduling", "Full_Service_Request"):
        result["modules"].append("CSP")
        result["csp"] = schedule_request(request, bookings, result["logic"])
        if not result["csp"]["success"]:
            result["reason"] = result["csp"]["reason"]
            return result
    if kind in ("Navigation_Only", "Full_Service_Request"):
        result["modules"].append("Search")
        destination = request["destination"] if kind == "Navigation_Only" else result["csp"]["assignment"]["location"]
        result["search"] = navigate(request["start"], destination, request["route_mode"], request["use_heuristic"])
        if not result["search"]["success"]:
            result["reason"] = result["search"]["reason"]
            return result
    if "csp" in result:
        bookings.append(result["csp"]["assignment"].copy())
    result["success"] = True
    result["reason"] = "All required stages completed successfully."
    return result
