"""Run all module and integration checks with python -m unittest discover -s tests -v."""

import math
import unittest
from unittest.mock import patch

from ai.ann_module import CLASSES, load_dataset, predict_priority, train_models
from core.campus_data import LOCATIONS, REQUEST_TYPES
from ai.csp_scheduler import schedule_request
from core.final_response import format_response
from core.input_preprocessing import preprocess_request
from ai.knowledge_base import check_eligibility
from ui.console_ui import choose
from core.request_router import process_request
from ai.search_navigation import (COORDINATES, EDGES, GRAPH, a_star, bfs,
                               heuristic_scale, navigate, ucs)


def sample(kind="Full_Service_Request", **changes):
    # Return a complete valid example; individual tests override relevant facts.
    # Extra fields are ignored when a pipeline does not need them.
    raw = dict(name="Demo Student", role="Student", request_type=kind,
               service="AI Lab", has_permission=True, enrolled_in_ai=True,
               prerequisite_completed=True, attendees=10, time_slot="09:00-10:00",
               urgency=9, severity=10, time_sensitivity=9, crowd_level=3, distance=500,
               start="Main Gate", destination="AI Lab", route_mode="Weighted",
               use_heuristic=True)
    raw.update(changes)
    return raw


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Train once for tests so every case uses the same learned model.
        # Keep training time separate from individual predictions.
        cls.model = train_models()

    def test_preprocessing_normalization(self):
        # Check names, role aliases and normalized numeric ANN features.
        result = preprocess_request(sample(role=" student ", name=" Demo  Student "))
        self.assertTrue(result["ok"])
        self.assertEqual(result["request"]["name"], "Demo Student")
        self.assertEqual(result["request"]["features"], [0.9, 1, 0.9, 0.3, 0.25])

    def test_invalid_inputs(self):
        # Reject malformed fields, nonfinite numbers and ambiguous permissions.
        cases = [dict(name=""), dict(role="Visitor"), dict(request_type="Other"),
                 dict(start="Roof"), dict(attendees=0), dict(attendees=1.5),
                 dict(urgency=-1), dict(severity="nan"), dict(distance="inf"),
                 dict(time_slot="midnight"), dict(has_permission="maybe"),
                 dict(urgency=True), dict(service="Unknown"), dict(name="A\nB")]
        for change in cases:
            with self.subTest(change=change):
                self.assertFalse(preprocess_request(sample(**change))["ok"])
        self.assertFalse(preprocess_request(None)["ok"])

    def test_minimal_navigation(self):
        # Unused service and ANN fields must not be required for navigation.
        raw = {key: sample()[key] for key in ["name", "role", "start", "destination", "route_mode"]}
        raw["request_type"] = "Navigation_Only"
        self.assertTrue(preprocess_request(raw)["ok"])

    def test_models_really_learn(self):
        # Learned weights must change and predictions must vary with the inputs.
        self.assertTrue(any(self.model["perceptron_weights"]))
        for value, expected in [(0.1, "Low"), (0.35, "Normal"), (0.65, "High"), (0.95, "Critical")]:
            result = predict_priority([value, value, value, 0.5, 0.5], self.model)
            self.assertEqual(result["priority"], expected)
            self.assertEqual(result["binary"], "Urgent" if value > 0.5 else "Non-urgent")
            self.assertAlmostEqual(sum(result["probabilities"].values()), 1)

    def test_ann_dataset_accuracy(self):
        # Assess learned fit on the teaching dataset, not real-world accuracy.
        features, labels = load_dataset()
        correct = sum(predict_priority(x, self.model)["priority"] == CLASSES[y] for x, y in zip(features, labels))
        self.assertGreaterEqual(correct / len(labels), 0.85)

    def test_ann_validation_and_failure(self):
        # Invalid features and a missing dataset must produce clear failures.
        for vector in [[], [0] * 4, [math.nan] * 5, [2] * 5]:
            with self.assertRaises(ValueError):
                predict_priority(vector, self.model)
        with self.assertRaises(OSError):
            train_models("missing-dataset.csv")
        with patch("core.request_router.predict_priority", side_effect=ValueError("training failure")):
            result = process_request(sample(), [], self.model)
            self.assertFalse(result["success"])
            self.assertNotIn("CSP", result["modules"])

    def test_knowledge_rules(self):
        # Test the role, permission, enrollment and prerequisite rule branches.
        cases = [(dict(service="Library"), True), (dict(has_permission=False), False),
                 (dict(enrolled_in_ai=False), False), (dict(role="Instructor"), True),
                 (dict(role="Staff"), False), (dict(service="Instructor Resource"), False),
                 (dict(service="Instructor Resource", role="Instructor"), True),
                 (dict(service="Restricted Room", has_permission=False), False),
                 (dict(service="Course Enrollment", prerequisite_completed=False), False),
                 (dict(service="Course Enrollment"), True),
                 (dict(service="Seminar", has_permission=False), False),
                 (dict(service="Seminar", role="Staff", has_permission=False), True)]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                request = preprocess_request(sample("Eligibility_Check", **changes))["request"]
                self.assertEqual(check_eligibility(request)["approved"], expected)

    def test_csp_capacity_and_gate(self):
        # Enforce approval and reject an attendee count above every lab capacity.
        request = preprocess_request(sample(attendees=26))["request"]
        self.assertFalse(schedule_request(request, [], {"approved": True})["success"])
        self.assertFalse(schedule_request(request, [], {"approved": False})["success"])

    def test_booking_conflicts(self):
        # Fill both labs at one slot and prevent a same-user simultaneous booking.
        bookings = []
        first = process_request(sample("Booking_or_Scheduling"), bookings, self.model)
        self.assertTrue(first["success"])
        self.assertFalse(process_request(sample("Booking_or_Scheduling"), bookings, self.model)["success"])
        second = process_request(sample("Booking_or_Scheduling", name="Second"), bookings, self.model)
        self.assertTrue(second["success"])
        self.assertNotEqual(first["csp"]["assignment"]["room"], second["csp"]["assignment"]["room"])
        self.assertFalse(process_request(sample("Booking_or_Scheduling", name="Third"), bookings, self.model)["success"])
        self.assertEqual(len(bookings), 2)
        self.assertTrue(process_request(sample("Booking_or_Scheduling", time_slot="Any"), bookings, self.model)["success"])

    def test_map_transcription(self):
        # Verify the map size, node identities and undirected printed costs.
        self.assertEqual(set(GRAPH), set(LOCATIONS))
        self.assertEqual(len(EDGES), 19)
        for start, end, cost in EDGES:
            self.assertEqual(GRAPH[start][end], cost)
            self.assertEqual(GRAPH[end][start], cost)
        self.assertNotIn("Library", GRAPH["Science Block"])

    def test_bfs_route(self):
        # BFS counts edges even when a longer-hop weighted path could be cheaper.
        self.assertEqual(bfs(GRAPH, "Main Gate", "AI Lab"), ["Main Gate", "Parking", "Science Block", "AI Lab"])
        graph = {"A": {"B": 10, "C": 1}, "C": {"B": 1}, "B": {}}
        self.assertEqual(bfs(graph, "A", "B"), ["A", "B"])
        self.assertEqual(ucs(graph, "A", "B"), (["A", "C", "B"], 2))

    def test_astar_matches_ucs_all_pairs(self):
        # Compare all 169 routes against UCS and validate every returned edge.
        for start in GRAPH:
            for end in GRAPH:
                path, cost = a_star(GRAPH, start, end)
                self.assertEqual(cost, ucs(GRAPH, start, end)[1])
                self.assertEqual(cost, sum(GRAPH[a][b] for a, b in zip(path, path[1:])))

    def test_heuristic_consistency(self):
        # Check h(u) <= edge_cost + h(v) for every edge and destination.
        scale = heuristic_scale(GRAPH, COORDINATES)
        self.assertGreater(scale, 0)
        for destination in GRAPH:
            for start, end, cost in EDGES:
                h_start = scale * math.dist(COORDINATES[start], COORDINATES[destination])
                h_end = scale * math.dist(COORDINATES[end], COORDINATES[destination])
                self.assertLessEqual(abs(h_start - h_end), cost + 1e-10)

    def test_search_failures_and_selection(self):
        # Handle unreachable/invalid endpoints and choose the required algorithm.
        for mode, use_h, expected in [("Unweighted", True, "BFS"), ("Weighted", True, "A*"), ("Weighted", False, "UCS")]:
            result = navigate("Main Gate", "AI Lab", mode, use_h)
            self.assertEqual(result["algorithm"], expected)
        self.assertFalse(navigate("Roof", "Library")["success"])
        self.assertFalse(navigate("Library", "AI Lab", graph={"Library": {}, "AI Lab": {}})["success"])
        self.assertEqual(navigate("Library", "Library")["cost"], 0)
        self.assertEqual(navigate("A", "B", graph={"A": {"B": 1}, "B": {}})["algorithm"], "UCS")

    def test_five_pipelines(self):
        # Verify the exact module sequence for each canonical request type.
        expected = [["Search"], ["Logic / KB"], ["Logic / KB", "CSP"],
                    ["ANN", "Logic / KB"], ["ANN", "Logic / KB", "CSP", "Search"]]
        for kind, stages in zip(REQUEST_TYPES, expected):
            with self.subTest(kind=kind):
                result = process_request(sample(kind), [], self.model)
                self.assertTrue(result["success"])
                self.assertEqual(result["modules"], ["Input & Preprocessing", "Request Router"] + stages)
                self.assertIn("SUCCESS", format_response(result))

    def test_rejection_stops_dependencies(self):
        # Even critical priority cannot bypass the knowledge-base gate.
        bookings = []
        with patch("core.request_router.schedule_request") as scheduler, patch("core.request_router.navigate") as search:
            result = process_request(sample(has_permission=False), bookings, self.model)
            self.assertFalse(result["success"])
            self.assertEqual(result["ann"]["priority"], "Critical")
            scheduler.assert_not_called()
            search.assert_not_called()
        self.assertEqual(bookings, [])

    def test_failed_route_rolls_back_booking(self):
        # Do not retain an assignment when dependent navigation fails.
        bookings = []
        with patch("core.request_router.navigate", return_value={"success": False, "reason": "No route"}):
            self.assertFalse(process_request(sample(), bookings, self.model)["success"])
        self.assertEqual(bookings, [])

    def test_invalid_request_final_response(self):
        # Render preprocessing errors without accessing missing request fields.
        result = process_request({}, [], self.model)
        self.assertFalse(result["success"])
        self.assertIn("FAILED", format_response(result))

    def test_console_menu_invalid_numbers(self):
        # Reject Unicode digit-like characters and excessively large integers.
        # Continue until a displayed valid choice is entered.
        with patch("builtins.input", side_effect=["", "²", "9" * 5000, "0", "2"]), patch("builtins.print"):
            self.assertEqual(choose("Menu", ["First", "Second"]), "Second")


if __name__ == "__main__":
    unittest.main()
