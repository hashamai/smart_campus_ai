"""Exercise real Tk widgets and backend actions, not a separate mock interface."""

import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from core.campus_data import REQUEST_TYPES
from core.demo import demo_requests
from ui.gui import CampusApp


class DesktopTests(unittest.TestCase):
    def setUp(self):
        # Create real Tk controls without leaving test windows open on the desktop.
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = CampusApp(self.root, synchronous=True)
        self.root.update()

    def tearDown(self):
        # Close the test window and stop its scheduled polling callback.
        self.app.close()

    def request(self, raw):
        # Submit through the visible form's actual button and read its backend result.
        self.app.show_request(preset=raw)
        self.root.update()
        self.app.submit_button.invoke()
        self.root.update()
        self.assertFalse(self.app.busy)
        self.assertEqual(self.app.last_error, "")
        return self.app.last_result

    def test_all_five_requests_through_form(self):
        # Verify the exact canonical pipelines through actual GUI field submission.
        expected = [["Search"], ["Logic / KB"], ["Logic / KB", "CSP"], ["ANN", "Logic / KB"], ["ANN", "Logic / KB", "CSP", "Search"]]
        for raw, stages in zip(demo_requests()[:5], expected):
            with self.subTest(kind=raw["request_type"]):
                result = self.request(raw)
                self.assertTrue(result["success"])
                self.assertEqual(result["modules"][2:], stages)
                self.assertIn("Request completed", self.app.result_status.cget("text"))
                self.assertIn(raw["name"], self.app.summary_text.get("1.0", "end"))
        self.assertEqual(len(self.app.session.history), 5)
        self.assertEqual(len(self.app.session.bookings), 2)

    def test_dynamic_fields_and_services(self):
        # Navigation must hide service/ANN fields, and booking must limit resources.
        self.app.show_request(REQUEST_TYPES[0])
        self.assertNotIn("service", self.app.visible_fields)
        self.assertNotIn("urgency", self.app.visible_fields)
        self.app.form_vars["task"].set("Full service: priority, access, booking and route")
        self.app.refresh_fields()
        self.assertIn("attendees", self.app.visible_fields)
        self.assertIn("urgency", self.app.visible_fields)
        self.assertNotIn("destination", self.app.visible_fields)
        self.assertNotIn("Library", self.app.form_inputs["service"].cget("values"))

    def test_validation_preserves_input(self):
        # Missing names and malformed attendee counts show errors without clearing fields.
        raw = demo_requests()[2]
        raw["attendees"] = "not-a-number"
        result = self.request(raw)
        self.assertFalse(result["success"])
        self.assertIn("attendees", result["reason"])
        self.assertEqual(self.app.form_vars["attendees"].get(), "not-a-number")
        self.assertEqual(self.app.session.bookings, [])
        raw = demo_requests()[0]
        raw["name"] = ""
        self.assertFalse(self.request(raw)["success"])

    def test_critical_denial_stops_allocation(self):
        # Critical model output cannot turn an unauthorized full request into a booking.
        result = self.request(demo_requests()[5])
        self.assertFalse(result["success"])
        self.assertEqual(result["ann"]["priority"], "Critical")
        self.assertNotIn("CSP", result["modules"])
        self.assertNotIn("Search", result["modules"])
        self.assertEqual(self.app.session.bookings, [])

    def test_same_person_cross_service_conflict(self):
        # Preserve same-user conflict protection through two different GUI services.
        first = dict(demo_requests()[2], role="Instructor", name="Instructor", attendees=4)
        second = dict(first, service="Restricted Room")
        self.assertTrue(self.request(first)["success"])
        self.assertFalse(self.request(second)["success"])
        self.app.show_bookings()
        self.assertEqual(len(self.app.booking_table.get_children()), 1)

    def test_failed_route_does_not_save_booking(self):
        # A late navigation failure must be visible and leave no committed allocation.
        with patch("core.request_router.navigate", return_value={"success": False, "reason": "No route"}):
            result = self.request(demo_requests()[4])
        self.assertFalse(result["success"])
        self.assertEqual(self.app.session.bookings, [])
        self.assertIn("NOT SAVED", self.app.summary_text.get("1.0", "end"))

    def test_bfs_ucs_astar_request_options(self):
        # Each user-facing route objective selects its required algorithm.
        for index, algorithm in [(0, "A*"), (6, "BFS"), (7, "UCS")]:
            self.assertEqual(self.request(demo_requests()[index])["search"]["algorithm"], algorithm)

    def test_navigation_comparison_and_selection(self):
        # All three algorithm rows and selected path highlights are generated.
        self.app.show_navigation()
        self.root.update()
        self.app.compare_routes()
        self.assertEqual(len(self.app.comparison_table.get_children()), 3)
        self.assertEqual([r["algorithm"] for r in self.app.comparison_rows], ["BFS", "UCS", "A*"])
        self.app.comparison_table.selection_set("0")
        self.app.select_comparison()
        self.assertEqual(self.app.selected_route, self.app.comparison_rows[0]["path"])
        self.assertTrue(self.app.map_canvas.find_all())
        self.app.map_end.set("Main Gate")
        self.app.compare_routes()
        self.assertEqual([r["weighted_cost"] for r in self.app.comparison_rows], [0,0,0])

    def test_model_evaluation_widgets(self):
        # Metrics and both charts must come from measured model outputs.
        self.app.show_insights()
        self.root.update()
        self.app.evaluate_models()
        self.assertEqual(self.app.last_error, "")
        self.assertEqual(len(self.app.metric_table.get_children()), 3)
        self.assertTrue(self.app.loss_canvas.find_all())
        self.assertTrue(self.app.confusion_canvas.find_all())
        self.assertGreater(self.app.session.metrics["splits"]["test"]["mlp_accuracy"], 0.8)

    def test_rule_inspection_approval_and_denial(self):
        # Both proof outcomes are shown when the actual input facts change.
        self.app.show_rules()
        self.app.rule_table.selection_set("0")
        self.app.select_rule()
        self.assertIn("THEN", self.app.rule_output.get("1.0", "end"))
        self.app.check_rule_example()
        self.assertFalse(self.app.session.history[-1]["success"])
        self.app.rule_vars["has_permission"].set(True)
        self.app.rule_vars["enrolled_in_ai"].set(True)
        self.app.check_rule_example()
        self.assertTrue(self.app.session.history[-1]["success"])
        self.assertIn("Proof:", self.app.rule_output.get("1.0", "end"))

    def test_exam_planner(self):
        # The UI shows six assignments returned by the real solver.
        self.app.show_exam()
        self.app.generate_exam()
        self.assertEqual(self.app.last_error, "")
        self.assertTrue(self.app.exam_result["success"])
        self.assertEqual(len(self.app.exam_table.get_children()), 6)
        self.assertEqual(self.app.session.bookings, [])

    def test_all_nine_demos_and_load_form(self):
        # Demonstrations include two expected failures and keep real state separate.
        self.app.show_demos()
        self.app.run_demo_suite()
        self.assertEqual(len(self.app.displayed_demo_results), 9)
        self.assertEqual(sum(r["success"] for r in self.app.displayed_demo_results), 7)
        self.assertEqual(len(self.app.demo_table.get_children()), 9)
        self.assertEqual(self.app.session.bookings, [])
        self.assertEqual(self.app.session.history, [])
        self.app.demo_table.selection_set("4")
        self.app.select_demo()
        self.assertIn("Full_Service_Request", self.app.demo_output.get("1.0", "end"))
        self.app.load_selected_demo()
        self.assertEqual(self.app.page, "New request")
        self.assertEqual(self.app.current_kind(), "Full_Service_Request")

    def test_csv_sample_import(self):
        # The sample importer uses real session bookings and records each row result.
        self.app.show_demos()
        self.app.import_csv(Path(__file__).resolve().parent.parent / "data/sample_requests.csv")
        self.assertEqual(self.app.last_error, "")
        self.assertEqual(len(self.app.session.history), 9)
        self.assertEqual(len(self.app.session.bookings), 2)
        self.app.show_history()
        self.assertEqual(len(self.app.history_table.get_children()), 9)
        self.app.history_table.selection_set("0")
        self.app.select_history()
        self.assertIn("Navigation_Only", self.app.history_output.get("1.0", "end"))

    def test_csv_bad_row_and_missing_file(self):
        # Invalid CSV rows become results; a missing file becomes a visible action error.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.csv"
            path.write_text("name,role,request_type\n,Student,Navigation_Only\n", encoding="utf-8")
            self.app.show_demos()
            self.app.import_csv(path)
            self.assertFalse(self.app.displayed_demo_results[0]["success"])
            self.app.load_selected_demo()
            self.assertIn("no validated form", self.app.status.get())
            self.app.import_csv(Path(directory) / "missing.csv")
            self.assertTrue(self.app.last_error)
            self.assertFalse(self.app.busy)

    def test_file_dialog_cancellation(self):
        # Cancelling import/export leaves session state unchanged and raises no dialog loop.
        self.app.show_demos()
        with patch("ui.gui.filedialog.askopenfilename", return_value=""):
            self.app.import_csv()
        self.assertEqual(self.app.session.history, [])
        self.request(demo_requests()[0])
        with patch("ui.gui.filedialog.asksaveasfilename", return_value=""):
            self.app.export_history()
        self.assertEqual(len(self.app.session.history), 1)

    def test_history_exports_json_csv_text(self):
        # Verify each exported format contains the actual submitted request result.
        self.request(demo_requests()[0])
        with tempfile.TemporaryDirectory() as directory:
            for suffix in ["json", "csv", "txt"]:
                path = Path(directory) / ("history." + suffix)
                self.app.export_history(path)
                self.assertTrue(path.exists())
                self.assertIn("Demo Student", path.read_text(encoding="utf-8-sig"))
            rows = json.loads((Path(directory) / "history.json").read_text())
            self.assertEqual(rows[0]["search"]["algorithm"], "A*")
            self.app.export_history(Path(directory) / "missing" / "history.json")
            self.assertIn("Export failed", self.app.status.get())

    def test_reset_does_not_clear_bookings(self):
        # Reset only the request form; committed bookings and history remain.
        self.request(demo_requests()[2])
        self.app.reset_form()
        self.assertEqual(self.app.form_vars["name"].get(), "")
        self.assertEqual(len(self.app.session.bookings), 1)
        self.assertEqual(len(self.app.session.history), 1)

    def test_every_sidebar_destination(self):
        # Every navigation button must build a working page, including empty states.
        for name, button in self.app.nav_buttons.items():
            button.invoke()
            self.root.update()
            self.assertEqual(self.app.page, name)
        self.assertTrue(self.app.title.cget("text"))

    def test_model_failure_visible_and_recoverable(self):
        # A model failure must not crash the window or prevent later navigation.
        self.app.show_insights()
        with patch.object(self.app.session, "evaluate", side_effect=OSError("Model unavailable")):
            self.app.evaluate_models()
        self.assertIn("Model unavailable", self.app.status.get())
        self.assertFalse(self.app.busy)
        self.assertTrue(self.request(demo_requests()[0])["success"])

    def test_async_worker_keeps_event_loop_alive(self):
        # Exercise the production background runner and prove Tk callbacks still run.
        self.app.synchronous = False
        delivered, heartbeats = [], []
        self.root.after(5, lambda: heartbeats.append(True))
        self.app.run_job("Worker test", lambda: (time.sleep(0.12), 42)[1], delivered.append)
        deadline = time.monotonic() + 4
        while self.app.busy and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(delivered, [42])
        self.assertEqual(heartbeats, [True])
        self.assertFalse(self.app.busy)

    def test_laptop_layout_and_map_bounds(self):
        # Check actual widget geometry at the supported minimum laptop window size.
        self.root.geometry("1040x650+0+0")
        self.root.deiconify()
        self.app.show_request(preset=demo_requests()[0])
        self.root.update()
        self.app.submit_button.invoke()
        self.app.result_tabs.select(1)
        self.root.update()
        canvas = self.app.result_map
        self.assertGreater(canvas.winfo_width(), 250)
        for item in canvas.find_all():
            if canvas.type(item) == "text":
                x,y = canvas.coords(item)
                self.assertGreaterEqual(x, 0)
                self.assertLessEqual(x, canvas.winfo_width())
        for widget in [self.app.submit_button, self.app.nav_buttons["Guide"]]:
            self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(), self.root.winfo_rooty()+self.root.winfo_height())
        self.root.withdraw()


if __name__ == "__main__":
    unittest.main()
