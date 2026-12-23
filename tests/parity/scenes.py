"""Parity scenes: lists of (function name, positional args, keyword args) with made-up Harbour Line text.

Every colour is a theme role name. SLIDE marks where the current slide goes, and the deck is
never written here: each adapter supplies it. Slide-making calls (content_slide, new_slide) set
the current slide.
"""

SLIDE = "<slide>"

FURNITURE = [
    ("content_slide", ("Short ferry routes should switch to shore charging first",), {
        "tracker": "Harbour Line | Fleet plan",
        "source": "Source: Harbour Line fleet log (made up)",
        "footnote": "Note: all figures are illustrative",
    }),
    ("panel_header", (SLIDE, 0.61, 1.55, 5.8, "Where the fuel goes"), {}),
    ("panel_header", (SLIDE, 6.92, 1.55, 5.8, "What shore charging changes"), {}),
    ("band", (SLIDE, 5.85, 0.7, "Switch the three shortest routes in year one"), {"fill": "highlight"}),
    ("chip", (SLIDE, 1.0, 2.5, "1"), {}),
    ("chip", (SLIDE, 1.6, 2.5, "2"), {"fill": "ghost"}),
    ("chip", (SLIDE, 2.2, 2.5, "3"), {"fill": "structure"}),
    ("pill", (SLIDE, 0.61, 3.1, 1.3, 0.34, "Low"), {"fill": "wash_good"}),
    ("pill", (SLIDE, 2.11, 3.1, 1.3, 0.34, "Medium"), {"fill": "wash_caution"}),
    ("pill", (SLIDE, 3.61, 3.1, 1.3, 0.34, "High"), {"fill": "wash_worst"}),
    ("label_box", (SLIDE, 0.61, 3.8, 2.3, 0.6, "Harbour crossing"), {}),
    ("label_box", (SLIDE, 0.61, 4.6, 2.3, 0.6, "Island run"), {"fill": "secondary"}),
]


def percent(value):
    """Label format for the slope chart, matching the original engine's fixed percent labels."""
    return "%g%%" % value


CHARTS = [
    ("new_slide", (), {}),
    ("column_chart", (SLIDE, 0.61, 1.55, 5.8, 2.6, ["2023", "2024", "2025", "2026"], [12.4, 11.1, 9.8, 8.2]),
     {"labels": ["12.4", "11.1", "9.8", "8.2"], "highlight": 3}),
    ("cagr", (SLIDE, 1.6, 2.0, 5.2, 2.9, "-13% CAGR"), {}),
    ("column_chart", (SLIDE, 0.61, 4.3, 5.8, 2.4, ["Harbour crossing", "Island run", "Night service"],
                      [6.0, 4.5, 3.1]), {"kind": "bar", "highlight": 0, "gap": 40}),
    ("waterfall", (SLIDE, 6.92, 1.55, 5.8, 2.6,
                   ["2025 fuel", "Shore power", "Hull cleaning", "Route changes", "2026 fuel"],
                   [0, 9.6, 8.4, 7.9, 0], [12.4, 2.8, 1.2, 0.5, 7.9],
                   ["structure", "highlight", "highlight", "highlight", "structure"],
                   ["12.4", "(2.8)", "(1.2)", "(0.5)", "7.9"], 14), {}),
    ("slope_chart", (SLIDE, 8.2, 11.0, 4.7, 6.3, 20,
                     [(18, 9, "highlight", 3.0, "Harbour crossing"), (14, 12, "muted", 1.5, "Island run"),
                      (7, 5, "secondary", 1.5, "Night service")], ("2024", "2026")),
     {"label_w": 1.5, "fmt": percent}),
]

# A motif is named as ("big_icon_motif", (icon name,), {}); each adapter turns it into the engine's own callable.
MOTIF = ("big_icon_motif", ("handshake",), {})

# Intentional differences from the original engine: the cover and end slide left block starts at x 0.61
# (the engine used 0.60), and the executive summary title is 12.11 in wide (the engine used 12.12).
COVER = [
    ("cover", ("Shore charging for short ferry routes",), {
        "subtitle": "Fleet plan for the Harbour Line board",
        "kicker": "Harbour Line | Fleet plan",
        "team": ["Ana Reyes", "Tom Okafor"],
        "date": "March 2027",
        "motif": MOTIF,
    }),
]

EXEC_SUMMARY = [
    ("exec_summary", ("Switch the three shortest routes to shore charging first", [
        ("Situation", "Harbour fuel use fell 34% since 2023, but diesel still powers every crossing."),
        ("Complication", "Island run and night service burn most fuel while berthed."),
        ("Resolution", "Shore chargers at three piers cut berth idling at a fraction of fleet cost."),
        ("Bottom line", "Approve shore charging for the three shortest routes this year."),
    ], "Source: Harbour Line fleet log (made up)"), {"page_no": 1}),
]

AGENDA = [
    ("agenda", ([
        ("Where the fuel goes", "Fuel log, 2023 to 2026"),
        ("What shore charging changes", "Berth idling and noise"),
        ("What it costs", "Pier works and grid fees"),
    ],), {"page_no": 1, "current": 2}),
]

DIVIDER = [
    ("divider", (2, "What shore charging changes"), {"page_no": 1, "question": "Which routes switch first?"}),
]

