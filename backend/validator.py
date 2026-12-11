"""Independent backend timetable and input validator (source of truth)."""

from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.constants import (
    ALL_WEEK_DAYS,
    FIXED_LUNCH_BREAK,
    FIXED_MORNING_BREAK,
    PERIOD_INDEX_TO_LABEL,
    VALID_LAB_PAIRS,
)


def _format_assignment_info(entry: Dict[str, Any], department: str) -> Dict[str, Any]:
    p_idx = entry.get("period_index")
    time_label = entry.get("slot_label") or PERIOD_INDEX_TO_LABEL.get(p_idx, f"Period {p_idx}")
    return {
        "department": department,
        "semester": entry.get("semester"),
        "section": entry.get("section"),
        "subject_id": entry.get("subject_id"),
        "subject_code": entry.get("subject_code") or "",
        "subject_name": entry.get("subject_name") or "",
        "subject_type": entry.get("subject_type") or "",
        "faculty_id": entry.get("faculty_id") or "",
        "faculty_name": entry.get("faculty_name") or "",
        "room_id": entry.get("room_id"),
        "room_name": entry.get("room_name") or "",
        "day": entry.get("day"),
        "period_index": p_idx,
        "time": f"{entry.get('day')}, {time_label}",
    }


def _is_lab_subject(entry_or_assignment: Dict[str, Any], subjects_map: Dict[int, Dict[str, Any]]) -> bool:
    if entry_or_assignment.get("is_lab"):
        return True
    s_type = entry_or_assignment.get("subject_type")
    if not s_type and entry_or_assignment.get("subject_id") in subjects_map:
        s_type = subjects_map[entry_or_assignment["subject_id"]].get("subject_type")
    return s_type in ("Lab", "Practical") and int(entry_or_assignment.get("lab_duration") or 2) >= 2 or s_type == "Lab"


def _is_faculty_unavailable(
    faculty: Dict[str, Any], day: str, period_index: int
) -> Tuple[bool, str]:
    avail_days = faculty.get("available_days") or []
    if avail_days and day not in avail_days:
        return True, f"Faculty '{faculty['name']}' ({faculty['faculty_id']}) is not available on {day}."
    avail_periods = faculty.get("available_periods")
    if avail_periods is not None and len(avail_periods) > 0 and period_index not in [int(p) for p in avail_periods]:
        return True, (
            f"Faculty '{faculty['name']}' ({faculty['faculty_id']}) is not available during "
            f"{PERIOD_INDEX_TO_LABEL.get(period_index, f'Period {period_index + 1}')}."
        )
    unavail = faculty.get("unavailable_slots") or []
    slot_key = f"{day}:{period_index}"
    for item in unavail:
        if isinstance(item, str) and item == slot_key:
            return True, f"Faculty '{faculty['name']}' marked {day} {PERIOD_INDEX_TO_LABEL.get(period_index, '')} as unavailable."
        if isinstance(item, dict) and item.get("day") == day and int(item.get("period_index", -1)) == period_index:
            return True, f"Faculty '{faculty['name']}' marked {day} {PERIOD_INDEX_TO_LABEL.get(period_index, '')} as unavailable."
    return False, ""


