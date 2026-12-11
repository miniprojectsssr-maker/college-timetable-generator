"""Fixed timetable schedule constants, timings, and error codes."""

TEACHING_PERIODS = [
    {"index": 0, "period_number": 1, "label": "9:00–10:00 AM", "short_label": "9:00-10:00"},
    {"index": 1, "period_number": 2, "label": "10:00–11:00 AM", "short_label": "10:00-11:00"},
    {"index": 2, "period_number": 3, "label": "11:15 AM–12:15 PM", "short_label": "11:15-12:15"},
    {"index": 3, "period_number": 4, "label": "12:15–1:15 PM", "short_label": "12:15-1:15"},
    {"index": 4, "period_number": 5, "label": "2:00–3:00 PM", "short_label": "2:00-3:00"},
    {"index": 5, "period_number": 6, "label": "3:00–4:00 PM", "short_label": "3:00-4:00"},
]

TIMETABLE_COLUMNS = [
    {"key": "p0", "type": "teaching", "period_index": 0, "label": "9:00–10:00 AM", "title": "Period 1"},
    {"key": "p1", "type": "teaching", "period_index": 1, "label": "10:00–11:00 AM", "title": "Period 2"},
    {"key": "break", "type": "break", "period_index": None, "label": "11:00–11:15 AM", "title": "BREAK"},
    {"key": "p2", "type": "teaching", "period_index": 2, "label": "11:15 AM–12:15 PM", "title": "Period 3"},
    {"key": "p3", "type": "teaching", "period_index": 3, "label": "12:15–1:15 PM", "title": "Period 4"},
    {"key": "lunch", "type": "lunch", "period_index": None, "label": "1:15–2:00 PM", "title": "LUNCH"},
    {"key": "p4", "type": "teaching", "period_index": 4, "label": "2:00–3:00 PM", "title": "Period 5"},
    {"key": "p5", "type": "teaching", "period_index": 5, "label": "3:00–4:00 PM", "title": "Period 6"},
]

VALID_LAB_PAIRS = [(0, 1), (2, 3), (4, 5)]

ALL_WEEK_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
DEFAULT_WORKING_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

FIXED_MORNING_BREAK = "11:00–11:15 AM"
FIXED_LUNCH_BREAK = "1:15–2:00 PM"

PERIOD_INDEX_TO_LABEL = {p["index"]: p["label"] for p in TEACHING_PERIODS}