END = [
    ("end_slide", (), {"subtitle": "Questions and next steps", "kicker": "Harbour Line | Fleet plan", "motif": MOTIF}),
]

# Intentional differences from the original engine in the content blocks: (1) the options matrix prints the rating
# word before the text of every cell ("Good: ..."), so a rating never rests on colour alone; (2) a table column
# headed "No" is left-aligned like any other, because the engine's special case that centred it is gone. Alignment
# is not in the snapshot rows, so only the first difference shows in the geometry test.
OPTIONS_MATRIX = [
    ("new_slide", (), {}),
    ("options_matrix", (SLIDE,
                        [("A", "Shore charging"), ("B", "Hybrid retrofit"), ("C", "Status quo")],
                        ["Fuel saving", "Capital cost", "Crew impact"],
                        [[("Good", "Cuts berth fuel"), ("Fair", "Cuts some fuel"), ("Poor", "No change")],
                         [("Poor", "Pier works needed"), ("Fair", "Engine refit"), ("Good", "No outlay")],
                         [("Fair", "New routine"), ("Fair", "Some retraining"), ("Good", "None")]],
                        ["Recommended", "Possible", "Rejected"], 0), {}),
]

TABLE_SCORECARD = [
    ("new_slide", (), {}),
    ("table", (SLIDE,
               [("No", 0.8), ("Route", 2.6), ("Fuel use", 1.9), ("Risk", 1.8), ("Note", 5.01)],
               [[("num", "1"), ("label", "Harbour crossing"), ("bold", "12.4 kt"), ("pill", "Low"),
                 ("txt", "Short run, easy pier access")],
                [("num", "2"), ("label", "Island run"), ("bold", "9.1 kt"), ("pill", "Medium"),
                 ("txt", "Pier needs a grid upgrade")],
                [("num", "3"), ("label", "Night service"), ("bold", "4.3 kt"), ("pill", "High"),
                 ("grey", "n/a")]]), {"y0": 1.6}),
]

RISK_SHIFT = [
    ("new_slide", (), {}),
    ("risk_shift", (SLIDE, [("Pier works", "High", "Medium"), ("Grid supply", "Medium-High", "Low"),
                           ("Crew training", "Medium", "Medium")]),
     {"notes": [("Contractor delay is the main exposure", False), ("A second feed removes most of it", True),
                ("Training is already planned", False)]}),
]

FOUR_COLUMNS = [
    ("new_slide", (), {}),
    ("four_columns", (SLIDE, ["Fuel", "Time", "Cost"], ["route", "clock", "coins"],
                      [["Diesel burns at berth", "Idle hours add up"], ["Charging fits turnaround"],
                       ["Pier works up front", "Fuel bill falls each year"]],
                      ["Switch first", "Plan around timetable", "Phase the spend"]), {"highlight": 1}),
]

STAT_ROWS = [
    ("new_slide", (), {}),
    ("stat_rows", (SLIDE, 0.61, 1.7, 5.8, [("34%", "Fuel use fell", "Since 2023 across the fleet"),
                                           ("3 piers", "Chargers needed", "One per short route"),
                                           ("2 years", "Payback", "On current diesel prices")]), {}),
]

PLAN_GRID = [
    ("new_slide", (), {}),
    ("plan_grid", (SLIDE, ["Prepare", "Install", "Run"],
                   [("Piers", [["Survey sites"], ["Fit chargers"], ["Monitor use"]]),
                    ("Crews", [["Brief staff"], ["Train on pier"], ["Collect feedback"]])]),
     {"milestones": [(0, "Sites agreed"), (2, "Fleet live")]}),
]

CHEVRONS_STACK = [
    ("new_slide", (), {}),
    ("chevrons", (SLIDE, 0.61, 1.6, 12.11, ["Survey", "Install", "Run"]), {"colors": ("highlight", "secondary", "structure")}),
    ("stack_items", (SLIDE, 0.61, 2.6, 5.8, [("Survey the piers", "Check power supply and berth layout."),
                                             ("Fit the chargers", "Install at the three shortest routes first.", "Year one"),
                                             ("Run and review", "Track fuel saved against the log.")]),
     {"tag_color": "muted"}),
]

VENN = [
    ("new_slide", (), {}),
    ("venn", (SLIDE, 6.667, 3.75, 1.7, 1.7, "Harbour Line", "Operator", "Port Authority", "Landlord"), {}),
]

ICON_ROWS = [
    ("new_slide", (), {}),
    ("icon_rows", (SLIDE, 0.61, 1.7, 5.8, [("route", "Short routes", "Three crossings under 20 minutes"),
                                           ("clock", "Quick turnaround", "Charge while passengers board"),
                                           ("coins", "Lower running cost", "Less diesel bought each year")]), {}),
]

SCENES = {"furniture": FURNITURE, "charts": CHARTS, "cover": COVER, "exec_summary": EXEC_SUMMARY,
          "agenda": AGENDA, "divider": DIVIDER, "end": END, "options_matrix": OPTIONS_MATRIX,
          "table_scorecard": TABLE_SCORECARD, "risk_shift": RISK_SHIFT, "four_columns": FOUR_COLUMNS,
          "stat_rows": STAT_ROWS, "plan_grid": PLAN_GRID, "chevrons_stack": CHEVRONS_STACK, "venn": VENN,
          "icon_rows": ICON_ROWS}
