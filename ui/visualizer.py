"""Precise SVG maps and charts, viewable offline with no extra packages."""

from html import escape
from pathlib import Path

from core.campus_data import ROOMS, TIME_SLOTS
from ai.search_navigation import COORDINATES, EDGES

OUTPUT = Path(__file__).parent.parent / "outputs"


def svg_start(title, width=1000, height=580):
    # Start an accessible SVG with a descriptive title and a white background.
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img"><title>{escape(title)}</title><rect width="100%" height="100%" fill="white"/><style>text{{font-family:Arial,sans-serif;fill:#152b40}}</style>'


def svg_text(x, y, text, size=13, anchor="start", fill=None):
    # Escape labels before placing text in an SVG chart.
    colour = f' style="fill:{fill}"' if fill else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}"{colour}>{escape(str(text))}</text>'


def campus_map(path=None):
    # Draw the exact 19 connections and highlight only the computed path edges.
    # Curve the two edges whose straight rendering would obscure nearby nodes.
    path = path or []
    chosen = {frozenset((a, b)) for a, b in zip(path, path[1:])}
    positions = {name: (65 + x * 86, 500 - y * 80) for name, (x, y) in COORDINATES.items()}
    positions["Bus Stop"] = (65, 360)
    positions["Medical Center"] = (151, 430)
    parts = [svg_start("Campus map and computed route"), svg_text(35, 35, "Campus navigation", 22),
             svg_text(35, 60, "Red edges show the selected route. Crossing lines do not create connections.")]
    for a, b, cost in EDGES:
        x1, y1 = positions[a]
        x2, y2 = positions[b]
        active = frozenset((a, b)) in chosen
        colour, width = ("#d0473b", 4) if active else ("#9caab6", 1.5)
        if {a, b} == {"Admin Block", "Exam Hall"}:
            d = f"M{x1},{y1} Q{(x1+x2)/2},30 {x2},{y2}"
            tx, ty = (x1 + x2) / 2 - 50, 70
        elif {a, b} == {"Main Gate", "Hostel"}:
            d = f"M{x1},{y1} Q360,280 {x2},{y2}"
            tx, ty = 240, 365
        else:
            d = f"M{x1},{y1} L{x2},{y2}"
            tx, ty = (x1 + x2) / 2, (y1 + y2) / 2
        parts += [f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}"/>',
                  f'<rect x="{tx-9}" y="{ty-12}" width="18" height="18" fill="white"/>', svg_text(tx, ty+1, cost, 12, "middle")]
    for name, (x, y) in positions.items():
        active = name in path
        fill, stroke = ("#ffe3dd", "#d0473b") if active else ("#f1f6fa", "#536d82")
        parts += [f'<rect x="{x-59}" y="{y-22}" width="118" height="45" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
                  svg_text(x, y-3, name, 11, "middle"), svg_text(x, y+12, str(COORDINATES[name]), 10, "middle")]
    parts.append(svg_text(35, 560, "Edge weights are abstract cost units; coordinates are for the diagram."))
    return "".join(parts) + "</svg>"


def loss_chart(history):
    # Plot actual recorded average training cross-entropy by epoch.
    # The chart uses a labelled zero-based vertical scale and no invented points.
    width, height = 700, 330
    parts = [svg_start("MLP training loss", width, height), svg_text(55, 28, "MLP training loss", 20)]
    maximum = max(history, default=1) or 1
    parts.append('<path d="M60,50 V275 H670" fill="none" stroke="#738698"/>')
    points = " ".join(f"{60+i*600/max(1,len(history)-1):.2f},{275-v/maximum*210:.2f}" for i, v in enumerate(history))
    parts += [f'<polyline points="{points}" fill="none" stroke="#206e9b" stroke-width="2"/>',
              svg_text(55, 48, f"{maximum:.2f}", 11), svg_text(35, 277, "0", 11),
              svg_text(60, 300, "Epoch 1", 12), svg_text(670, 300, f"Epoch {len(history)}", 12, "end"),
              svg_text(350, 325, "Average cross-entropy per training example", 12, "middle")]
    return "".join(parts) + "</svg>"


