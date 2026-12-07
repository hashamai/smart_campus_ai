"""Small themed widgets and exact campus-map drawing for the Tk desktop app."""

import tkinter as tk
from tkinter import ttk

from ai.search_navigation import COORDINATES, EDGES

COLOURS = dict(bg="#F3F6FA", white="#FFFFFF", ink="#14263E", muted="#68788E",
               border="#E1E8F0", teal="#087E72", mint="#E8F7F1", navy="#122238",
               red="#B53C49", pale_red="#FFF0F1", blue="#3875CB")


def apply_theme(root):
    # Give ttk controls consistent colours, generous spacing and readable fonts.
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background=COLOURS["bg"])
    style.configure("White.TFrame", background="white")
    style.configure("TLabel", background=COLOURS["bg"], foreground=COLOURS["ink"], font=("Segoe UI", 10))
    style.configure("White.TLabel", background="white", foreground=COLOURS["ink"])
    style.configure("Muted.TLabel", foreground=COLOURS["muted"])
    style.configure("TEntry", padding=8, fieldbackground="white", bordercolor=COLOURS["border"], font=("Segoe UI", 10))
    style.configure("TCombobox", padding=7, fieldbackground="white", background="white", bordercolor=COLOURS["border"], arrowsize=14)
    style.map("TCombobox", fieldbackground=[("readonly", "white")], foreground=[("readonly", COLOURS["ink"])])
    style.configure("TCheckbutton", background="white", foreground=COLOURS["ink"], font=("Segoe UI", 10), padding=4)
    style.configure("TButton", padding=(14, 9), background="white", foreground=COLOURS["ink"], bordercolor=COLOURS["border"], font=("Segoe UI Semibold", 10))
    style.map("TButton", background=[("active", "#EDF3F7")])
    style.configure("Primary.TButton", background=COLOURS["teal"], foreground="white", bordercolor=COLOURS["teal"])
    style.map("Primary.TButton", background=[("active", "#09685F"), ("disabled", "#C8D9D6")], foreground=[("disabled", "#506960")])
    style.configure("Treeview", rowheight=35, font=("Segoe UI", 10), background="white", fieldbackground="white", bordercolor=COLOURS["border"])
    style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10), padding=9, background="#EDF3F8", foreground=COLOURS["ink"])
    style.map("Treeview", background=[("selected", "#DDF2EB")], foreground=[("selected", COLOURS["ink"])])
    style.configure("TNotebook", background="white", borderwidth=0)
    style.configure("TNotebook.Tab", font=("Segoe UI", 10), padding=(13, 9), background="#EFF3F7")
    style.map("TNotebook.Tab", background=[("selected", "white")], foreground=[("selected", COLOURS["teal"])])
    style.configure("Horizontal.TProgressbar", troughcolor="#E7EEEF", background=COLOURS["teal"], borderwidth=0, lightcolor=COLOURS["teal"], darkcolor=COLOURS["teal"])


def label(parent, text, size=10, colour=None, bold=False, bg="white", **kwargs):
    # Create a readable text label with the application's standard typography.
    return tk.Label(parent, text=text, bg=bg, fg=colour or COLOURS["ink"], font=("Segoe UI Semibold" if bold else "Segoe UI", size), anchor="w", **kwargs)


def card(parent, padding=18):
    # Create a white section with a subtle boundary rather than a heavy frame.
    return tk.Frame(parent, bg="white", highlightbackground=COLOURS["border"], highlightthickness=1, padx=padding, pady=padding)


def text_view(parent, height=12):
    # Add a scrollable, selectable result viewer without allowing edits.
    frame = tk.Frame(parent, bg="white")
    view = tk.Text(frame, bg="white", fg=COLOURS["ink"], font=("Segoe UI", 10), wrap="word", relief="flat",
                   padx=12, pady=12, height=height, spacing3=5, state="disabled")
    bar = ttk.Scrollbar(frame, orient="vertical", command=view.yview)
    view.configure(yscrollcommand=bar.set)
    view.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    frame.pack(fill="both", expand=True)
    return view


def set_text(widget, text):
    # Replace result text while preserving its read-only presentation.
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


def data_table(parent, columns, widths=None):
    # Build a table with both scroll directions for smaller laptop screens.
    frame = tk.Frame(parent, bg="white")
    view = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
    for index, column in enumerate(columns):
        view.heading(column, text=column)
        view.column(column, width=widths[index] if widths else 130, minwidth=80, stretch=True)
    vertical = ttk.Scrollbar(frame, orient="vertical", command=view.yview)
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=view.xview)
    view.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    view.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    frame.pack(fill="both", expand=True)
    return view


class ScrollPanel(tk.Frame):
    """A form area that remains usable when the window is shorter than the form."""

    def __init__(self, parent):
        # Use a canvas window and scrollbar without global mouse-wheel bindings.
        super().__init__(parent, bg="white")
        self.canvas = tk.Canvas(self, bg="white", highlightthickness=0)
        self.body = tk.Frame(self.canvas, bg="white", padx=18, pady=14)
        self.window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self.update_region)
        self.canvas.bind("<Configure>", self.resize)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.body.bind("<MouseWheel>", self.wheel)

    def update_region(self, event=None):
        # Keep scrolling bounds synchronized with visible fields.
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def resize(self, event):
        # Let form controls use the available width without horizontal clipping.
        self.canvas.itemconfigure(self.window, width=event.width)

    def wheel(self, event):
        # Scroll only this form and avoid changing unrelated dropdown selections.
        self.canvas.yview_scroll(-int(event.delta / 120), "units")


