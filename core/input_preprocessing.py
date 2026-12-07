"""Validate structured dictionaries and return a standard request."""

import math
from core.campus_data import (REQUEST_TYPES, ROLES, SERVICES, BOOKABLE_SERVICES,
                         TIME_SLOTS, LOCATIONS, FEATURE_NAMES, FEATURE_LIMITS)


def normalize_choice(value, choices, field):
    # Match a text choice without requiring exact capitalization or separators.
    # Return the canonical spelling, or raise an understandable validation error.
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required.")
    cleaned = value.strip().lower().replace("_", " ").replace("-", " ")
    cleaned = " ".join(cleaned.split())
    for choice in choices:
        if cleaned == choice.lower().replace("_", " ").replace("-", " "):
            return choice
    raise ValueError(f"Invalid {field}. Choose: {', '.join(choices)}.")


def number(value, field, maximum, minimum=0, whole=False):
    # Convert a finite number and enforce its range and optional integer format.
    # Booleans, infinity, NaN and missing values are not valid numerical inputs.
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a number.")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field} must be a number.") from None
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}.")
    if whole and not result.is_integer():
        raise ValueError(f"{field} must be a whole number.")
    return int(result) if whole else result


def boolean(value, field):
    # Accept explicit yes/no or true/false values; never trust a nonempty string.
    # Missing permission facts default to false in preprocess_request.
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.strip().lower() in ("yes", "y", "true"):
            return True
        if value.strip().lower() in ("no", "n", "false"):
            return False
    raise ValueError(f"{field} must be yes or no.")


def preprocess_request(raw):
    # Validate only fields relevant to the chosen pipeline and build one request.
    # Return errors as data so malformed input never reaches downstream modules.
    try:
        if not isinstance(raw, dict):
            raise ValueError("Request must be a dictionary of named fields.")
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
            raise ValueError("Name is required and must contain at most 80 characters.")
        if any(ord(character) < 32 for character in name):
            raise ValueError("Name must not contain control characters.")
        request = {"name": " ".join(name.split()),
                   "role": normalize_choice(raw.get("role"), ROLES, "role"),
                   "request_type": normalize_choice(raw.get("request_type"), REQUEST_TYPES, "request type")}
        kind = request["request_type"]
        if kind != "Navigation_Only":
            request["service"] = normalize_choice(raw.get("service"), SERVICES, "service")
            for flag in ("has_permission", "prerequisite_completed", "enrolled_in_ai"):
                request[flag] = boolean(raw.get(flag, False), flag)
        if kind in ("Booking_or_Scheduling", "Full_Service_Request"):
            if request["service"] not in BOOKABLE_SERVICES:
                raise ValueError("This service cannot be scheduled. Choose: " + ", ".join(BOOKABLE_SERVICES))
            request["attendees"] = number(raw.get("attendees"), "attendees", 500, 1, True)
            slot = raw.get("time_slot")
            request["time_slot"] = normalize_choice(slot, TIME_SLOTS + ["Any"], "time slot")
        if kind in ("Urgent_Service_Request", "Full_Service_Request"):
            request["features"] = []
            for field, limit in zip(FEATURE_NAMES, FEATURE_LIMITS):
                request[field] = number(raw.get(field), field, limit)
                request["features"].append(request[field] / limit)
        if kind in ("Navigation_Only", "Full_Service_Request"):
            request["start"] = normalize_choice(raw.get("start"), LOCATIONS, "starting location")
            if kind == "Navigation_Only":
                request["destination"] = normalize_choice(raw.get("destination"), LOCATIONS, "destination")
            request["route_mode"] = normalize_choice(raw.get("route_mode"),
                                                       ["Unweighted", "Weighted"], "route mode")
            request["use_heuristic"] = boolean(raw.get("use_heuristic", True), "use heuristic")
        return {"ok": True, "request": request, "errors": []}
    except (ValueError, TypeError, OverflowError) as error:
        return {"ok": False, "request": None, "errors": [str(error)]}