def confusion_chart(matrix, classes):
    # Draw a labelled test confusion matrix with actual rows and predicted columns.
    # Every cell shows its count; colours encode count rather than correctness.
    parts = [svg_start("MLP test confusion matrix", 650, 390), svg_text(30, 28, "MLP test confusion matrix", 20),
             svg_text(340, 55, "Predicted class", 13, "middle")]
    maximum = max((max(row) for row in matrix), default=1) or 1
    for j, label in enumerate(classes):
        parts.append(svg_text(210 + j * 100, 80, label, 12, "middle"))
    for i, row in enumerate(matrix):
        parts.append(svg_text(150, 125+i*60, classes[i], 12, "end"))
        for j, value in enumerate(row):
            light = int(245 - value / maximum * 145)
            parts += [f'<rect x="{160+j*100}" y="{90+i*60}" width="100" height="60" fill="rgb({light},{min(255,light+20)},245)" stroke="white"/>',
                      svg_text(210+j*100, 125+i*60, value, 16, "middle")]
    parts.append(svg_text(30, 370, "Rows: actual classes. Test rows were not used to fit the model."))
    return "".join(parts) + "</svg>"


def schedule_chart(bookings):
    # Display this session's real service bookings as a room-by-slot matrix.
    # Empty cells mean available within the simplified single-day model.
    parts = [svg_start("Service booking availability", 1000, 350), svg_text(25, 30, "Room availability for this session", 20)]
    rooms = list(ROOMS)
    for j, room in enumerate(rooms):
        parts.append(svg_text(265+j*145, 65, room, 12, "middle"))
    for i, slot in enumerate(TIME_SLOTS):
        parts.append(svg_text(25, 108+i*55, slot))
        for j, room in enumerate(rooms):
            owner = next((b["name"] for b in bookings if b["room"] == room and b["time_slot"] == slot), None)
            fill = "#ffe3dd" if owner else "#e2f2eb"
            parts += [f'<rect x="{195+j*145}" y="{80+i*55}" width="140" height="48" rx="4" fill="{fill}"/>',
                      svg_text(265+j*145, 108+i*55, "Booked" if owner else "Available", 12, "middle")]
    parts.append(svg_text(25, 330, "Green: available. Red: booked. Bookings reset when the application exits."))
    return "".join(parts) + "</svg>"


def write_dashboard(bookings=None, route=None, metrics=None, comparisons=None):
    # Build one offline HTML page with inline SVG and readable result tables.
    # Escape all user text and show only results actually supplied by the caller.
    OUTPUT.mkdir(exist_ok=True)
    pieces = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Smart Campus results</title><style>body{font:16px/1.6 Arial;color:#152b40;background:#edf2f6;margin:0}main{max-width:1100px;margin:auto;padding:30px}h1{font-size:30px}section{background:white;padding:24px;margin:24px 0;border-radius:12px}svg{width:100%;height:auto}table{border-collapse:collapse;width:100%}td,th{padding:10px;text-align:left;border:1px solid #cad5de}th{background:#e5edf3}small{color:#496174}@media print{body{background:white}main{padding:0}section{break-inside:avoid}}</style><main><h1>Smart Campus AI</h1><p>Navigation, learning evidence and room availability</p>']
    pieces.append('<section>' + campus_map(route.get("path", []) if route else []) + '</section>')
    if route and route.get("success"):
        pieces.append('<section><h2>Computed route</h2><p>' + escape(' → '.join(route['path'])) + f'</p><p>{route["algorithm"]}: {route["hops"]} steps, {route["weighted_cost"]} cost units; {route["nodes_expanded"]} nodes expanded.</p></section>')
    if comparisons:
        pieces.append('<section><h2>Search comparison</h2><table><tr><th>Algorithm</th><th>Steps</th><th>Cost units</th><th>Expanded nodes</th></tr>')
        for row in comparisons:
            pieces.append(f'<tr><td>{row["algorithm"]}</td><td>{row["hops"]}</td><td>{row["weighted_cost"]}</td><td>{row["nodes_expanded"]}</td></tr>')
        pieces.append('</table><p>BFS minimizes steps; UCS and A* minimize weighted cost. Expansion counts depend on tie order.</p></section>')
    if metrics:
        pieces.append('<section><h2>Neural network evaluation</h2><table><tr><th>Split</th><th>Examples</th><th>Perceptron accuracy</th><th>MLP accuracy</th><th>MLP macro F1</th></tr>')
        for split, row in metrics["splits"].items():
            pieces.append(f'<tr><td>{split}</td><td>{row["rows"]}</td><td>{row["perceptron_accuracy"]:.1%}</td><td>{row["mlp_accuracy"]:.1%}</td><td>{row["macro_f1"]:.3f}</td></tr>')
        pieces += ['</table><p>' + escape(metrics["limitation"]) + '</p>', loss_chart(metrics["loss_history"]), confusion_chart(metrics["splits"]["test"]["confusion_matrix"], metrics["classes"]), '</section>']
    pieces.append('<section>' + schedule_chart(bookings or []) + '</section><small>Offline visual output from the Python console application.</small></main></html>')
    path = OUTPUT / "dashboard.html"
    path.write_text("".join(pieces), encoding="utf-8")
    return path
