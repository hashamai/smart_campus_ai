"""Guided console interface with friendly task labels and field-level correction."""

import csv
import json
from pathlib import Path
import webbrowser

from ai.ann_module import get_model
from core.campus_data import (REQUEST_TYPES, ROLES, SERVICES, BOOKABLE_SERVICES,
                         TIME_SLOTS, LOCATIONS, FEATURE_NAMES, FEATURE_LIMITS)
from core.final_response import format_response
from core.input_preprocessing import number
from core.request_router import process_request
from ai.search_navigation import compare_algorithms
from ui.visualizer import write_dashboard

ROOT = Path(__file__).parent.parent
TASK_LABELS = ["Find a campus route", "Check eligibility or access", "Book a room or service", "Assess an urgent service request", "Full service: priority, access, booking and route"]


class CancelledRequest(Exception):
    """Signal the user's request to return to the main menu."""


def read_text(prompt, default=None):
    # Accept a short text field and allow cancellation from every input screen.
    # Reject empty and control-character input before advancing to the next field.
    while True:
        value = input(prompt + (f" [{default}]" if default is not None else "") + ": ").strip()
        if value.casefold() in ("back", "cancel", "q"):
            raise CancelledRequest()
        if not value and default is not None:
            return str(default)
        if value and len(value) <= 80 and all(ord(c) >= 32 for c in value):
            return value
        print("Please enter 1-80 readable characters, or type back to cancel.")


def choose(label, choices, labels=None):
    # Accept a displayed option number or its full name and retry invalid input.
    # Return canonical values while displaying friendly labels when supplied.
    print("\n" + label)
    for index, choice in enumerate(labels or choices, 1):
        print(f"  {index:2}. {choice}")
    while True:
        value = input("Your choice (or back): ").strip()
        if value.casefold() in ("back", "cancel", "q"):
            raise CancelledRequest()
        if value.isascii() and value.isdigit() and len(value) <= len(str(len(choices))) and 1 <= int(value) <= len(choices):
            return choices[int(value) - 1]
        for index, choice in enumerate(choices):
            if value.casefold() in (choice.casefold(), (labels or choices)[index].casefold()):
                return choice
        print(f"Choose a number from 1 to {len(choices)}, or type the option name.")


def ask_number(label, maximum, minimum=0, whole=False):
    # Re-ask just this numerical field if its value is malformed or out of range.
    # Use the same validation function as dictionary/CSV request preprocessing.
    while True:
        value = read_text(f"{label} ({minimum}-{maximum})")
        try:
            return number(value, label, maximum, minimum, whole)
        except ValueError as error:
            print(error)


def yes_no(label):
    # Accept explicit yes/no responses and explain that Enter means no.
    while True:
        value = read_text(label + " (yes/no)", "no").casefold()
        if value in ("yes", "y", "true"):
            return True
        if value in ("no", "n", "false"):
            return False
        print("Please enter yes or no.")


def collect_request():
    # Ask only fields relevant to the selected task, using understandable labels.
    # Most users choose a route objective rather than an algorithm name.
    print("\nNEW CAMPUS REQUEST | Type back at any point to return to the menu.")
    raw = {"name": read_text("Your full name"), "role": choose("Your role", ROLES)}
    raw["request_type"] = choose("What would you like to do?", REQUEST_TYPES, TASK_LABELS)
    kind = raw["request_type"]
    if kind != "Navigation_Only":
        services = BOOKABLE_SERVICES if kind in ("Booking_or_Scheduling", "Full_Service_Request") else SERVICES
        raw["service"] = choose("Choose a campus service", services)
        if raw["service"] in ("AI Lab", "Restricted Room", "Seminar"):
            raw["has_permission"] = yes_no("Do you have the required permission?")
        if raw["service"] == "AI Lab" and raw["role"] == "Student":
            raw["enrolled_in_ai"] = yes_no("Are you enrolled in AI?")
        if raw["service"] == "Course Enrollment":
            raw["prerequisite_completed"] = yes_no("Have you completed the prerequisite?")
    if kind in ("Booking_or_Scheduling", "Full_Service_Request"):
        raw["attendees"] = ask_number("Number of attendees", 500, 1, True)
        raw["time_slot"] = choose("Requested time for this session day", TIME_SLOTS + ["Any"])
    if kind in ("Urgent_Service_Request", "Full_Service_Request"):
        print("\nPriority information: 0 = none/low, 10 = extreme/high.")
        print("These values estimate priority; permission is checked separately.")
        for field, limit in zip(FEATURE_NAMES, FEATURE_LIMITS):
            label = "Approximate distance to the service in metres" if field == "distance" else field.replace("_", " ").capitalize()
            raw[field] = ask_number(label, limit)
    if kind in ("Navigation_Only", "Full_Service_Request"):
        raw["start"] = choose("Where are you starting?", LOCATIONS)
        if kind == "Navigation_Only":
            raw["destination"] = choose("Where do you want to go?", LOCATIONS)
        route = choose("Choose your route objective", ["cost", "steps", "ucs"],
                       ["Lowest walking cost (recommended)", "Fewest path segments", "Lowest cost without a heuristic (UCS demo)"])
        raw["route_mode"] = "Unweighted" if route == "steps" else "Weighted"
        raw["use_heuristic"] = route != "ucs"
    return raw