def get_active_slots_for_setup(setup_data: Dict[str, Any]) -> Dict[str, List[int]]:
    working_days = list(setup_data.get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"])
    saturday_enabled = bool(setup_data.get("saturday_enabled", False))
    saturday_periods = [int(p) for p in (setup_data.get("saturday_periods") or [0, 1, 2, 3]) if 0 <= int(p) <= 5]

    active: Dict[str, List[int]] = {}
    for d in ALL_WEEK_DAYS:
        if d == "Saturday":
            if saturday_enabled and saturday_periods:
                active[d] = sorted(set(saturday_periods))
        elif d in working_days:
            active[d] = [0, 1, 2, 3, 4, 5]
    return active


def validate_inputs(
    setup_data: Dict[str, Any],
    faculty_map: Dict[str, Dict[str, Any]],
    subjects_map: Dict[int, Dict[str, Any]],
    rooms_map: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    department = (setup_data.get("department") or "").strip()
    if not department:
        errors.append({
            "error_code": "MISSING_DEPARTMENT",
            "category": "Department Setup",
            "message": "DEPARTMENT NOT SELECTED",
            "reason": "A department must be selected or entered before generating a timetable.",
            "suggestion": "Go to Step 1 and select or enter a department name.",
            "step": 1,
        })

    semesters = [int(s) for s in (setup_data.get("semesters") or [])]
    if not semesters:
        errors.append({
            "error_code": "MISSING_SEMESTERS",
            "category": "Semester Setup",
            "message": "NO SEMESTERS SELECTED",
            "reason": "At least one semester must be selected.",
            "suggestion": "Go to Step 3 and select one or more semesters.",
            "step": 3,
        })

    sections = setup_data.get("sections") or {}
    section_keys: List[Tuple[int, str]] = []
    for sem in semesters:
        sec_list = sections.get(str(sem), sections.get(sem, []))
        if not sec_list:
            errors.append({
                "error_code": "MISSING_SECTIONS",
                "category": "Section Setup",
                "message": f"NO SECTIONS CONFIGURED FOR SEMESTER {sem}",
                "reason": f"Semester {sem} has no sections defined.",
                "suggestion": f"Go to Step 4 and add at least one section (e.g., A) for Semester {sem}.",
                "step": 4,
            })
        else:
            for sec in sec_list:
                section_keys.append((sem, str(sec).strip()))

    active_slots = get_active_slots_for_setup(setup_data)
    active_days = list(active_slots.keys())
    total_weekly_slots = sum(len(v) for v in active_slots.values())

    if total_weekly_slots == 0:
        errors.append({
            "error_code": "NO_WORKING_DAYS",
            "category": "Working Days",
            "message": "NO ACTIVE TEACHING PERIODS CONFIGURED",
            "reason": "At least one working day with teaching periods must be active.",
            "suggestion": "Go to Step 9 and enable Monday–Friday or active working days.",
            "step": 9,
        })

    assignments = setup_data.get("assignments") or []
    if not assignments:
        errors.append({
            "error_code": "MISSING_ASSIGNMENTS",
            "category": "Subject Assignments",
            "message": "NO SUBJECT ASSIGNMENTS FOUND",
            "reason": "No subjects and faculty have been assigned to any semester/section.",
            "suggestion": "Go to Step 7 and assign subjects, faculty, weekly hours, and rooms.",
            "step": 7,
        })

    sec_hours: Dict[Tuple[int, str], int] = defaultdict(int)
    sec_lab_subjects: Dict[Tuple[int, str], Set[int]] = defaultdict(set)
    fac_hours: Dict[str, int] = defaultdict(int)
    room_hours: Dict[int, int] = defaultdict(int)

    for a in assignments:
        sem = int(a.get("semester"))
        sec = str(a.get("section")).strip()
        subj_id = int(a.get("subject_id"))
        fac_id = str(a.get("faculty_id") or "")
        room_id = int(a["room_id"]) if a.get("room_id") else None
        hours = int(a.get("weekly_hours") or 0)

        if subj_id not in subjects_map:
            errors.append({
                "error_code": "INVALID_SUBJECT",
                "category": "Subject Assignment",
                "message": f"INVALID SUBJECT IN SEMESTER {sem} SECTION {sec}",
                "reason": f"Subject ID {subj_id} does not exist in the database.",
                "suggestion": "Select a valid saved subject in Step 7.",
                "step": 7,
            })
            continue
        if fac_id not in faculty_map:
            errors.append({
                "error_code": "INVALID_FACULTY",
                "category": "Faculty Assignment",
                "message": f"INVALID FACULTY FOR {subjects_map[subj_id]['name']} (SEM {sem} SEC {sec})",
                "reason": f"Faculty ID '{fac_id}' does not exist in the database.",
                "suggestion": "Select a valid saved faculty member in Step 7.",
                "step": 7,
            })
            continue
        if room_id is not None and room_id not in rooms_map:
            errors.append({
                "error_code": "INVALID_ROOM",
                "category": "Room Assignment",
                "message": f"INVALID ROOM FOR {subjects_map[subj_id]['name']} (SEM {sem} SEC {sec})",
                "reason": f"Room ID {room_id} does not exist.",
                "suggestion": "Select a valid classroom or laboratory in Step 7.",
                "step": 7,
            })
            continue
        if hours <= 0:
            errors.append({
                "error_code": "INVALID_WEEKLY_HOURS",
                "category": "Subject Assignment",
                "message": f"INVALID WEEKLY HOURS FOR {subjects_map[subj_id]['code']}",
                "reason": f"Weekly hours must be positive (found {hours}).",
                "suggestion": "Set weekly hours >= 1 in Step 7.",
                "step": 7,
            })
            continue

        sec_hours[(sem, sec)] += hours
        fac_hours[fac_id] += hours
        if room_id is not None:
            room_hours[room_id] += hours

        is_lab = _is_lab_subject(a, subjects_map)
        if is_lab:
            sec_lab_subjects[(sem, sec)].add(subj_id)
            lab_dur = int(a.get("lab_duration") or 2)
            if lab_dur == 2 and hours % 2 != 0:
                warnings.append({
                    "error_code": "ODD_LAB_HOURS",
                    "category": "Lab Configuration",
                    "message": f"Lab '{subjects_map[subj_id]['name']}' in Sem {sem} Sec {sec} has odd weekly hours ({hours})",
                    "reason": "Normal lab sessions occupy 2 consecutive periods; odd hours will leave a 1-period remainder.",
                    "suggestion": "Set weekly hours to a multiple of 2 (e.g. 2 or 4) unless 1-hour practical remainder is intended.",
                })

    for (sem, sec) in section_keys:
        if sec_hours[(sem, sec)] == 0:
            errors.append({
                "error_code": "EMPTY_SECTION_ASSIGNMENTS",
                "category": "Subject Assignments",
                "message": f"NO SUBJECTS ASSIGNED TO SEMESTER {sem} SECTION {sec}",
                "reason": f"Semester {sem} Section {sec} has 0 assigned weekly hours.",
                "suggestion": f"Assign at least one subject to Semester {sem} Section {sec} in Step 7.",
                "step": 7,
            })
        elif sec_hours[(sem, sec)] > total_weekly_slots:
            errors.append({
                "error_code": "SECTION_CAPACITY_EXCEEDED",
                "category": "Weekly Hours",
                "message": f"WEEKLY HOURS EXCEED AVAILABLE SLOTS FOR SEM {sem} SEC {sec}",
                "reason": f"Assigned {sec_hours[(sem, sec)]} hours, but only {total_weekly_slots} teaching slots exist across {', '.join(active_days)}.",
                "suggestion": "Reduce weekly hours or enable Saturday classes in Step 9.",
                "step": 7,
            })

        # Check distinct lab subjects vs working days (Improvement 1)
        distinct_labs = sec_lab_subjects[(sem, sec)]
        if len(distinct_labs) > len(active_days):
            lab_names = ", ".join(subjects_map[sid]["name"] for sid in sorted(distinct_labs) if sid in subjects_map)
            errors.append({
                "error_code": "DIFFERENT_LAB_DAYS_IMPOSSIBLE",
                "category": "Lab Day Separation",
                "message": f"TOO MANY DIFFERENT LAB SUBJECTS FOR SEM {sem} SEC {sec}",
                "reason": (
                    f"Semester {sem} Section {sec} has {len(distinct_labs)} different lab subjects ({lab_names}), "
                    f"but only {len(active_days)} working day(s) ({', '.join(active_days)}). "
                    "Two different lab subjects in the same section can never be scheduled on the same day."
                ),
                "suggestion": "Enable Saturday regular classes in Step 9 or reduce distinct lab subjects in this section.",
                "step": 7,
            })

    # Check faculty capacity vs their available active slots
    for fac_id, hrs in fac_hours.items():
        fac = faculty_map[fac_id]
        fac_avail_count = 0
        for d, periods in active_slots.items():
            for p in periods:
                unavail, _ = _is_faculty_unavailable(fac, d, p)
                if not unavail:
                    fac_avail_count += 1
        if hrs > fac_avail_count:
            errors.append({
                "error_code": "FACULTY_CAPACITY_EXCEEDED",
                "category": "Faculty Availability",
                "faculty_id": fac_id,
                "faculty_name": fac["name"],
                "message": f"FACULTY '{fac['name']}' OVER-ALLOCATED ({hrs}h > {fac_avail_count}h AVAILABLE)",
                "reason": (
                    f"Faculty {fac['name']} ({fac_id}) is assigned {hrs} weekly teaching hours, "
                    f"but is only available for {fac_avail_count} active slot(s)."
                ),
                "suggestion": "Expand faculty availability in Step 8 or reassign some classes in Step 7.",
                "step": 8,
            })

    for room_id, hrs in room_hours.items():
        if hrs > total_weekly_slots:
            room = rooms_map[room_id]
            errors.append({
                "error_code": "ROOM_CAPACITY_EXCEEDED",
                "category": "Room Capacity",
                "message": f"ROOM '{room['name']}' OVER-ALLOCATED ({hrs}h > {total_weekly_slots}h)",
                "reason": f"{room['room_type']} '{room['name']}' is assigned {hrs} hours/week, exceeding {total_weekly_slots} available teaching periods.",
                "suggestion": "Assign another classroom/laboratory in Step 7.",
                "step": 7,
            })

    return {
        "valid": len(errors) == 0,
        "total_errors": len(errors),
        "total_warnings": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def compute_faculty_workload(
    entries: List[Dict[str, Any]],
    faculty_map: Dict[str, Dict[str, Any]],
    active_days: List[str],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Compute workload report and soft relaxation warnings."""
    fac_entries: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in entries:
        fac_entries[str(e["faculty_id"])].append(e)

    workload_report: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    for fac_id, items in sorted(fac_entries.items(), key=lambda kv: faculty_map.get(kv[0], {}).get("name", kv[0])):
        fac = faculty_map.get(fac_id, {"faculty_id": fac_id, "name": items[0].get("faculty_name", fac_id)})
        per_day: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for it in items:
            per_day[it["day"]].append(it)

        classes_per_day = {d: len(per_day[d]) for d in ALL_WEEK_DAYS if len(per_day[d]) > 0}
        consecutive_pairs = 0
        relaxation_achieved = 0

        for d, day_items in per_day.items():
            valid_day_items = [
                x for x in day_items
                if x.get("period_index") is not None and (isinstance(x.get("period_index"), int) or str(x.get("period_index")).isdigit())
            ]
            ordered = sorted(valid_day_items, key=lambda x: int(x["period_index"]))
            # Group continuous same-lab sessions as one teaching block, or check period-to-period transitions
            # Rule: if faculty teaches period p and period p+1:
            # - If it's the SAME lab session (same lab_session_id != '' or same subject & section & is_lab), it's one 2-hr lab block.
            # - Otherwise (different class/subject/section, OR across morning break P2->P3, OR across lunch P4->P5),
            #   there is NO 1-hour relaxation period between them!
            for idx in range(len(ordered) - 1):
                cur = ordered[idx]
                nxt = ordered[idx + 1]
                p1 = int(cur["period_index"])
                p2 = int(nxt["period_index"])
                same_lab_block = (
                    bool(cur.get("is_lab"))
                    and bool(nxt.get("is_lab"))
                    and cur.get("semester") == nxt.get("semester")
                    and cur.get("section") == nxt.get("section")
                    and cur.get("subject_id") == nxt.get("subject_id")
                    and (
                        (cur.get("lab_session_id") and cur.get("lab_session_id") == nxt.get("lab_session_id"))
                        or (p2 == p1 + 1 and (p1, p2) in VALID_LAB_PAIRS)
                    )
                )
                if same_lab_block:
                    continue

                if p2 == p1 + 1:
                    consecutive_pairs += 1
                    gap_note = ""
                    if p1 == 1 and p2 == 2:
                        gap_note = f" (Note: {FIXED_MORNING_BREAK} morning break is only 15 mins and does not count as a 1-hour rest period.)"
                    elif p1 == 3 and p2 == 4:
                        gap_note = f" (Note: {FIXED_LUNCH_BREAK} lunch is 45 mins and does not count as a 1-hour free teaching period.)"
                    cur_label = cur.get("subject_code") or cur.get("subject_name") or "Subject"
                    nxt_label = nxt.get("subject_code") or nxt.get("subject_name") or "Subject"
                    warnings.append({
                        "error_code": "FACULTY_RELAXATION_NOT_MET",
                        "category": "Faculty Relaxation (Soft Preference)",
                        "faculty_id": fac_id,
                        "faculty_name": fac["name"],
                        "day": d,
                        "message": f"Consecutive teaching periods for {fac['name']} on {d}",
                        "first_assignment": _format_assignment_info(cur, ""),
                        "second_assignment": _format_assignment_info(nxt, ""),
                        "reason": (
                            f"{fac['name']} teaches {cur_label} (Sem {cur['semester']} {cur['section']}) at "
                            f"{PERIOD_INDEX_TO_LABEL.get(p1)} followed immediately by {nxt_label} "
                            f"(Sem {nxt['semester']} {nxt['section']}) at {PERIOD_INDEX_TO_LABEL.get(p2)} without a 1-hour free teaching period.{gap_note}"
                        ),
                        "suggestion": "Optional preference: move one class if a 1-hour gap is desired (not a mandatory error).",
                    })
                elif p2 >= p1 + 2:
                    relaxation_achieved += 1

        workload_report.append({
            "faculty_id": fac_id,
            "faculty_name": fac["name"],
            "classes_per_day": classes_per_day,
            "total_weekly_hours": len(items),
            "consecutive_teaching_periods": consecutive_pairs,
            "relaxation_periods_achieved": relaxation_achieved,
        })

    return workload_report, warnings


def validate_timetable(
    setup_data: Dict[str, Any],
    entries: List[Dict[str, Any]],
    faculty_map: Dict[str, Dict[str, Any]],
    subjects_map: Dict[int, Dict[str, Any]],
    rooms_map: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    """Perform full independent backend validation of the entire timetable."""
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    department = (setup_data.get("department") or "").strip()

    if setup_data.get("sample_outdated"):
        errors.append({
            "error_code": "OUTDATED_SAMPLE",
            "category": "Stale Timetable",
            "message": "SAMPLE TIMETABLE IS OUTDATED",
            "reason": "Earlier setup inputs were modified after this sample timetable was generated.",
            "suggestion": "Regenerate the sample timetable before confirming as final.",
        })

    active_slots = get_active_slots_for_setup(setup_data)
    active_days = list(active_slots.keys())
    saturday_enabled = bool(setup_data.get("saturday_enabled", False))
    saturday_periods = set(int(p) for p in (setup_data.get("saturday_periods") or [0, 1, 2, 3]))

    # Trackers for clash checks
    faculty_slot_map: Dict[Tuple[str, str, int], Dict[str, Any]] = {}
    section_slot_map: Dict[Tuple[int, str, str, int], Dict[str, Any]] = {}
    room_slot_map: Dict[Tuple[int, str, int], Dict[str, Any]] = {}

    # Trackers for weekly hours & lab rules
    scheduled_hours: Dict[Tuple[int, str, int], int] = defaultdict(int)
    # (sem, sec, day) -> dict of subject_id -> list[entries] for lab subjects
    section_day_labs: Dict[Tuple[int, str, str], Dict[int, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))

    # Build expected assignment map
    assignment_map: Dict[Tuple[int, str, int], Dict[str, Any]] = {}
    for a in setup_data.get("assignments") or []:
        key = (int(a["semester"]), str(a["section"]).strip(), int(a["subject_id"]))
        assignment_map[key] = a

    for raw in entries:
        day = str(raw.get("day") or "").strip()
        p_raw = raw.get("period_index")
        slot_label = str(raw.get("slot_label") or "")

        # 1. Sunday check
        if day == "Sunday":
            errors.append({
                "error_code": "SUNDAY_CLASS_FORBIDDEN",
                "category": "Working Days",
                "day": day,
                "time": f"Sunday, {slot_label or PERIOD_INDEX_TO_LABEL.get(p_raw, '')}",
                "message": "SUNDAY CLASSES ARE NOT ALLOWED",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": "Regular classes cannot be scheduled on Sunday.",
                "suggestion": "Move this class to Monday–Friday (or Saturday if enabled).",
            })
            continue

        # 2. Fixed Morning Break & Lunch check
        slot_type = str(raw.get("slot_type") or "").lower()
        normalized_label = slot_label.replace(" ", "").replace("-", "–")
        if (
            slot_type in ("break", "lunch")
            or "11:00–11:15" in normalized_label
            or "1:15–2:00" in normalized_label
            or p_raw is None
            or not isinstance(p_raw, int) and not str(p_raw).isdigit()
        ):
            code = "LUNCH_VIOLATION" if ("1:15–2:00" in normalized_label or slot_type == "lunch") else "BREAK_VIOLATION"
            title = "LUNCH BREAK VIOLATION (1:15–2:00 PM)" if code == "LUNCH_VIOLATION" else "MORNING BREAK VIOLATION (11:00–11:15 AM)"
            errors.append({
                "error_code": code,
                "category": "Fixed Break Timing",
                "day": day,
                "time": f"{day}, {slot_label or 'Break/Lunch'}",
                "message": title,
                "first_assignment": _format_assignment_info(raw, department),
                "reason": f"No classes may overlap the fixed non-teaching interval ({FIXED_MORNING_BREAK} or {FIXED_LUNCH_BREAK}).",
                "suggestion": "Move this class to one of the 6 valid teaching periods.",
            })
            continue

        p_idx = int(p_raw)
        if p_idx < 0 or p_idx > 5:
            errors.append({
                "error_code": "INVALID_PERIOD_INDEX",
                "category": "Schedule Timing",
                "day": day,
                "message": f"INVALID TEACHING PERIOD INDEX ({p_idx})",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": "There are exactly 6 teaching periods per day (indices 0 to 5).",
                "suggestion": "Assign a valid period between Period 1 (9:00–10:00 AM) and Period 6 (3:00–4:00 PM).",
            })
            continue

        # 3. Saturday & working days check
        if day == "Saturday":
            if not saturday_enabled:
                errors.append({
                    "error_code": "SATURDAY_NOT_ENABLED",
                    "category": "Saturday Configuration",
                    "day": day,
                    "time": f"Saturday, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                    "message": "SATURDAY CLASSES ARE DISABLED (AICTE ACTIVITY DEFAULT)",
                    "first_assignment": _format_assignment_info(raw, department),
                    "reason": "Saturday is configured as AICTE ACTIVITY by default and regular classes are disabled.",
                    "suggestion": "Move this class to Monday–Friday or enable Saturday classes in Step 9.",
                })
                continue
            if p_idx not in saturday_periods:
                errors.append({
                    "error_code": "SATURDAY_PERIOD_DISABLED",
                    "category": "Saturday Configuration",
                    "day": day,
                    "time": f"Saturday, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                    "message": f"SATURDAY PERIOD {p_idx + 1} IS NOT ENABLED",
                    "first_assignment": _format_assignment_info(raw, department),
                    "reason": f"Period {p_idx + 1} ({PERIOD_INDEX_TO_LABEL[p_idx]}) is not selected as an active Saturday period.",
                    "suggestion": "Move the class to an enabled Saturday period or update Saturday settings in Step 9.",
                })
                continue
        elif day not in active_slots:
            errors.append({
                "error_code": "NON_WORKING_DAY",
                "category": "Working Days",
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"{day.upper()} IS NOT A CONFIGURED WORKING DAY",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": f"{day} is excluded from active working days ({', '.join(active_days)}).",
                "suggestion": f"Move this class to an active working day ({', '.join(active_days)}).",
            })
            continue

        sem = int(raw.get("semester"))
        sec = str(raw.get("section")).strip()
        subj_id = int(raw.get("subject_id"))
        fac_id = str(raw.get("faculty_id") or "")
        room_id = int(raw["room_id"]) if raw.get("room_id") else None

        # 4. Valid Faculty, Subject, Room
        if fac_id not in faculty_map:
            errors.append({
                "error_code": "INVALID_FACULTY",
                "category": "Invalid Data",
                "faculty_id": fac_id,
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"UNKNOWN FACULTY ID '{fac_id}'",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": "The assigned faculty member does not exist in the database.",
                "suggestion": "Assign a valid faculty member.",
            })
            continue
        if subj_id not in subjects_map:
            errors.append({
                "error_code": "INVALID_SUBJECT",
                "category": "Invalid Data",
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"UNKNOWN SUBJECT ID '{subj_id}'",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": "The assigned subject does not exist in the database.",
                "suggestion": "Assign a valid saved subject.",
            })
            continue
        if room_id is not None and room_id not in rooms_map:
            errors.append({
                "error_code": "INVALID_ROOM",
                "category": "Invalid Data",
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"UNKNOWN ROOM ID '{room_id}'",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": "The assigned classroom or laboratory does not exist.",
                "suggestion": "Assign a valid classroom or laboratory.",
            })
            continue

        # Check assignment validity
        assign_key = (sem, sec, subj_id)
        if assignment_map and assign_key not in assignment_map:
            errors.append({
                "error_code": "INVALID_SUBJECT_ASSIGNMENT",
                "category": "Subject Assignment",
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"UNEXPECTED SUBJECT {subjects_map[subj_id]['code']} IN SEM {sem} SEC {sec}",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": f"Subject '{subjects_map[subj_id]['name']}' is not configured in the approved assignments for Semester {sem} Section {sec}.",
                "suggestion": "Remove the extra entry or add it to Step 7 subject assignments.",
            })

        # 5. Global Faculty Clash (FACULTY ID + DAY + TIME SLOT)
        fac_key = (fac_id, day, p_idx)
        if fac_key in faculty_slot_map:
            prev = faculty_slot_map[fac_key]
            fac = faculty_map[fac_id]
            errors.append({
                "error_code": "FACULTY_CLASH",
                "category": "Global Faculty Clash",
                "faculty_id": fac_id,
                "faculty_name": fac["name"],
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": "FACULTY CLASH DETECTED",
                "first_assignment": _format_assignment_info(prev, department),
                "second_assignment": _format_assignment_info(raw, department),
                "reason": "The same faculty member has been assigned to two different classes at the same time.",
                "suggestion": "Move one class to another available period or assign another available faculty member.",
            })
        else:
            faculty_slot_map[fac_key] = raw

        # 6. Section Clash
        sec_key = (sem, sec, day, p_idx)
        if sec_key in section_slot_map:
            prev = section_slot_map[sec_key]
            errors.append({
                "error_code": "SECTION_CLASH",
                "category": "Section Clash",
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"SECTION CLASH DETECTED IN SEMESTER {sem} SECTION {sec}",
                "first_assignment": _format_assignment_info(prev, department),
                "second_assignment": _format_assignment_info(raw, department),
                "reason": f"Semester {sem} Section {sec} has two subjects scheduled at the same day and period.",
                "suggestion": "Move one of the subjects to an empty period for this section.",
            })
        else:
            section_slot_map[sec_key] = raw

        # 7. Classroom / Laboratory Clash
        if room_id is not None:
            r_key = (room_id, day, p_idx)
            if r_key in room_slot_map:
                prev = room_slot_map[r_key]
                room = rooms_map[room_id]
                is_lab_room = room["room_type"] == "Laboratory"
                errors.append({
                    "error_code": "LABORATORY_CLASH" if is_lab_room else "CLASSROOM_CLASH",
                    "category": "Laboratory Clash" if is_lab_room else "Classroom Clash",
                    "day": day,
                    "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                    "message": f"{'LABORATORY' if is_lab_room else 'CLASSROOM'} CLASH DETECTED ({room['name']})",
                    "first_assignment": _format_assignment_info(prev, department),
                    "second_assignment": _format_assignment_info(raw, department),
                    "reason": f"{room['room_type']} '{room['name']}' is double-booked at {day}, {PERIOD_INDEX_TO_LABEL[p_idx]}.",
                    "suggestion": "Move one class to another period or assign a different room/laboratory.",
                })
            else:
                room_slot_map[r_key] = raw

        # 8. Faculty Availability
        fac = faculty_map[fac_id]
        unavail, unavail_reason = _is_faculty_unavailable(fac, day, p_idx)
        if unavail:
            errors.append({
                "error_code": "FACULTY_UNAVAILABLE",
                "category": "Faculty Availability",
                "faculty_id": fac_id,
                "faculty_name": fac["name"],
                "day": day,
                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_idx]}",
                "message": f"FACULTY UNAVAILABLE: {fac['name']}",
                "first_assignment": _format_assignment_info(raw, department),
                "reason": unavail_reason,
                "suggestion": "Move this class to a slot when the faculty is available, or update faculty availability.",
            })

        scheduled_hours[(sem, sec, subj_id)] += 1

        # Track lab entries per (sem, sec, day)
        assign_ref = assignment_map.get(assign_key, {})
        is_lab = _is_lab_subject({**raw, "lab_duration": assign_ref.get("lab_duration", raw.get("duration", 2))}, subjects_map)
        if is_lab:
            section_day_labs[(sem, sec, day)][subj_id].append(raw)

    # 9. Exact Weekly Hours Check
    for (sem, sec, subj_id), a in assignment_map.items():
        expected_h = int(a["weekly_hours"])
        actual_h = scheduled_hours.get((sem, sec, subj_id), 0)
        if actual_h != expected_h:
            subj_label = a["subject_code"] or a["subject_name"]
            errors.append({
                "error_code": "WEEKLY_HOURS_MISMATCH",
                "category": "Weekly Hours",
                "message": f"WEEKLY HOURS MISMATCH FOR {subj_label} (SEM {sem} SEC {sec})",
                "first_assignment": {
                    "department": department,
                    "semester": sem,
                    "section": sec,
                    "subject_id": subj_id,
                    "subject_code": a["subject_code"],
                    "subject_name": a["subject_name"],
                    "faculty_id": a["faculty_id"],
                    "faculty_name": a["faculty_name"],
                },
                "reason": f"Expected {expected_h} weekly hour(s) for {a['subject_name']}, but found {actual_h} scheduled hour(s).",
                "suggestion": f"Schedule exactly {expected_h} period(s) per week for this subject.",
            })

    # 10. Lab Consecutive Periods & Same-Faculty/Same-Room Checks + NEW RULE (Different Lab Subjects on Different Days)
    for (sem, sec, day), labs_by_subj in sorted(section_day_labs.items()):
        # NEW MANDATORY RULE: Two different lab subjects in the same (semester, section) must NEVER be on the same day!
        distinct_subj_ids = sorted(labs_by_subj.keys())
        if len(distinct_subj_ids) > 1:
            first_subj = distinct_subj_ids[0]
            second_subj = distinct_subj_ids[1]
            first_entry = labs_by_subj[first_subj][0]
            second_entry = labs_by_subj[second_subj][0]
            all_lab_names = ", ".join(
                (f"{subjects_map[sid]['name']} ({subjects_map[sid]['code']})" if subjects_map[sid].get("code") else subjects_map[sid]["name"])
                for sid in distinct_subj_ids
                if sid in subjects_map
            )
            errors.append({
                "error_code": "SAME_DAY_DIFFERENT_LABS",
                "category": "Lab Day Separation",
                "day": day,
                "time": f"{day}",
                "message": f"TWO DIFFERENT LAB SUBJECTS SCHEDULED ON THE SAME DAY ({day.upper()})",
                "first_assignment": _format_assignment_info(first_entry, department),
                "second_assignment": _format_assignment_info(second_entry, department),
                "reason": (
                    f"Semester {sem} Section {sec} has {len(distinct_subj_ids)} different laboratory subjects scheduled on {day}: "
                    f"{all_lab_names}. Different laboratory subjects belonging to the same semester and section must be scheduled on different working days."
                ),
                "suggestion": (
                    f"Move {second_entry.get('subject_name') or second_entry.get('subject_code')} to another available working day "
                    "(preferring a consecutive working day if available)."
                ),
            })

        # Consecutive lab period rules for each lab subject on this day
        for subj_id, lab_entries in labs_by_subj.items():
            assign_ref = assignment_map.get((sem, sec, subj_id), {})
            expected_dur = int(assign_ref.get("lab_duration") or 2)
            ordered = sorted(lab_entries, key=lambda x: int(x["period_index"]))
            periods = [int(x["period_index"]) for x in ordered]

            if expected_dur == 2:
                # Must decompose cleanly into valid 2-period blocks (0,1), (2,3), (4,5)
                if len(periods) % 2 != 0:
                    lbl = ordered[0].get("subject_code") or ordered[0].get("subject_name") or "Lab"
                    errors.append({
                        "error_code": "LAB_DURATION_MISMATCH",
                        "category": "Lab Session Duration",
                        "day": day,
                        "time": f"{day}, {PERIOD_INDEX_TO_LABEL[periods[0]]}",
                        "message": f"INCOMPLETE LAB SESSION FOR {lbl} ON {day.upper()}",
                        "first_assignment": _format_assignment_info(ordered[0], department),
                        "reason": f"A normal lab session must occupy 2 consecutive teaching periods, but {len(periods)} period(s) were found on {day}.",
                        "suggestion": "Schedule both consecutive periods of the lab session together (e.g., 9:00–11:00 AM, 11:15 AM–1:15 PM, or 2:00–4:00 PM).",
                    })
                else:
                    for i in range(0, len(periods), 2):
                        p_a, p_b = periods[i], periods[i + 1]
                        e_a, e_b = ordered[i], ordered[i + 1]
                        if (p_a, p_b) not in VALID_LAB_PAIRS:
                            break_crossed = (p_a == 1 and p_b == 2) or (p_a == 3 and p_b == 4)
                            lbl = e_a.get("subject_code") or e_a.get("subject_name") or "Lab"
                            errors.append({
                                "error_code": "LAB_BREAK_SPLIT" if break_crossed else "NON_CONSECUTIVE_LAB",
                                "category": "Consecutive Lab Periods",
                                "day": day,
                                "time": f"{day}, {PERIOD_INDEX_TO_LABEL[p_a]} & {PERIOD_INDEX_TO_LABEL[p_b]}",
                                "message": f"NON-CONSECUTIVE LAB PERIODS FOR {lbl} ON {day.upper()}",
                                "first_assignment": _format_assignment_info(e_a, department),
                                "second_assignment": _format_assignment_info(e_b, department),
                                "reason": (
                                    f"Morning break ({FIXED_MORNING_BREAK}) or lunch ({FIXED_LUNCH_BREAK}) cannot fall between two lab periods."
                                    if break_crossed
                                    else f"Lab periods {p_a + 1} and {p_b + 1} are not consecutive teaching periods."
                                ),
                                "suggestion": "Place the 2-hour lab in a continuous block: 9:00–11:00 AM, 11:15 AM–1:15 PM, or 2:00–4:00 PM.",
                            })
                        if e_a.get("faculty_id") != e_b.get("faculty_id"):
                            errors.append({
                                "error_code": "LAB_FACULTY_MISMATCH",
                                "category": "Lab Continuity",
                                "day": day,
                                "message": f"DIFFERENT FACULTY ASSIGNED WITHIN SAME LAB SESSION ({e_a['subject_code']})",
                                "first_assignment": _format_assignment_info(e_a, department),
                                "second_assignment": _format_assignment_info(e_b, department),
                                "reason": "The same faculty member must remain assigned throughout both consecutive periods of a lab session.",
                                "suggestion": "Assign the same faculty member to both periods of the lab.",
                            })
                        if e_a.get("room_id") != e_b.get("room_id"):
                            errors.append({
                                "error_code": "LAB_ROOM_MISMATCH",
                                "category": "Lab Continuity",
                                "day": day,
                                "message": f"DIFFERENT LABORATORY ASSIGNED WITHIN SAME LAB SESSION ({e_a['subject_code']})",
                                "first_assignment": _format_assignment_info(e_a, department),
                                "second_assignment": _format_assignment_info(e_b, department),
                                "reason": "The same laboratory room must be reserved for both consecutive periods of a lab session.",
                                "suggestion": "Reserve the same laboratory for both periods.",
                            })

    workload_report, relax_warnings = compute_faculty_workload(entries, faculty_map, active_days)
    warnings.extend(relax_warnings)

    valid = len(errors) == 0
    return {
        "valid": valid,
        "total_errors": len(errors),
        "total_warnings": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "workload_report": workload_report,
        "summary_message": (
            "VALIDATION SUCCESSFUL! NO CONFLICTS DETECTED."
            if valid
            else f"VALIDATION FAILED: {len(errors)} CONFLICT(S) DETECTED."
        ),
    }


def suggest_alternatives_for_entry(
    setup_data: Dict[str, Any],
    entries: List[Dict[str, Any]],
    target_entry: Dict[str, Any],
    faculty_map: Dict[str, Dict[str, Any]],
    subjects_map: Dict[int, Dict[str, Any]],
    rooms_map: Dict[int, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Find up to 5 valid alternative (day, period_index) slots for moving target_entry."""
    active_slots = get_active_slots_for_setup(setup_data)
    sem = int(target_entry["semester"])
    sec = str(target_entry["section"]).strip()
    subj_id = int(target_entry["subject_id"])
    fac_id = str(target_entry["faculty_id"])
    room_id = int(target_entry["room_id"]) if target_entry.get("room_id") else None
    is_lab = _is_lab_subject(target_entry, subjects_map)
    duration = 2 if is_lab else 1

    # Exclude the entry(ies) being moved from current busy sets
    lab_sess_id = target_entry.get("lab_session_id") or ""
    remaining = [
        e for e in entries
        if not (
            int(e["semester"]) == sem
            and str(e["section"]).strip() == sec
            and e["day"] == target_entry["day"]
            and (
                int(e["period_index"]) == int(target_entry["period_index"])
                or (is_lab and lab_sess_id and e.get("lab_session_id") == lab_sess_id)
            )
        )
    ]

    sec_busy = {(int(e["semester"]), str(e["section"]).strip(), e["day"], int(e["period_index"])) for e in remaining}
    fac_busy = {(str(e["faculty_id"]), e["day"], int(e["period_index"])) for e in remaining}
    room_busy = {(int(e["room_id"]), e["day"], int(e["period_index"])) for e in remaining if e.get("room_id")}
    day_labs = defaultdict(set)
    for e in remaining:
        if _is_lab_subject(e, subjects_map):
            day_labs[(int(e["semester"]), str(e["section"]).strip(), e["day"])].add(int(e["subject_id"]))

    fac = faculty_map.get(fac_id, {})
    suggestions = []
    for d, periods in active_slots.items():
        if duration == 2:
            if is_lab:
                other_labs = day_labs[(sem, sec, d)] - {subj_id}
                if other_labs:
                    continue
            for p_a, p_b in VALID_LAB_PAIRS:
                if p_a not in periods or p_b not in periods:
                    continue
                if any((sem, sec, d, p) in sec_busy for p in (p_a, p_b)):
                    continue
                if any((fac_id, d, p) in fac_busy for p in (p_a, p_b)):
                    continue
                if room_id and any((room_id, d, p) in room_busy for p in (p_a, p_b)):
                    continue
                if any(_is_faculty_unavailable(fac, d, p)[0] for p in (p_a, p_b)):
                    continue
                suggestions.append({
                    "day": d,
                    "period_index": p_a,
                    "label": f"{d}, {PERIOD_INDEX_TO_LABEL[p_a]} & {PERIOD_INDEX_TO_LABEL[p_b]}",
                })
        else:
            for p in periods:
                if (sem, sec, d, p) in sec_busy:
                    continue
                if (fac_id, d, p) in fac_busy:
                    continue
                if room_id and (room_id, d, p) in room_busy:
                    continue
                if _is_faculty_unavailable(fac, d, p)[0]:
                    continue
                suggestions.append({
                    "day": d,
                    "period_index": p,
                    "label": f"{d}, {PERIOD_INDEX_TO_LABEL[p]}",
                })
        if len(suggestions) >= 6:
            break
    return suggestions[:6]
