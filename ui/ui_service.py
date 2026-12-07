"""Shared desktop actions; all requests still pass through the original router."""

import csv
from datetime import datetime
import json
from pathlib import Path

from ai.ann_module import get_model
from core.demo import demo_requests
from core.final_response import format_response
from ai.model_evaluation import evaluate
from core.request_router import process_request


class CampusSession:
    """Hold one user's in-memory bookings and request results for this run."""

    def __init__(self):
        # Start a fresh session without loading old requests or reservations.
        self.bookings = []
        self.history = []
        self.demo_results = []
        self.metrics = None

    def remember(self, result):
        # Add a human-readable identifier and retain the actual router response.
        result["request_id"] = f"SC-{len(self.history)+1:03d}"
        result["time"] = datetime.now().strftime("%H:%M:%S")
        self.history.append(result)
        return result

    def submit(self, raw):
        # Process a normal form through the original validated five-stage router.
        return self.remember(process_request(raw, self.bookings))

    def run_demos(self):
        # Run nine examples against separate bookings, preserving real session state.
        model = get_model()
        demo_bookings = []
        self.demo_results = [process_request(raw, demo_bookings, model) for raw in demo_requests()]
        return self.demo_results

    def import_batch(self, path):
        # Process an explicitly chosen CSV using the same session and validation.
        with Path(path).open(newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        return [self.submit({key: value for key, value in row.items() if key and value not in (None, "")}) for row in rows]

    def evaluate(self):
        # Evaluate the actual trained networks once and reuse the measured results.
        if self.metrics is None:
            self.metrics = evaluate()
        return self.metrics

    def export_history(self, path):
        # Export actual results as JSON, readable text or a compact CSV table.
        path = Path(path)
        if path.suffix.lower() == ".json":
            path.write_text(json.dumps(self.history, indent=2), encoding="utf-8")
        elif path.suffix.lower() == ".txt":
            path.write_text("\n\n".join(format_response(r, detailed=True) for r in self.history), encoding="utf-8")
        elif path.suffix.lower() == ".csv":
            with path.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(["Request", "Name", "Type", "Status", "Priority", "Room", "Time slot", "Reason"])
                for result in self.history:
                    request = result.get("request") or {}
                    assignment = result.get("csp", {}).get("assignment", {}) if result.get("success") else {}
                    values = [result.get("request_id", ""), request.get("name", ""), request.get("request_type", ""),
                              "Success" if result["success"] else "Failed", result.get("ann", {}).get("priority", ""),
                              assignment.get("room", ""), assignment.get("time_slot", ""), result.get("reason", "")]
                    writer.writerow(["'" + str(v) if str(v).startswith(("=", "+", "-", "@")) else v for v in values])
        else:
            raise ValueError("Choose a .json, .csv or .txt file for export.")
        return path
