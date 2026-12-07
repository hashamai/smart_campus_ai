"""Print reproducible demonstrations without typing interactive menu choices."""

from ai.ann_module import get_model
from core.final_response import format_response
from core.request_router import process_request


def demo_requests():
    # Build examples covering all five pipelines, rejection and route algorithms.
    # Use different people and time slots to keep successful examples conflict-free.
    base = dict(name="Demo Student", role="Student", service="AI Lab",
                has_permission=True, enrolled_in_ai=True, attendees=10,
                time_slot="09:00-10:00", urgency=9, severity=9,
                time_sensitivity=10, crowd_level=3, distance=500,
                start="Main Gate", destination="AI Lab", route_mode="Weighted",
                use_heuristic=True)
    examples = []
    for kind in ["Navigation_Only", "Eligibility_Check", "Booking_or_Scheduling",
                 "Urgent_Service_Request", "Full_Service_Request"]:
        raw = dict(base, request_type=kind)
        if kind == "Full_Service_Request":
            raw["time_slot"] = "10:00-11:00"
        examples.append(raw)
    examples += [dict(base, request_type="Full_Service_Request", has_permission=False),
                 dict(base, request_type="Navigation_Only", route_mode="Unweighted"),
                 dict(base, request_type="Navigation_Only", use_heuristic=False),
                 dict(base, request_type="Booking_or_Scheduling")]
    return examples


def main():
    # Run actual module calls and print outputs suitable for local screenshots.
    # These examples share the session booking list to demonstrate a conflict.
    model = get_model()
    bookings = []
    for index, raw in enumerate(demo_requests(), 1):
        print(f"\nDEMONSTRATION {index}")
        print(format_response(process_request(raw, bookings, model), detailed=True))


if __name__ == "__main__":
    main()