def draw_map(canvas, path=None):
    # Render every original connection, with no extra nodes at line crossings.
    # Re-layout two crowded labels only for readability; printed coordinates remain.
    canvas.delete("all")
    width = canvas.winfo_width() if canvas.winfo_width() > 1 else 500
    height = canvas.winfo_height() if canvas.winfo_height() > 1 else 270
    sx, sy = (width-110)/10, (height-70)/5
    positions = {n: (55+x*sx, 35+(5-y)*sy) for n, (x, y) in COORDINATES.items()}
    positions["Bus Stop"] = (55, 35+3.4*sy)
    positions["Medical Center"] = (55+sx, 35+4.2*sy)
    path = path or []
    chosen = {frozenset(pair) for pair in zip(path, path[1:])}
    for a, b, cost in EDGES:
        x1, y1 = positions[a]
        x2, y2 = positions[b]
        colour = COLOURS["teal"] if frozenset((a, b)) in chosen else "#C4CFDB"
        thickness = 3 if colour == COLOURS["teal"] else 1.3
        if {a, b} == {"Admin Block", "Exam Hall"}:
            mx, my = (x1+x2)/2, 7
            canvas.create_line(x1, y1, mx, my, x2, y2, smooth=True, fill=colour, width=thickness)
            tx, ty = mx-sx/2, 14
        elif {a, b} == {"Main Gate", "Hostel"}:
            mx, my = 55+2.9*sx, 35+2.9*sy
            canvas.create_line(x1, y1, mx, my, x2, y2, smooth=True, fill=colour, width=thickness)
            tx, ty = mx-12, my+10
        else:
            canvas.create_line(x1, y1, x2, y2, fill=colour, width=thickness)
            tx, ty = (x1+x2)/2, (y1+y2)/2
        canvas.create_rectangle(tx-8, ty-7, tx+8, ty+7, fill="white", outline="white")
        canvas.create_text(tx, ty, text=str(cost), fill=COLOURS["muted"], font=("Segoe UI", 8))
    node_width = min(104, sx*1.22)
    for name, (x, y) in positions.items():
        active = name in path
        fill = COLOURS["mint"] if active else "#F5F8FC"
        compact = width < 650
        canvas.create_rectangle(x-node_width/2, y-23 if compact else y-18, x+node_width/2, y+23 if compact else y+18, fill=fill,
                                outline=COLOURS["teal"] if active else "#D2DDE8", width=1.5)
        canvas.create_text(x, y-6 if compact else y-5, text=name.replace(" ", "\n") if compact else name, fill=COLOURS["teal"] if active else COLOURS["ink"], font=("Segoe UI", 7 if compact else 8, "bold"))
        canvas.create_text(x, y+15 if compact else y+9, text=str(COORDINATES[name]), fill=COLOURS["muted"], font=("Segoe UI", 7))


def draw_loss(canvas, values):
    # Plot the actual recorded training loss using labelled axes.
    canvas.delete("all")
    width = canvas.winfo_width() if canvas.winfo_width() > 1 else 350
    height = max(canvas.winfo_height(), 100) if canvas.winfo_height() > 1 else 180
    maximum = max(values, default=1) or 1
    canvas.create_line(40, 15, 40, height-35, width-15, height-35, fill="#CDD7E1")
    coordinates = []
    for index, value in enumerate(values):
        coordinates.extend([40+index*(width-65)/max(1,len(values)-1), height-35-value/maximum*(height-60)])
    if len(coordinates) >= 4:
        canvas.create_line(*coordinates, fill=COLOURS["teal"], width=2)
    canvas.create_text(25, 15, text=f"{maximum:.1f}", font=("Segoe UI", 8), fill=COLOURS["muted"])
    canvas.create_text(40, height-17, text="Epoch 1", anchor="w", font=("Segoe UI", 8), fill=COLOURS["muted"])
    canvas.create_text(width-15, height-17, text=f"Epoch {len(values)}", anchor="e", font=("Segoe UI", 8), fill=COLOURS["muted"])


def draw_confusion(canvas, matrix, classes):
    # Display real held-out counts with actual rows and predicted columns.
    canvas.delete("all")
    width = canvas.winfo_width() if canvas.winfo_width() > 1 else 350
    height = max(canvas.winfo_height(), 120) if canvas.winfo_height() > 1 else 220
    cell_w, cell_h = (width-95)/4, (height-55)/4
    maximum = max(max(row) for row in matrix) or 1
    for i, name in enumerate(classes):
        canvas.create_text(70+(i+0.5)*cell_w, 14, text=name, font=("Segoe UI", 8), fill=COLOURS["muted"])
        canvas.create_text(62, 30+(i+0.5)*cell_h, text=name, anchor="e", font=("Segoe UI", 8), fill=COLOURS["muted"])
    for i, row in enumerate(matrix):
        for j, count in enumerate(row):
            intensity = count / maximum
            colour = "#" + "".join(f"{int(a+(b-a)*intensity):02x}" for a, b in zip((237,246,242), (8,126,114)))
            x, y = 70+j*cell_w, 30+i*cell_h
            canvas.create_rectangle(x,y,x+cell_w,y+cell_h,fill=colour,outline="white",width=2)
            canvas.create_text(x+cell_w/2,y+cell_h/2,text=str(count),fill="white" if intensity > 0.5 else COLOURS["ink"],font=("Segoe UI",11,"bold"))
