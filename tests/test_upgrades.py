"""Regression tests for inference, demonstrations, input recovery and visual evidence."""

import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from ai.ann_module import get_model, load_dataset
from core.campus_data import TIME_SLOTS
from ui.console_ui import CancelledRequest, ask_number, choose, process_batch
from ai.exam_scheduler import EXAM_ROOMS, GROUPS, compatible, solve_exam_schedule
from core.input_preprocessing import preprocess_request
from ai.knowledge_base import check_eligibility
from ai.logic_engine import backward_chain, forward_chain, request_facts, unify
from ai.model_evaluation import evaluate
from core.request_router import process_request
from ai.search_navigation import compare_algorithms
from ui.visualizer import campus_map, confusion_chart, loss_chart, schedule_chart


def booking(service="AI Lab"):
    # Build an authorized instructor booking for cross-service conflict tests.
    return dict(name="Demo Instructor", role="Instructor", request_type="Booking_or_Scheduling", service=service,
                has_permission=True, attendees=4, time_slot=TIME_SLOTS[0])


class UpgradeTests(unittest.TestCase):
    def test_same_person_cannot_book_two_services(self):
        # Preserve the protection missing from the comparison project's solver.
        bookings = []
        self.assertTrue(process_request(booking(), bookings)["success"])
        self.assertFalse(process_request(booking("Restricted Room"), bookings)["success"])
        self.assertEqual(len(bookings), 1)

    def test_inference_methods_agree(self):
        # Forward and backward inference must agree on every role/service/flag case.
        for role in ["Student", "Instructor", "Staff"]:
            for service in ["Library", "AI Lab", "Seminar", "Course Enrollment", "Restricted Room"]:
                for permission in [True, False]:
                    for enrolled in [True, False]:
                        raw = dict(booking(service), role=role, request_type="Eligibility_Check", has_permission=permission, enrolled_in_ai=enrolled)
                        req = preprocess_request(raw)["request"]
                        facts = request_facts(req)
                        goal = ("Authorized", req["name"], service)
                        known, _ = forward_chain(facts)
                        proof = backward_chain(goal, facts)
                        self.assertEqual(goal in known, proof is not None)
                        self.assertEqual(check_eligibility(req)["approved"], goal in known)

    def test_unification_repeated_variable(self):
        # Reject inconsistent repeated variables and keep compatible bindings.
        self.assertIsNone(unify(("Pair", "?x", "?x"), ("Pair", "A", "B")))
        self.assertEqual(unify(("Pair", "?x", "?x"), ("Pair", "A", "A")), {"?x": "A"})

    def test_input_recovers_and_cancel_works(self):
        # Correct only the invalid field and let users cancel forms cleanly.
        with patch("builtins.input", side_effect=["nan", "-1", "abc", "4"]), patch("builtins.print"):
            self.assertEqual(ask_number("People", 10, 1, True), 4)
        with patch("builtins.input", return_value="back"), patch("builtins.print"):
            with self.assertRaises(CancelledRequest):
                choose("Menu", ["A"])

    def test_exam_schedule_constraints(self):
        # Verify every capacity, clash, precedence and room/time pair in the solution.
        result = solve_exam_schedule()
        self.assertTrue(result["success"])
        assignment = result["assignment"]
        self.assertEqual(len(assignment), 6)
        self.assertEqual(len(set(assignment.values())), 6)
        self.assertLess(assignment["G4"][0], assignment["G3"][0])
        for group, value in assignment.items():
            self.assertGreaterEqual(EXAM_ROOMS[value[1]], GROUPS[group])
            for other, other_value in assignment.items():
                if group != other:
                    self.assertTrue(compatible(group, value, other, other_value))

    def test_disjoint_dataset_splits(self):
        # All classes appear and no feature vector is shared between any splits.
        sets = {}
        for split, count in [("train", 480), ("validation", 120), ("test", 200)]:
            x, y = load_dataset(split=split)
            self.assertEqual(len(x), count)
            self.assertEqual(set(y), {0, 1, 2, 3})
            sets[split] = set(map(tuple, x))
        self.assertFalse(sets["train"] & sets["test"])
        self.assertFalse(sets["train"] & sets["validation"])
        self.assertFalse(sets["test"] & sets["validation"])

    def test_evaluation_and_learning_history(self):
        # Verify actual learning and adequate held-out performance on the toy policy.
        model = get_model()
        metrics = evaluate(model)
        self.assertLess(model["history"][-1], model["history"][0])
        self.assertGreater(metrics["splits"]["test"]["mlp_accuracy"], 0.80)
        self.assertGreater(metrics["splits"]["test"]["macro_f1"], 0.80)
        self.assertEqual(sum(map(sum, metrics["splits"]["test"]["confusion_matrix"])), 200)

    def test_visuals_are_valid_svg(self):
        # Parse maps and charts as XML and verify user labels are escaped.
        for svg in [campus_map(["Main Gate", "Parking"]), loss_chart([1, 0.5]), confusion_chart([[1]*4 for _ in range(4)], ["A", "B", "C", "D"]), schedule_chart([])]:
            self.assertEqual(ElementTree.fromstring(svg).tag, "{http://www.w3.org/2000/svg}svg")
        self.assertIn("#d0473b", campus_map(["Main Gate", "Parking"]))

    def test_search_metrics_and_comparison(self):
        # Search comparison reports three genuine runs with correct cost semantics.
        rows = compare_algorithms("Main Gate", "AI Lab")
        self.assertEqual([r["algorithm"] for r in rows], ["BFS", "UCS", "A*"])
        for row in rows:
            self.assertEqual(row["nodes_expanded"], len(row["expanded_order"]))
            self.assertEqual(row["weighted_cost"], 6)

    def test_batch_rows_use_validation(self):
        # Treat missing values as input errors and keep processing the remaining rows.
        content = "name,role,request_type,start,destination,route_mode\nDemo,Student,Navigation_Only,Main Gate,AI Lab,Weighted\n,Student,Navigation_Only,Main Gate,AI Lab,Weighted\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "requests.csv"
            path.write_text(content, encoding="utf-8")
            results = process_batch(path, [])
        self.assertEqual([r["success"] for r in results], [True, False])


if __name__ == "__main__":
    unittest.main()
