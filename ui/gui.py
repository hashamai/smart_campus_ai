"""Smart Campus AI desktop interface; launched by the root gui.py."""

import queue
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from core.campus_data import REQUEST_TYPES, ROLES, SERVICES, BOOKABLE_SERVICES, TIME_SLOTS, LOCATIONS, FEATURE_NAMES
from ui.console_ui import TASK_LABELS
from core.demo import demo_requests
from ai.exam_scheduler import solve_exam_schedule
from core.final_response import format_response
from ui.gui_widgets import (COLOURS as C, ScrollPanel, apply_theme, card, data_table,
                         draw_confusion, draw_loss, draw_map, label, set_text, text_view)
from ai.logic_engine import RULES, atom_text
from ai.search_navigation import compare_algorithms
from ui.ui_service import CampusSession

ROOT = Path(__file__).parent.parent
ROUTE_OPTIONS = ["Lowest walking cost (A*)", "Fewest path segments (BFS)", "Lowest cost without heuristic (UCS)"]


class CampusApp:
    """One desktop window; computation is delegated to existing project modules."""

    def __init__(self, root, synchronous=False):
        # Create an accessible desktop shell and fresh, independent session state.
        self.root, self.synchronous = root, synchronous
        self.session = CampusSession()
        self.last_result = None
        self.last_error = ""
        self.busy = False
        self.completions = queue.Queue()
        self.action_buttons = []
        self.page = ""
        self.root.title("Smart Campus AI")
        self.root.geometry(f"{min(1380, root.winfo_screenwidth()-40)}x{min(900, root.winfo_screenheight()-80)}")
        self.root.minsize(1040, 650)
        self.root.configure(bg=C["bg"])
        apply_theme(root)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.sidebar = tk.Frame(root, bg=C["navy"], width=210)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        brand = tk.Frame(self.sidebar, bg=C["navy"], padx=23, pady=27)
        brand.pack(fill="x")
        label(brand, "CAMPUS / AI", 19, "white", True, C["navy"]).pack(anchor="w")
        label(brand, "Your campus service desk", 9, "#91A6BF", bg=C["navy"]).pack(anchor="w", pady=(5, 15))
        self.nav_buttons = {}
        routes = [("Overview", self.show_overview), ("New request", self.show_request),
                  ("Bookings", self.show_bookings), ("Campus map", self.show_navigation),
                  ("AI insights", self.show_insights), ("Knowledge base", self.show_rules),
                  ("Exam planner", self.show_exam), ("Demos & batch", self.show_demos),
                  ("History", self.show_history), ("Guide", self.show_guide)]
        for index, (name, action) in enumerate(routes):
            button = tk.Button(self.sidebar, text=f"{index+1:02}   {name}", command=action,
                               bg=C["navy"], fg="#ACBDD0", activebackground="#203A50", activeforeground="white",
                               relief="flat", bd=0, anchor="w", padx=23, pady=12, font=("Segoe UI", 10), cursor="hand2")
            button.pack(fill="x", padx=9, pady=1)
            self.nav_buttons[name] = button
        footer = tk.Frame(self.sidebar, bg=C["navy"], padx=23, pady=20)
        footer.pack(side="bottom", fill="x")
        label(footer, "AL2002  /  Team project", 9, "#8CA4BF", bg=C["navy"]).pack(anchor="w")
        label(footer, "Python desktop edition", 9, "#68849E", bg=C["navy"]).pack(anchor="w", pady=4)
        self.main = tk.Frame(root, bg=C["bg"])
        self.main.pack(side="left", fill="both", expand=True)
        top = tk.Frame(self.main, bg="white", padx=26, pady=15)
        top.pack(fill="x")
        label(top, "SMART CAMPUS", 10, C["muted"], True).pack(side="left")
        label(top, "●  Local session", 10, C["teal"]).pack(side="right")
        self.heading_area = tk.Frame(self.main, bg=C["bg"], padx=26, pady=20)
        self.heading_area.pack(fill="x")
        self.title = label(self.heading_area, "", 24, bold=True, bg=C["bg"])
        self.title.pack(anchor="w")
        self.subtitle = label(self.heading_area, "", 10, C["muted"], bg=C["bg"])
        self.subtitle.pack(anchor="w", pady=(4, 0))
        self.content = tk.Frame(self.main, bg=C["bg"], padx=26, pady=0)
        self.content.pack(fill="both", expand=True)
        bottom = tk.Frame(self.main, bg=C["bg"], padx=26, pady=10)
        bottom.pack(fill="x")
        self.status = tk.StringVar(value="Ready. Bookings and history last for this run.")
        self.status_label = tk.Label(bottom, textvariable=self.status, bg=C["bg"], fg=C["muted"], anchor="w", font=("Segoe UI", 9))
        self.status_label.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(bottom, mode="indeterminate", length=120)
        self.progress.pack(side="right")
        self.poll_id = self.root.after(50, self.poll_jobs)
        self.show_overview()

    def open_page(self, name, title, subtitle):
        # Clear only the visible page; session bookings and results are retained.
        self.page = name
        for child in self.content.winfo_children():
            child.destroy()
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)
        self.title.configure(text=title)
        self.subtitle.configure(text=subtitle)
        for text, button in self.nav_buttons.items():
            button.configure(bg="#213B50" if text == name else C["navy"], fg="white" if text == name else "#ACBDD0")

    def button(self, parent, text, command, primary=False):
        # Register action buttons so long-running operations cannot overlap.
        button = ttk.Button(parent, text=text, command=command, style="Primary.TButton" if primary else "TButton")
        if self.busy:
            button.state(["disabled"])
        self.action_buttons.append(button)
        return button

    def set_busy(self, busy, message="Ready"):
        # Change action availability and the shared progress indicator.
        self.busy = busy
        self.status.set(message)
        self.status_label.configure(fg=C["muted"])
        self.action_buttons = [b for b in self.action_buttons if b.winfo_exists()]
        for button in self.action_buttons:
            button.state(["disabled"] if busy else ["!disabled"])
        self.progress.start(12) if busy else self.progress.stop()

    def run_job(self, description, work, done):
        # Run numerical work off the UI thread and update widgets only on Tk's thread.
        # Tests can run the identical action synchronously for deterministic checks.
        if self.busy:
            return
        self.set_busy(True, description)
        if self.synchronous:
            try:
                result = work()
            except Exception as error:
                self.finish_job(None, done, error)
            else:
                self.finish_job(result, done, None)
            return
        threading.Thread(target=self.worker, args=(work, done), daemon=True).start()

    def worker(self, work, done):
        # Put results or errors in a queue; never touch Tk widgets from this thread.
        try:
            self.completions.put((work(), done, None))
        except Exception as error:
            self.completions.put((None, done, error))

    def poll_jobs(self):
        # Deliver completed work while leaving normal window events responsive.
        try:
            while True:
                result, done, error = self.completions.get_nowait()
                self.finish_job(result, done, error)
        except queue.Empty:
            pass
        self.poll_id = self.root.after(50, self.poll_jobs)

    def finish_job(self, result, done, error):
        # Restore controls and show understandable errors without losing the form.
        self.set_busy(False, "Ready")
        if error is not None:
            self.last_error = str(error)
            self.status.set("Action could not finish: " + str(error))
            self.status_label.configure(fg=C["red"])
        else:
            self.last_error = ""
            done(result)

    def show_overview(self):
        # Show live session counts and shortcuts to the most common campus tasks.
        self.open_page("Overview", "Campus overview", "Plan a route, check access or reserve a campus resource.")
        pane = tk.Frame(self.content, bg=C["bg"])
        pane.pack(fill="both", expand=True)
        totals = tk.Frame(pane, bg=C["bg"])
        totals.pack(fill="x")
        total = len(self.session.history)
        success = sum(r["success"] for r in self.session.history)
        self.overview_values = (total, len(self.session.bookings), success)
        for index, (value, title, note) in enumerate([(total, "Requests processed", "This local session"), (len(self.session.bookings), "Active bookings", "Conflict checks included"), (success, "Successful requests", "Completed required stages")]):
            box = card(totals)
            box.pack(side="left", fill="x", expand=True, padx=(0 if index == 0 else 10, 0))
            label(box, title, 10, C["muted"]).pack(anchor="w")
            label(box, str(value).zfill(2), 28, bold=True).pack(anchor="w", pady=4)
            label(box, note, 9, C["muted"]).pack(anchor="w")
        actions = card(pane)
        actions.pack(fill="x", pady=16)
        label(actions, "What can we help you with?", 15, bold=True).pack(anchor="w")
        label(actions, "One request connects the AI modules it actually needs.", 10, C["muted"]).pack(anchor="w", pady=(4,12))
        row = tk.Frame(actions, bg="white")
        row.pack(fill="x")
        for name, kind in [("Find a route", REQUEST_TYPES[0]), ("Book a resource", REQUEST_TYPES[2]), ("Full service", REQUEST_TYPES[4])]:
            self.button(row, name, lambda k=kind: self.show_request(k), primary=name == "Find a route").pack(side="left", padx=(0,10))
        map_box = card(pane, 12)
        map_box.pack(fill="both", expand=True)
        label(map_box, "Your connected campus", 14, bold=True).pack(anchor="w", padx=6)
        canvas = tk.Canvas(map_box, bg="white", height=270, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        canvas.bind("<Configure>", lambda event: draw_map(canvas))
        label(map_box, "13 locations  ·  19 paths  ·  Costs shown on connections", 9, C["muted"]).pack(anchor="w", padx=6)

    def form_field(self, parent, key, title, values=None, check=False):
        # Add a labelled field in its own row so irrelevant questions can be hidden.
        row = tk.Frame(parent, bg="white")
        row.pack(fill="x", pady=(0, 12))
        if check:
            widget = ttk.Checkbutton(row, text=title, variable=self.form_vars[key])
            widget.pack(anchor="w")
        else:
            label(row, title, 9, C["muted"], True).pack(anchor="w", pady=(0,5))
            widget = ttk.Combobox(row, textvariable=self.form_vars[key], values=values, state="readonly") if values else ttk.Entry(row, textvariable=self.form_vars[key])
            widget.pack(fill="x")
        self.form_rows[key], self.form_inputs[key] = row, widget
        return widget

    def show_request(self, kind=None, preset=None):
        # Build a task-specific form alongside the result and route panes.
        self.open_page("New request", "New campus request", "Fill in your details. We will show only the questions your task needs.")
        columns = tk.PanedWindow(self.content, orient="horizontal", bg=C["bg"], sashwidth=14, bd=0, relief="flat")
        columns.pack(fill="both", expand=True)
        left = tk.Frame(columns, bg="white", highlightthickness=1, highlightbackground=C["border"])
        right = card(columns, 12)
        columns.add(left, minsize=325, width=375)
        columns.add(right, minsize=370)
        scroller = ScrollPanel(left)
        scroller.pack(fill="both", expand=True)
        fields = scroller.body
        self.form_rows, self.form_inputs = {}, {}
        defaults = dict(name="", role="Student", task=TASK_LABELS[REQUEST_TYPES.index(kind or REQUEST_TYPES[0])], service="AI Lab",
                        attendees="10", time_slot="Any", urgency="5", severity="5", time_sensitivity="5", crowd_level="2", distance="500",
                        start="Main Gate", destination="AI Lab", objective=ROUTE_OPTIONS[0])
        self.form_vars = {key: tk.StringVar(value=value) for key, value in defaults.items()}
        for key in ["has_permission", "enrolled_in_ai", "prerequisite_completed"]:
            self.form_vars[key] = tk.BooleanVar(value=False)
        self.form_field(fields, "task", "I would like to", TASK_LABELS).bind("<<ComboboxSelected>>", self.refresh_fields)
        self.form_field(fields, "name", "Full name")
        self.form_field(fields, "role", "Campus role", ROLES).bind("<<ComboboxSelected>>", self.refresh_fields)
        self.form_field(fields, "service", "Campus service", SERVICES).bind("<<ComboboxSelected>>", self.refresh_fields)
        self.form_field(fields, "has_permission", "I have the required permission", check=True)
        self.form_field(fields, "enrolled_in_ai", "I am enrolled in AI", check=True)
        self.form_field(fields, "prerequisite_completed", "I completed the prerequisite", check=True)
        self.form_field(fields, "attendees", "Number of attendees (1–500)")
        self.form_field(fields, "time_slot", "Requested slot", TIME_SLOTS + ["Any"])
        for field in FEATURE_NAMES:
            self.form_field(fields, field, "Approximate distance in metres (0–2000)" if field == "distance" else field.replace("_", " ").capitalize() + " (0–10)")
        self.form_field(fields, "start", "Starting location", LOCATIONS)
        self.form_field(fields, "destination", "Destination", LOCATIONS)
        self.form_field(fields, "objective", "Route objective", ROUTE_OPTIONS)
        controls = tk.Frame(left, bg="white", padx=18, pady=12)
        controls.pack(fill="x")
        self.submit_button = self.button(controls, "Submit request  →", self.submit_form, True)
        self.submit_button.pack(side="left", fill="x", expand=True)
        self.button(controls, "Reset", self.reset_form).pack(side="left", padx=(8,0))
        self.result_status = label(right, "Ready when you are", 16, bold=True)
        self.result_status.pack(anchor="w", padx=6, pady=6)
        self.result_note = label(right, "Your result, reasoning and route will appear here.", 10, C["muted"], wraplength=530)
        self.result_note.pack(anchor="w", padx=6, pady=(0,12))
        self.result_tabs = ttk.Notebook(right)
        self.result_tabs.pack(fill="both", expand=True)
        summary = tk.Frame(self.result_tabs, bg="white")
        map_panel = tk.Frame(self.result_tabs, bg="white")
        trace = tk.Frame(self.result_tabs, bg="white")
        self.result_tabs.add(summary, text="Result")
        self.result_tabs.add(map_panel, text="Campus route", state="disabled")
        self.result_tabs.add(trace, text="Reasoning & trace")
        self.summary_text = text_view(summary)
        set_text(self.summary_text, "Choose a task and submit your request.\n\nPriority estimates never replace permission checks. A booking is committed only after every required stage succeeds.")
        self.result_map = tk.Canvas(map_panel, bg="white", highlightthickness=0)
        self.result_map.pack(fill="both", expand=True)
        self.result_map.bind("<Configure>", self.redraw_result_map)
        self.trace_text = text_view(trace)
        self.refresh_fields()
        if preset:
            self.fill_form(preset)
        self.form_inputs["name"].focus_set()

    def current_kind(self):
        # Translate the friendly task label back to the required canonical type.
        return REQUEST_TYPES[TASK_LABELS.index(self.form_vars["task"].get())]

    def refresh_fields(self, event=None):
        # Hide fields that are not relevant and restrict bookable service choices.
        kind = self.current_kind()
        service = self.form_vars["service"].get()
        booking = kind in (REQUEST_TYPES[2], REQUEST_TYPES[4])
        options = BOOKABLE_SERVICES if booking else SERVICES
        self.form_inputs["service"].configure(values=options)
        if service not in options:
            self.form_vars["service"].set(options[0])
            service = options[0]
        shown = {"task", "name", "role"}
        if kind != REQUEST_TYPES[0]:
            shown.add("service")
            if service in ("AI Lab", "Restricted Room", "Seminar"):
                shown.add("has_permission")
            if service == "AI Lab" and self.form_vars["role"].get() == "Student":
                shown.add("enrolled_in_ai")
            if service == "Course Enrollment":
                shown.add("prerequisite_completed")
        if booking:
            shown.update(["attendees", "time_slot"])
        if kind in (REQUEST_TYPES[3], REQUEST_TYPES[4]):
            shown.update(FEATURE_NAMES)
        if kind in (REQUEST_TYPES[0], REQUEST_TYPES[4]):
            shown.update(["start", "objective"])
            if kind == REQUEST_TYPES[0]:
                shown.add("destination")
        for key, row in self.form_rows.items():
            row.pack_forget()
        for key, row in self.form_rows.items():
            if key in shown:
                row.pack(fill="x", pady=(0,12))
        self.visible_fields = shown

    def fill_form(self, raw):
        # Load a sample into the actual fields without submitting or booking it.
        self.form_vars["task"].set(TASK_LABELS[REQUEST_TYPES.index(raw.get("request_type", REQUEST_TYPES[0]))])
        for key, value in raw.items():
            if key in self.form_vars and key != "task":
                self.form_vars[key].set(value)
        route = 1 if raw.get("route_mode") == "Unweighted" else 2 if raw.get("use_heuristic") is False else 0
        self.form_vars["objective"].set(ROUTE_OPTIONS[route])
        self.refresh_fields()

    def reset_form(self):
        # Clear the form without changing committed bookings or request history.
        self.show_request()
        self.status.set("Form reset. Your session bookings are unchanged.")

    def submit_form(self):
        # Capture form values and send them through the existing validated router.
        raw = {key: var.get() for key, var in self.form_vars.items() if key not in ("task", "objective")}
        raw["request_type"] = self.current_kind()
        objective = self.form_vars["objective"].get()
        raw["route_mode"] = "Unweighted" if objective == ROUTE_OPTIONS[1] else "Weighted"
        raw["use_heuristic"] = objective != ROUTE_OPTIONS[2]
        self.run_job("Processing request… first-time model training can take a few seconds.", lambda: self.session.submit(raw), self.accept_request)

    def accept_request(self, result):
        # Show a completed request without discarding the user's entered values.
        self.last_result = result
        if self.page == "New request":
            self.display_result(result)
        elif self.page == "Overview":
            self.show_overview()
        self.status.set(f"{result.get('request_id', 'Request')}: " + ("completed successfully" if result["success"] else result["reason"]))

    def display_result(self, result):
        # Present genuine backend outputs, with detailed traces available separately.
        self.last_result = result
        self.result_status.configure(text="Request completed" if result["success"] else "Request could not be completed", fg=C["teal"] if result["success"] else C["red"])
        self.result_note.configure(text=result.get("reason", ""))
        lines = []
        request = result.get("request") or {}
        lines += [f"{request.get('name', 'Input validation')}  •  {request.get('role', '')}", request.get("request_type", "").replace("_", " "), ""]
        if "ann" in result:
            ann = result["ann"]
            lines += ["PRIORITY", ann["priority"] + "  |  Binary baseline: " + ann["binary"], "  ·  ".join(f"{k} {v:.1%}" for k,v in ann["probabilities"].items()), ""]
        if "logic" in result:
            lines += ["ACCESS", result["logic"]["decision"], result["logic"]["reason"], ""]
        if result.get("csp", {}).get("success"):
            assignment = result["csp"]["assignment"]
            lines += ["BOOKING" if result["success"] else "PROVISIONAL ALLOCATION — NOT SAVED", assignment["room"] + "  •  " + assignment["time_slot"], ""]
        route = result.get("search")
        if route and route.get("success"):
            lines += ["ROUTE", " → ".join(route["path"]), f"{route['algorithm']}  ·  {route['hops']} segments  ·  {route['weighted_cost']} cost units  ·  {route['nodes_expanded']} nodes expanded", ""]
        lines += ["MODULES EXECUTED", " → ".join(result["modules"]), "", result["reason"]]
        set_text(self.summary_text, "\n".join(lines))
        set_text(self.trace_text, format_response(result, detailed=True))
        self.result_tabs.tab(1, state="normal" if route and route.get("success") else "disabled")
        self.result_tabs.select(0)
        self.redraw_result_map()

    def redraw_result_map(self, event=None):
        # Redraw only the computed path when the result map changes size.
        if self.page == "New request" and self.result_map.winfo_exists():
            draw_map(self.result_map, (self.last_result or {}).get("search", {}).get("path", []))

    def show_bookings(self):
        # Display committed bookings and capacity; failed allocations never appear.
        self.open_page("Bookings", "Resource bookings", "Committed reservations for this session day. Bookings reset when the app closes.")
        box = card(self.content)
        box.pack(fill="both", expand=True)
        label(box, f"{len(self.session.bookings)} active reservations", 16, bold=True).pack(anchor="w", pady=(0,14))
        self.booking_table = data_table(box, ["Time slot", "Resource", "Requester", "Location"], [160,160,190,150])
        for index, row in enumerate(self.session.bookings):
            self.booking_table.insert("", "end", iid=str(index), values=[row["time_slot"],row["room"],row["name"],row["location"]])
        if not self.session.bookings:
            label(box, "No bookings yet. Start with New request → Book a room or service.", 10, C["muted"]).pack(anchor="w", pady=14)

    def show_navigation(self):
        # Offer explicit comparisons while keeping normal requests single-algorithm.
        self.open_page("Campus map", "Explore the campus", "Compare BFS, UCS and A* on the same route. Select a row to highlight its path.")
        box = card(self.content, 16)
        box.pack(fill="both", expand=True)
        controls = tk.Frame(box, bg="white")
        controls.pack(fill="x", pady=(0,12))
        self.map_start, self.map_end = tk.StringVar(value="Main Gate"), tk.StringVar(value="AI Lab")
        for title, var in [("From", self.map_start), ("To", self.map_end)]:
            label(controls, title, 10, C["muted"]).pack(side="left", padx=(0,6))
            ttk.Combobox(controls, textvariable=var, values=LOCATIONS, state="readonly", width=17).pack(side="left", padx=(0,16))
        self.button(controls, "Compare routes", self.compare_routes, True).pack(side="left")
        self.map_canvas = tk.Canvas(box, bg="white", highlightthickness=0, height=300)
        self.map_canvas.pack(fill="both", expand=True)
        self.map_canvas.bind("<Configure>", self.redraw_comparison)
        self.comparison_rows = []
        self.selected_route = []
        table_box = tk.Frame(box, bg="white", height=160)
        table_box.pack(fill="x")
        table_box.pack_propagate(False)
        self.comparison_table = data_table(table_box, ["Algorithm", "Segments", "Weighted cost", "Expanded nodes"], [150]*4)
        self.comparison_table.bind("<<TreeviewSelect>>", self.select_comparison)
        label(box, "BFS minimizes segments. UCS and A* minimize cost. Crossings are not additional locations.", 9, C["muted"]).pack(anchor="w", pady=(9,0))

    def compare_routes(self):
        # Compute three real routes and update the comparison table and map.
        self.comparison_rows = compare_algorithms(self.map_start.get(), self.map_end.get())
        self.comparison_table.delete(*self.comparison_table.get_children())
        for index, row in enumerate(self.comparison_rows):
            self.comparison_table.insert("", "end", iid=str(index), values=[row["algorithm"],row["hops"],row["weighted_cost"],row["nodes_expanded"]])
        self.comparison_table.selection_set("2")
        self.select_comparison()
        self.status.set("Three algorithms compared. Select any result to see its path.")

    def select_comparison(self, event=None):
        # Highlight exactly the path belonging to the selected algorithm row.
        selected = self.comparison_table.selection()
        if selected:
            self.selected_route = self.comparison_rows[int(selected[0])]["path"]
            draw_map(self.map_canvas, self.selected_route)

    def redraw_comparison(self, event=None):
        # Keep the map readable when the window is resized.
        if self.page == "Campus map":
            draw_map(self.map_canvas, self.selected_route)

    def show_insights(self):
        # Present measured model performance rather than a prerecorded headline score.
        self.open_page("AI insights", "Priority model insights", "Understand the trained networks, their evaluation and their limits.")
        box = card(self.content)
        box.pack(fill="both", expand=True)
        top = tk.Frame(box, bg="white")
        top.pack(fill="x")
        self.button(top, "Evaluate trained models", self.evaluate_models, True).pack(side="left")
        label(top, "  Perceptron + MLP  ·  5 → 10 → 4", 11, C["muted"]).pack(side="left", padx=12)
        self.model_summary = label(box, "Load the measured train, validation and test results.", 10, C["muted"])
        self.model_summary.pack(anchor="w", pady=14)
        table_frame = tk.Frame(box, bg="white", height=156)
        table_frame.pack(fill="x")
        table_frame.pack_propagate(False)
        self.metric_table = data_table(table_frame, ["Split", "Examples", "Perceptron", "MLP", "Macro F1"], [130]*5)
        charts = tk.Frame(box, bg="white")
        charts.pack(fill="both", expand=True, pady=(14,8))
        left = tk.Frame(charts, bg="white")
        right = tk.Frame(charts, bg="white")
        left.pack(side="left", fill="both", expand=True)
        right.pack(side="left", fill="both", expand=True)
        label(left, "Training loss", 11, bold=True).pack(anchor="w")
        self.loss_canvas = tk.Canvas(left, bg="white", height=210, highlightthickness=0)
        self.loss_canvas.pack(fill="both", expand=True)
        label(right, "Test confusion matrix", 11, bold=True).pack(anchor="w")
        self.confusion_canvas = tk.Canvas(right, bg="white", height=210, highlightthickness=0)
        self.confusion_canvas.pack(fill="both", expand=True)
        self.loss_canvas.bind("<Configure>", self.draw_model_charts)
        self.confusion_canvas.bind("<Configure>", self.draw_model_charts)
        label(box, "Synthetic teaching data only. Model outputs are not calibrated confidence and never grant access.", 9, C["muted"], wraplength=800).pack(anchor="w")
        if self.session.metrics:
            self.display_metrics(self.session.metrics)

    def evaluate_models(self):
        # Run the existing held-out evaluation without fitting on test rows.
        self.run_job("Evaluating the trained models…", self.session.evaluate, self.display_metrics)

    def display_metrics(self, metrics):
        # Fill the metric table and graph canvases from the actual evaluation object.
        if self.page != "AI insights":
            return
        self.metric_table.delete(*self.metric_table.get_children())
        for name, row in metrics["splits"].items():
            self.metric_table.insert("", "end", iid=name, values=[name.capitalize(),row["rows"],f"{row['perceptron_accuracy']:.1%}",f"{row['mlp_accuracy']:.1%}",f"{row['macro_f1']:.3f}"])
        self.model_summary.configure(text=f"800 synthetic examples  ·  {metrics['epochs']} epochs  ·  Fixed train / validation / test splits")
        self.draw_model_charts()
        self.status.set("Evaluation complete. All three splits are shown.")

    def draw_model_charts(self, event=None):
        # Redraw actual loss and held-out confusion counts at the current size.
        if self.page == "AI insights" and self.session.metrics:
            metrics = self.session.metrics
            draw_loss(self.loss_canvas, metrics["loss_history"])
            draw_confusion(self.confusion_canvas, metrics["splits"]["test"]["confusion_matrix"], metrics["classes"])

    def show_rules(self):
        # Let users inspect Horn rules and run a concrete authorization proof.
        self.open_page("Knowledge base", "Understand an access decision", "Inspect the rules, then check which facts prove or reject an example.")
        box = card(self.content)
        box.pack(fill="both", expand=True)
        controls = tk.Frame(box, bg="white")
        controls.pack(fill="x", pady=(0,10))
        self.rule_vars = {"role": tk.StringVar(value="Student"), "service": tk.StringVar(value="AI Lab"),
                          "has_permission": tk.BooleanVar(value=False), "enrolled_in_ai": tk.BooleanVar(value=False), "prerequisite_completed": tk.BooleanVar(value=False)}
        for key, options in [("role", ROLES), ("service", SERVICES)]:
            ttk.Combobox(controls, textvariable=self.rule_vars[key], values=options, state="readonly", width=20).pack(side="left", padx=(0,12))
        self.button(controls, "Check example access", self.check_rule_example, True).pack(side="left")
        checks = tk.Frame(box, bg="white")
        checks.pack(fill="x", pady=(0,12))
        for key, title in [("has_permission", "Permission"), ("enrolled_in_ai", "Enrolled in AI"), ("prerequisite_completed", "Prerequisite completed")]:
            ttk.Checkbutton(checks, text=title, variable=self.rule_vars[key]).pack(side="left", padx=(0,14))
        split = tk.PanedWindow(box, orient="horizontal", bg="white", sashwidth=12, bd=0)
        split.pack(fill="both", expand=True)
        rules = tk.Frame(split, bg="white")
        detail = tk.Frame(split, bg="white")
        split.add(rules, minsize=260, width=330)
        split.add(detail, minsize=300)
        self.rule_table = data_table(rules, ["Rule", "Conclusion"], [150,220])
        for index, (name, premises, conclusion) in enumerate(RULES):
            self.rule_table.insert("", "end", iid=str(index), values=[name, atom_text(conclusion)])
        self.rule_table.bind("<<TreeviewSelect>>", self.select_rule)
        self.rule_output = text_view(detail)
        set_text(self.rule_output, "Select a rule to read its premises and conclusion.\n\nFor an AI Lab example, a student needs permission and AI enrollment. Check those facts and run the example to inspect its proof.\n\nExample checks are stored in session history.")

    def select_rule(self, event=None):
        # Show the exact selected rule without changing facts or authorizations.
        selected = self.rule_table.selection()
        if selected:
            name, premises, conclusion = RULES[int(selected[0])]
            set_text(self.rule_output, name + "\n\nIF\n" + "\nAND\n".join(atom_text(p) for p in premises) + "\n\nTHEN\n" + atom_text(conclusion))

    def check_rule_example(self):
        # Send the example through the real eligibility pipeline and retain its result.
        raw = {key: var.get() for key,var in self.rule_vars.items()}
        raw.update(name="Logic example", request_type="Eligibility_Check")
        self.run_job("Proving access from the selected facts…", lambda: self.session.submit(raw), self.display_rule_result)

    def display_rule_result(self, result):
        # Display the complete proof or rejection returned by the knowledge base.
        if self.page == "Knowledge base":
            set_text(self.rule_output, format_response(result, detailed=True))
        self.status.set("Access example: " + result.get("logic", {}).get("decision", "Input error"))

    def show_exam(self):
        # Keep the illustrative exam exercise separate from live service bookings.
        self.open_page("Exam planner", "Build a conflict-free timetable", "Illustrative six-group CSP: capacity, clashes, unique room slots and G4 before G3.")
        box = card(self.content)
        box.pack(fill="both", expand=True)
        top = tk.Frame(box, bg="white")
        top.pack(fill="x", pady=(0,16))
        self.button(top, "Generate timetable", self.generate_exam, True).pack(side="left")
        self.exam_note = label(top, "  MRV + forward checking", 10, C["muted"])
        self.exam_note.pack(side="left", padx=12)
        self.exam_table = data_table(box, ["Group", "Students", "Time slot", "Room"], [110,110,190,220])
        label(box, "This learning example uses separate resources and does not reserve your service-booking rooms.", 9, C["muted"], wraplength=800).pack(anchor="w", pady=(12,0))
        self.exam_result = None

    def generate_exam(self):
        # Invoke the actual timetable solver rather than using a fixed schedule.
        self.run_job("Solving the six-group CSP…", solve_exam_schedule, self.display_exam)

    def display_exam(self, result):
        # Show all assignments and measured solver work, or an explicit failure.
        self.exam_result = result
        if self.page != "Exam planner":
            return
        self.exam_table.delete(*self.exam_table.get_children())
        for row in result["rows"]:
            self.exam_table.insert("", "end", values=[row["group"],row["students"],row["time_slot"],row["room"]])
        stats = result["statistics"]
        self.exam_note.configure(text=f"  {stats['choices_tried']} choices  ·  {stats['values_pruned']} values pruned  ·  {stats['backtracks']} backtracks")
        self.status.set("Six valid assignments found." if result["success"] else "No valid timetable exists.")

    def show_demos(self):
        # Offer all demonstrations and CSV import through visible, repeatable actions.
        self.open_page("Demos & batch", "See every pipeline in action", "Demos use separate bookings. CSV imports commit successful bookings to your session.")
        box = card(self.content)
        box.pack(fill="both", expand=True)
        controls = tk.Frame(box, bg="white")
        controls.pack(fill="x", pady=(0,14))
        self.button(controls, "Run 9 demonstrations", self.run_demo_suite, True).pack(side="left", padx=(0,8))
        self.button(controls, "Import CSV…", self.import_csv).pack(side="left", padx=(0,8))
        self.button(controls, "Use sample CSV", lambda: self.import_csv(ROOT / "data/sample_requests.csv")).pack(side="left", padx=(0,8))
        self.button(controls, "Load selected in form", self.load_selected_demo).pack(side="right")
        table_frame = tk.Frame(box, bg="white", height=180)
        table_frame.pack(fill="x")
        table_frame.pack_propagate(False)
        self.demo_table = data_table(table_frame, ["No.", "Request type", "Outcome", "Priority"], [70,330,130,110])
        self.demo_table.bind("<<TreeviewSelect>>", self.select_demo)
        self.demo_output = text_view(box, 9)
        set_text(self.demo_output, "Run the demonstrations to see all five request types, rejected authorization, BFS, UCS and a booking conflict.\n\nSelect a result to read its reasoning. Load selected in form lets you change its inputs yourself.")
        self.displayed_demo_results = []
        self.demo_mode = "demo"

    def run_demo_suite(self):
        # Run the current nine examples without polluting live bookings or history.
        self.demo_mode = "demo"
        self.run_job("Running all nine demonstrations…", self.session.run_demos, self.display_demos)

    def import_csv(self, path=None):
        # Import a chosen CSV file; cancellation causes no requests or state changes.
        if path is None:
            path = filedialog.askopenfilename(parent=self.root, title="Choose structured requests", initialdir=ROOT / "data", filetypes=[("CSV requests", "*.csv")])
        if not path:
            return
        self.demo_mode = "batch"
        self.run_job("Validating and processing CSV rows…", lambda: self.session.import_batch(path), self.display_demos)

    def display_demos(self, results):
        # Populate the visible list with actual row outcomes, including expected failures.
        self.displayed_demo_results = results
        if self.page != "Demos & batch":
            return
        self.demo_table.delete(*self.demo_table.get_children())
        for index, result in enumerate(results):
            request = result.get("request") or {}
            self.demo_table.insert("", "end", iid=str(index), values=[index+1,request.get("request_type", "Invalid input"),"Success" if result["success"] else "Failed",result.get("ann", {}).get("priority", "—")])
        if results:
            self.demo_table.selection_set("0")
            self.select_demo()
        self.status.set(f"{len(results)} results: {sum(r['success'] for r in results)} successful; {sum(not r['success'] for r in results)} rejected or failed.")

    def select_demo(self, event=None):
        # Inspect the selected demonstration or imported result without rerunning it.
        selected = self.demo_table.selection()
        if selected:
            set_text(self.demo_output, format_response(self.displayed_demo_results[int(selected[0])], detailed=True))

    def load_selected_demo(self):
        # Prefill the main request form; a new booking occurs only after submission.
        selected = self.demo_table.selection()
        if not selected:
            self.status.set("Select a completed example first.")
            return
        index = int(selected[0])
        raw = demo_requests()[index] if self.demo_mode == "demo" else self.displayed_demo_results[index].get("request")
        if not raw:
            self.status.set("An invalid CSV row has no validated form to load.")
            return
        self.show_request(preset=raw)
        self.status.set("Example loaded. Review its values before submitting to your session.")

    def show_history(self):
        # Show session requests and keep exports separate from application actions.
        self.open_page("History", "Request history", "Inspect your session results or export a copy for your records.")
        box = card(self.content)
        box.pack(fill="both", expand=True)
        top = tk.Frame(box, bg="white")
        top.pack(fill="x", pady=(0,12))
        label(top, f"{len(self.session.history)} requests in this session", 14, bold=True).pack(side="left")
        self.button(top, "Export history…", self.export_history).pack(side="right")
        table_frame = tk.Frame(box, bg="white", height=190)
        table_frame.pack(fill="x")
        table_frame.pack_propagate(False)
        self.history_table = data_table(table_frame, ["Request", "Time", "Requester", "Type", "Status"], [95,95,150,260,100])
        for index, result in enumerate(self.session.history):
            request = result.get("request") or {}
            self.history_table.insert("", "end", iid=str(index), values=[result["request_id"],result["time"],request.get("name", "—"),request.get("request_type", "Invalid input"),"Success" if result["success"] else "Failed"])
        self.history_table.bind("<<TreeviewSelect>>", self.select_history)
        self.history_output = text_view(box, 9)
        set_text(self.history_output, "Select a request to inspect its complete reasoning." if self.session.history else "No requests yet. Use New request to begin. Demonstrations use a separate history.")

    def select_history(self, event=None):
        # Display exactly the stored response, including failures and validation errors.
        selected = self.history_table.selection()
        if selected:
            set_text(self.history_output, format_response(self.session.history[int(selected[0])], detailed=True))

    def export_history(self, path=None):
        # Let the user choose JSON, CSV or text and handle write errors visibly.
        if not self.session.history:
            self.status.set("There are no session results to export yet.")
            return
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.root, title="Export request history", defaultextension=".json", initialfile="campus_requests.json", filetypes=[("JSON results", "*.json"), ("CSV summary", "*.csv"), ("Readable text", "*.txt")])
        if not path:
            return
        try:
            self.session.export_history(path)
            self.status.set("History exported to " + str(path))
        except (OSError, ValueError) as error:
            self.last_error = str(error)
            self.status.set("Export failed: " + str(error))
            self.status_label.configure(fg=C["red"])

    def show_guide(self):
        # Explain the normal workflow and limitations in user-facing language.
        self.open_page("Guide", "A quick guide to your workspace", "Everything runs locally in Python. No extra packages or account needed.")
        scroll = ScrollPanel(self.content)
        scroll.pack(fill="both", expand=True)
        sections = [
            ("01  Start with a task", "Open New request, enter your name and role, then choose a task. Only relevant questions appear. Permission boxes start unchecked; use the facts that apply to your request."),
            ("02  Read the result", "Result shows the outcome. Campus route highlights the computed path. Reasoning & trace explains model outputs, access proofs, constraints and search work. Failed authorization stops allocation."),
            ("03  Your bookings and history", "Successful reservations appear in Bookings. Requests and failed attempts appear in History and can be exported as JSON, CSV or text. Bookings and history reset when this window closes."),
            ("04  Explore the AI", "Campus map compares BFS, UCS and A*. AI insights evaluates the real trained networks. Knowledge base proves an example from facts. Exam planner solves an independent illustrative timetable."),
            ("05  Try the examples", "Demos & batch runs nine isolated demonstrations. CSV import uses the same validated router and adds successful reservations to your session. Loading an example into a form does not submit it."),
            ("Model and map assumptions", "The 800 training/evaluation examples are synthetic. Probabilities are not calibrated confidence. Permission inputs are assumed facts, not authenticated records. Graph edge costs are abstract units; the ANN distance input is approximate metres. This educational app does not dispatch emergency services."),
            ("Your group", "Muhammad Hasham — 24F-3039\nMuhammad Ahmad — 24F-3016\nAli Ibrahim — 24F-3009"),
        ]
        for title, body in sections:
            label(scroll.body, title, 14, bold=True).pack(anchor="w", pady=(12,6))
            label(scroll.body, body, 11, C["muted"], wraplength=730, justify="left").pack(anchor="w", pady=(0,14))

    def close(self):
        # Cancel Tk polling and close the window; no external state is deleted.
        if self.poll_id:
            self.root.after_cancel(self.poll_id)
            self.poll_id = None
        self.root.destroy()