def record_result(result):
    # Retain actual response dictionaries as a local JSON-lines session log.
    # Failure to write a log must not affect an otherwise valid user result.
    try:
        output = ROOT / "outputs"
        output.mkdir(exist_ok=True)
        with (output / "session_results.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=True) + "\n")
    except OSError as error:
        print(f"Result log could not be saved: {error}")


def print_bookings(bookings):
    # Show real session bookings as a readable table, including owner and capacity.
    print("\nCURRENT BOOKINGS | One session day; bookings reset on exit.")
    if not bookings:
        print("No bookings yet. Choose Submit a request to make one.")
    for row in bookings:
        print(f"{row['time_slot']:15} | {row['room']:15} | {row['name']}")


def process_batch(path, bookings, model=None):
    # Read structured CSV requests and run each through the same validated router.
    # Ignore blank optional cells, but preserve missing required fields as errors.
    results = []
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            raw = {key: value for key, value in row.items() if key and value not in (None, "")}
            result = process_request(raw, bookings, model)
            results.append(result)
    return results


def learning_tools(bookings):
    # Expose algorithm evidence without complicating the normal request workflow.
    # Each demonstration is labelled and uses its own state where appropriate.
    action = choose("Learning and demonstration tools", ["Compare routes", "ANN evaluation", "Logic rules and proofs", "Exam timetable", "Process sample CSV"])
    if action == "Compare routes":
        start = choose("Starting point", LOCATIONS)
        end = choose("Destination", LOCATIONS)
        rows = compare_algorithms(start, end)
        print("\nAlgorithm | Steps | Weighted cost | Nodes expanded")
        for row in rows:
            print(f"{row['algorithm']:9} | {row['hops']:5} | {row['weighted_cost']:13} | {row['nodes_expanded']}")
        print("Visual results:", write_dashboard(bookings, rows[-1], comparisons=rows))
    elif action == "ANN evaluation":
        from model_evaluation import evaluate
        print("Loading or training both models; first use can take a few seconds...")
        metrics = evaluate()
        for split, row in metrics["splits"].items():
            print(f"{split:10} | {row['rows']} examples | Perceptron {row['perceptron_accuracy']:.1%} | MLP {row['mlp_accuracy']:.1%} | macro F1 {row['macro_f1']:.3f}")
        print(metrics["limitation"])
        print("Visual results:", write_dashboard(bookings, metrics=metrics))
    elif action == "Logic rules and proofs":
        from logic_engine import RULES, atom_text
        for rule, premises, conclusion in RULES:
            print(rule + ": " + " AND ".join(atom_text(p) for p in premises) + " => " + atom_text(conclusion))
        print("\nTo see a proof, submit an eligibility request. Its result shows facts and inference steps.")
    elif action == "Exam timetable":
        from exam_scheduler import solve_exam_schedule
        result = solve_exam_schedule()
        print("\nILLUSTRATIVE EXAM CSP | Separate from service bookings")
        for row in result["rows"]:
            print(f"{row['group']} | {row['students']:2} students | {row['time_slot']} | {row['room']}")
        print("MRV and forward checking:", result["statistics"])
    else:
        print("\nSAMPLE CSV DEMO | Uses separate bookings.")
        for result in process_batch(ROOT / "data/sample_requests.csv", [], get_model()):
            print(format_response(result))


def main():
    # Keep normal tasks simple while making evidence and learning tools accessible.
    # Handle cancelled forms and file/model failures without losing session state.
    print("\nSMART CAMPUS AI\nCampus routes, service access and room bookings")
    print("No account or installation needed. Type back to cancel a form.")
    bookings = []
    while True:
        try:
            action = choose("MAIN MENU", ["Submit a request", "Try the guided demonstrations", "View current bookings", "Open visual results", "Learning and demonstration tools", "Help", "Exit"])
            if action == "Exit":
                print("Goodbye! Session bookings have ended.")
                return
            if action == "Submit a request":
                raw = collect_request()
                if raw["request_type"] in ("Urgent_Service_Request", "Full_Service_Request"):
                    print("Preparing priority models; first use may take a few seconds...")
                result = process_request(raw, bookings)
                print(format_response(result))
                record_result(result)
                try:
                    write_dashboard(bookings, result.get("search"))
                    print("Choose Open visual results to view the map and room availability.")
                except OSError as error:
                    print(f"Visual results could not be saved: {error}")
            elif action == "Try the guided demonstrations":
                from demo import main as run_demo
                print("\nDEMONSTRATIONS | Separate example bookings; your bookings are unchanged.")
                run_demo()
            elif action == "View current bookings":
                print_bookings(bookings)
            elif action == "Open visual results":
                path = ROOT / "outputs/dashboard.html"
                if not path.exists():
                    path = write_dashboard(bookings)
                if not webbrowser.open(path.resolve().as_uri()):
                    print("Open this file in your browser:", path)
            elif action == "Learning and demonstration tools":
                learning_tools(bookings)
            else:
                print("\nSTART HERE: Submit a request, enter your name and role, then choose a task.")
                print("Only relevant questions appear. Wrong numbers are corrected one field at a time.")
                print("Back cancels a form. Ctrl+C exits. Bookings last for this run only.")
                print("Lowest walking cost selects A*. Fewest segments selects BFS.")
                print("Priority comes from trained networks. Logic rules decide access.")
                print("This is an educational decision-support system, not an emergency dispatch service.")
        except CancelledRequest:
            print("Returned to the main menu.")
        except (OSError, ValueError, ArithmeticError) as error:
            print(f"This action could not finish: {error}\nYou can choose another action.")
