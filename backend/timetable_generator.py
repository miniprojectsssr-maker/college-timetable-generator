"""Constraint-based College Timetable Generator with Multi-Department, Merged Elective Classes, Lab Day Separation & Alternative Search."""

import random
import time
import uuid
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.constants import ALL_WEEK_DAYS, PERIOD_INDEX_TO_LABEL, VALID_LAB_PAIRS
from backend.validator import (
    _is_faculty_unavailable,
    _is_lab_subject,
    format_class_label,
    get_active_slots_for_setup,
    get_item_department,
    get_setup_departments,
    validate_inputs,
    validate_timetable,
)


def timetable_signature(entries: List[Dict[str, Any]]) -> Tuple[Tuple[Any, ...], ...]:
    """Canonical order-independent signature of a timetable arrangement."""
    return tuple(
        sorted(
            (
                str(e.get("department") or "").strip(),
                int(e["semester"]),
                str(e["section"]).strip(),
                str(e["day"]),
                int(e["period_index"]),
                int(e["subject_id"]),
                str(e["faculty_id"]),
                int(e["room_id"]) if e.get("room_id") is not None else None,
                str(e.get("merge_group_id") or "").strip(),
            )
            for e in entries
        )
    )


def _score_solution(
    entries: List[Dict[str, Any]],
    active_days: List[str],
    prefer_relaxation: bool,
    previous_slot_map: Optional[Dict[Tuple[str, int, str, str, int], int]] = None,
    first_hour_days: Optional[List[str]] = None,
) -> float:
    """Compute soft-constraint quality score (higher is better)."""
    day_to_idx = {d: i for i, d in enumerate(active_days)}
    score = 0.0

    # 0. Strongly prioritize having a class in the 1st hour (period_index == 0) on every active day
    f_days = first_hour_days if first_hour_days is not None else active_days
    if f_days and entries:
        sec_first_hours: Dict[Tuple[str, int, str], Set[str]] = defaultdict(set)
        for e in entries:
            sec_key = (str(e.get("department") or "").strip(), int(e["semester"]), str(e["section"]).strip())
            if sec_key not in sec_first_hours:
                sec_first_hours[sec_key] = set()
            if int(e["period_index"]) == 0:
                sec_first_hours[sec_key].add(str(e["day"]))
        for _sec_key, filled_days in sec_first_hours.items():
            filled_count = sum(1 for d in f_days if d in filled_days)
            missing_count = len(f_days) - filled_count
            score += filled_count * 500.0 - missing_count * 500.0

    # 1. Consecutive working days for distinct labs in each (department, semester, section)
    sec_lab_days: Dict[Tuple[str, int, str], Dict[int, Set[int]]] = defaultdict(lambda: defaultdict(set))
    for e in entries:
        if e.get("is_lab"):
            d_idx = day_to_idx.get(e["day"], -1)
            if d_idx >= 0:
                sec_lab_days[(str(e.get("department") or "").strip(), int(e["semester"]), str(e["section"]))][int(e["subject_id"])].add(d_idx)

    for _cls_key, subj_days in sec_lab_days.items():
        if len(subj_days) >= 2:
            days_sorted = sorted({next(iter(ds)) for ds in subj_days.values()})
            for i in range(len(days_sorted) - 1):
                diff = days_sorted[i + 1] - days_sorted[i]
                if diff == 1:
                    score += 80.0
                else:
                    score -= (diff - 1) * 20.0

    # 2. Faculty 1-hour relaxation & fair workload distribution (deduplicate merged classes!)
    if prefer_relaxation:
        fac_day_periods: Dict[Tuple[str, str], List[Tuple[int, bool, str, int, str, int, str, str]]] = defaultdict(list)
        seen_merged: Set[Tuple[str, str, int, str]] = set()
        for e in entries:
            fac_id = str(e["faculty_id"])
            day = str(e["day"])
            p = int(e["period_index"])
            mg_id = str(e.get("merge_group_id") or "").strip()
            if mg_id:
                dk = (fac_id, day, p, mg_id)
                if dk in seen_merged:
                    continue
                seen_merged.add(dk)
            fac_day_periods[(fac_id, day)].append(
                (
                    p,
                    bool(e.get("is_lab")),
                    str(e.get("lab_session_id") or ""),
                    int(e["subject_id"]),
                    str(e.get("department") or "").strip(),
                    int(e["semester"]),
                    str(e["section"]),
                    mg_id,
                )
            )
        for (_fac_id, _day), items in fac_day_periods.items():
            items.sort(key=lambda x: x[0])
            for i in range(len(items) - 1):
                p1, l1, lid1, s1, d1, sem1, sec1, mg1 = items[i]
                p2, l2, lid2, s2, d2, sem2, sec2, mg2 = items[i + 1]
                same_group = (mg1 and mg1 == mg2) or (d1 == d2 and sem1 == sem2 and sec1 == sec2)
                same_lab = l1 and l2 and s1 == s2 and same_group and (
                    (lid1 and lid1 == lid2) or (p2 == p1 + 1 and (p1, p2) in VALID_LAB_PAIRS)
                )
                if same_lab:
                    continue
                if p2 == p1 + 1:
                    score -= 35.0
                elif p2 >= p1 + 2:
                    score += 20.0
            if len(items) > 3:
                score -= (len(items) - 3) * 8.0

    # 3. Fair subject distribution (avoid duplicate theory subject on same day)
    sec_subj_days: Dict[Tuple[str, int, str, int, str], int] = defaultdict(int)
    for e in entries:
        if not e.get("is_lab"):
            sec_subj_days[(str(e.get("department") or "").strip(), int(e["semester"]), str(e["section"]), int(e["subject_id"]), e["day"])] += 1
    for count in sec_subj_days.values():
        if count > 1:
            score -= (count - 1) * 18.0

    # 4. Difference bonus when regenerating
    if previous_slot_map:
        diff_count = 0
        for e in entries:
            prev_val = previous_slot_map.get(
                (str(e.get("department") or "").strip(), int(e["semester"]), str(e["section"]), e["day"], int(e["period_index"]))
            )
            if prev_val != int(e["subject_id"]):
                diff_count += 1
        score += diff_count * 2.5

    return score


def generate_timetable(
    setup_data: Dict[str, Any],
    faculty_map: Dict[str, Dict[str, Any]],
    subjects_map: Dict[int, Dict[str, Any]],
    rooms_map: Dict[int, Dict[str, Any]],
    exclude_signatures: Optional[Set[Tuple[Tuple[Any, ...], ...]]] = None,
    previous_entries: Optional[List[Dict[str, Any]]] = None,
    fixed_entries: Optional[List[Dict[str, Any]]] = None,
    time_limit_seconds: float = 4.0,
) -> Dict[str, Any]:
    """Generate a valid timetable (single or multi-department, supporting merged elective classes)."""
    exclude_signatures = exclude_signatures or set()
    prefer_relaxation = bool(setup_data.get("prefer_relaxation", True))
    active_slots = get_active_slots_for_setup(setup_data)
    active_days = [d for d in ALL_WEEK_DAYS if d in active_slots]

    # 1. Input pre-validation
    input_check = validate_inputs(setup_data, faculty_map, subjects_map, rooms_map)
    if not input_check["valid"]:
        first_err = input_check["errors"][0]
        return {
            "success": False,
            "error_code": first_err.get("error_code", "INPUT_INVALID"),
            "message": first_err.get("message", "Invalid setup inputs."),
            "reason": first_err.get("reason", "Please fix input errors before generating."),
            "validation": input_check,
            "entries": [],
        }

    # 2. Initialize state with optional fixed_entries (e.g., manual edits retained)
    fixed_entries = fixed_entries or []
    section_busy: Set[Tuple[str, int, str, str, int]] = set()
    faculty_busy: Set[Tuple[str, str, int]] = set()
    room_busy: Set[Tuple[int, str, int]] = set()
    # (dept, sem, sec, day) -> dict[subj_id, count] for labs
    section_day_lab_subj: Dict[Tuple[str, int, str, str], Dict[int, int]] = defaultdict(lambda: defaultdict(int))
    # (dept, sem, sec) -> dict[subj_id, set of day indices]
    section_lab_day_indices: Dict[Tuple[str, int, str], Dict[int, Set[int]]] = defaultdict(lambda: defaultdict(set))
    section_subj_day_count: Dict[Tuple[str, int, str, int, str], int] = defaultdict(int)
    faculty_day_periods: Dict[Tuple[str, str], Set[int]] = defaultdict(set)

    fixed_hours_used: Dict[Tuple[str, int, str, int], int] = defaultdict(int)
    day_to_idx = {d: i for i, d in enumerate(active_days)}
    merged_fac_seen: Dict[Tuple[str, str, int], str] = {}
    merged_room_seen: Dict[Tuple[int, str, int], str] = {}

    active_sem_set = {int(s) for s in (setup_data.get("semesters") or [])}
    active_dept_set = set(get_setup_departments(setup_data))

    normalized_fixed_entries: List[Dict[str, Any]] = []
    for raw_fe in fixed_entries:
        fe = dict(raw_fe)
        dept = get_item_department(fe, setup_data)
        fe["department"] = dept
        sem = int(fe["semester"])
        if (active_sem_set and sem not in active_sem_set) or (active_dept_set and dept not in active_dept_set):
            continue
        sec = str(fe["section"]).strip()
        day = str(fe["day"])
        p = int(fe["period_index"])
        subj_id = int(fe["subject_id"])
        fac_id = str(fe["faculty_id"])
        room_id = int(fe["room_id"]) if fe.get("room_id") else None
        is_lab = _is_lab_subject(fe, subjects_map)
        mg_id = str(fe.get("merge_group_id") or "").strip()
        cls_lbl = format_class_label(dept, sem, sec)

        if day not in active_slots or p not in active_slots[day]:
            return {
                "success": False,
                "error_code": "FIXED_ENTRY_INVALID_SLOT",
                "message": "Manual assignment falls outside active working days/periods.",
                "reason": f"{fe.get('subject_code') or fe.get('subject_name')} on {day} Period {p + 1} is not an active slot.",
                "entries": [],
            }
        if (dept, sem, sec, day, p) in section_busy:
            return {
                "success": False,
                "error_code": "FIXED_ENTRY_SECTION_CLASH",
                "message": f"Manual edits contain a section clash in {cls_lbl} on {day}.",
                "reason": "Two fixed assignments occupy the same section period.",
                "entries": [],
            }
        if (fac_id, day, p) in faculty_busy:
            if not (mg_id and merged_fac_seen.get((fac_id, day, p)) == mg_id):
                return {
                    "success": False,
                    "error_code": "FIXED_ENTRY_FACULTY_CLASH",
                    "message": f"Manual edits contain a faculty clash for {fe.get('faculty_name', fac_id)} on {day}.",
                    "reason": "The same faculty is pinned to two classes at the same time.",
                    "entries": [],
                }
        if room_id is not None and (room_id, day, p) in room_busy:
            if not (mg_id and merged_room_seen.get((room_id, day, p)) == mg_id):
                return {
                    "success": False,
                    "error_code": "FIXED_ENTRY_ROOM_CLASH",
                    "message": f"Manual edits contain a room clash for {fe.get('room_name', room_id)} on {day}.",
                    "reason": "Two fixed classes use the same room at the same time.",
                    "entries": [],
                }
        if is_lab:
            other_labs = [s for s in section_day_lab_subj[(dept, sem, sec, day)] if s != subj_id]
            if other_labs:
                return {
                    "success": False,
                    "error_code": "SAME_DAY_DIFFERENT_LABS",
                    "message": f"Manual edits place two different lab subjects on {day} in {cls_lbl}.",
                    "reason": "Different lab subjects in the same section cannot be scheduled on the same day.",
                    "entries": [],
                }
            section_day_lab_subj[(dept, sem, sec, day)][subj_id] += 1
            if day in day_to_idx:
                section_lab_day_indices[(dept, sem, sec)][subj_id].add(day_to_idx[day])
        else:
            section_subj_day_count[(dept, sem, sec, subj_id, day)] += 1

        section_busy.add((dept, sem, sec, day, p))
        faculty_busy.add((fac_id, day, p))
        if mg_id:
            merged_fac_seen[(fac_id, day, p)] = mg_id
        if room_id is not None:
            room_busy.add((room_id, day, p))
            if mg_id:
                merged_room_seen[(room_id, day, p)] = mg_id
        faculty_day_periods[(fac_id, day)].add(p)
        fixed_hours_used[(dept, sem, sec, subj_id)] += 1
        normalized_fixed_entries.append(fe)

    # 3. Group assignments into standalone vs merged elective groups (only active semesters/departments)
    assignments = [
        a for a in (setup_data.get("assignments") or [])
        if (not active_sem_set or int(a["semester"]) in active_sem_set)
        and (not active_dept_set or get_item_department(a, setup_data) in active_dept_set)
    ]
    merged_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    standalone_assignments: List[Dict[str, Any]] = []
    for a in assignments:
        mg_id = str(a.get("merge_group_id") or "").strip()
        if mg_id:
            merged_buckets[mg_id].append(a)
        else:
            standalone_assignments.append(a)

    tasks: List[Dict[str, Any]] = []

    def _append_tasks_for_group(
        group_rows: List[Dict[str, Any]],
        mg_id: str,
        mg_label: str,
    ) -> Optional[Dict[str, Any]]:
        lead = group_rows[0]
        subj_id = int(lead["subject_id"])
        subj = subjects_map[subj_id]
        fac_id = str(lead["faculty_id"])
        fac = faculty_map[fac_id]
        room_id = int(lead["room_id"]) if lead.get("room_id") else None
        room_name = rooms_map[room_id]["name"] if room_id and room_id in rooms_map else (lead.get("room_name") or "")
        total_hours = int(lead["weekly_hours"])
        is_lab = _is_lab_subject(lead, subjects_map)
        lab_dur = int(lead.get("lab_duration") or 2) if is_lab else 1

        targets: List[Tuple[str, int, str]] = []
        seen_t: Set[Tuple[str, int, str]] = set()
        for row in group_rows:
            t_key = (get_item_department(row, setup_data), int(row["semester"]), str(row["section"]).strip())
            if t_key not in seen_t:
                seen_t.add(t_key)
                targets.append(t_key)

        fixed_counts = [fixed_hours_used.get((d, s, sec, subj_id), 0) for (d, s, sec) in targets]
        if len(set(fixed_counts)) > 1:
            return {
                "success": False,
                "error_code": "FIXED_MERGED_HOURS_MISMATCH",
                "message": f"Manual edits split merged class '{mg_label or mg_id}'.",
                "reason": "All classes in a merged group must have the same number of pinned manual slots.",
                "entries": [],
            }
        rem_hours = total_hours - (fixed_counts[0] if fixed_counts else 0)
        if rem_hours < 0:
            cls_lbl = ", ".join(format_class_label(d, s, sec) for (d, s, sec) in targets)
            return {
                "success": False,
                "error_code": "FIXED_HOURS_EXCEEDED",
                "message": f"Manual edits exceed weekly hours for {subj['code'] or subj['name']} ({cls_lbl}).",
                "reason": f"Assigned {total_hours} hours, but fixed entries already occupy {fixed_counts[0]} hours.",
                "entries": [],
            }
        if rem_hours == 0:
            return None

        target_labels = [format_class_label(d, s, sec) for (d, s, sec) in targets]
        is_merged = len(targets) >= 2
        effective_mg_id = mg_id if is_merged else ""
        effective_mg_label = (mg_label or " + ".join(target_labels)) if is_merged else ""

        def make_task(dur: int, sess_id: str) -> Dict[str, Any]:
            return {
                "targets": targets,
                "target_labels": target_labels,
                "is_merged": is_merged,
                "merge_group_id": effective_mg_id,
                "merge_group_label": effective_mg_label,
                "department": targets[0][0],
                "semester": targets[0][1],
                "section": targets[0][2],
                "subject_id": subj_id,
                "subject_code": subj["code"],
                "subject_name": subj["name"],
                "subject_type": lead.get("subject_type") or subj["subject_type"],
                "faculty_id": fac_id,
                "faculty_name": fac["name"],
                "room_id": room_id,
                "room_name": room_name,
                "is_lab": is_lab,
                "duration": dur,
                "lab_session_id": sess_id,
            }

        tag = effective_mg_id or f"{targets[0][0]}-{targets[0][1]}-{targets[0][2]}"
        if is_lab and lab_dur == 2:
            num_blocks = rem_hours // 2
            rem_single = rem_hours % 2
            for _ in range(num_blocks):
                tasks.append(make_task(2, f"LAB-{tag}-{subj_id}-{uuid.uuid4().hex[:6]}"))
            for _ in range(rem_single):
                tasks.append(make_task(1, f"LAB-{tag}-{subj_id}-{uuid.uuid4().hex[:6]}"))
        else:
            for _ in range(rem_hours):
                tasks.append(make_task(1, f"LAB-{tag}-{subj_id}-{uuid.uuid4().hex[:6]}" if is_lab else ""))
        return None

    # Create tasks for merged groups first (tightest constraints)
    for mg_id, group_rows in merged_buckets.items():
        mg_label = str(group_rows[0].get("merge_group_label") or "").strip()
        err = _append_tasks_for_group(group_rows, mg_id, mg_label)
        if err is not None:
            return err

    for a in standalone_assignments:
        err = _append_tasks_for_group([a], "", "")
        if err is not None:
            return err

    # If no remaining unpinned tasks, check signature exclusion
    if not tasks:
        sig = timetable_signature(normalized_fixed_entries)
        if sig in exclude_signatures:
            return {
                "success": False,
                "no_alternative": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "reason": "All entries are pinned as manual assignments, leaving no unpinned classes to rearrange.",
                "entries": normalized_fixed_entries,
            }
        validation = validate_timetable(setup_data, normalized_fixed_entries, faculty_map, subjects_map, rooms_map)
        return {
            "success": validation["valid"],
            "entries": normalized_fixed_entries,
            "validation": validation,
            "message": validation["summary_message"],
        }

    # 4. Precompute static valid domain for each task (checking ALL targets for merged groups)
    task_domains: List[List[Tuple[str, Tuple[int, ...]]]] = []
    for t in tasks:
        fac = faculty_map[t["faculty_id"]]
        targets = t["targets"]
        room_id = t["room_id"]
        dom: List[Tuple[str, Tuple[int, ...]]] = []

        for d in active_days:
            periods = active_slots[d]
            if t["duration"] == 2:
                for p_a, p_b in VALID_LAB_PAIRS:
                    if p_a not in periods or p_b not in periods:
                        continue
                    if _is_faculty_unavailable(fac, d, p_a)[0] or _is_faculty_unavailable(fac, d, p_b)[0]:
                        continue
                    if any((td, ts, tsec, d, p) in section_busy for (td, ts, tsec) in targets for p in (p_a, p_b)):
                        continue
                    if any((t["faculty_id"], d, p) in faculty_busy for p in (p_a, p_b)):
                        continue
                    if room_id is not None and any((room_id, d, p) in room_busy for p in (p_a, p_b)):
                        continue
                    dom.append((d, (p_a, p_b)))
            else:
                for p in periods:
                    if _is_faculty_unavailable(fac, d, p)[0]:
                        continue
                    if any((td, ts, tsec, d, p) in section_busy for (td, ts, tsec) in targets):
                        continue
                    if (t["faculty_id"], d, p) in faculty_busy:
                        continue
                    if room_id is not None and (room_id, d, p) in room_busy:
                        continue
                    dom.append((d, (p,)))

        if not dom:
            target_desc = " + ".join(t["target_labels"])
            return {
                "success": False,
                "error_code": "NO_VALID_SLOTS_FOR_TASK",
                "message": f"IMPOSSIBLE TO SCHEDULE {t['subject_name']} ({t['subject_code'] or 'No Code'}) FOR {target_desc}",
                "reason": (
                    f"No valid common time slot exists for {t['subject_name']} taught by {t['faculty_name']} "
                    f"(duration: {t['duration']} period(s)) across {target_desc} given active working days, faculty availability, and fixed breaks."
                ),
                "entries": [],
            }
        task_domains.append(dom)

    # Order tasks: Labs & merged groups first (tightest constraints), then MRV
    indexed_tasks = list(range(len(tasks)))
    indexed_tasks.sort(
        key=lambda idx: (
            0 if tasks[idx]["is_lab"] else (1 if tasks[idx]["is_merged"] else 2),
            len(task_domains[idx]),
            tasks[idx]["department"],
            tasks[idx]["semester"],
            tasks[idx]["section"],
        )
    )

    previous_slot_map: Dict[Tuple[str, int, str, str, int], int] = {}
    if previous_entries:
        for pe in previous_entries:
            previous_slot_map[
                (get_item_department(pe, setup_data), int(pe["semester"]), str(pe["section"]).strip(), str(pe["day"]), int(pe["period_index"]))
            ] = int(pe["subject_id"])

    # Identify active 1st-hour days & sections with enough sessions to cover every 1st hour
    first_hour_days = [d for d in active_days if 0 in active_slots[d]]
    sec_fixed_first_days: Dict[Tuple[str, int, str], Set[str]] = defaultdict(set)
    for fe in normalized_fixed_entries:
        if int(fe["period_index"]) == 0:
            sec_fixed_first_days[(fe["department"], int(fe["semester"]), str(fe["section"]).strip())].add(str(fe["day"]))
    sec_task_count: Dict[Tuple[str, int, str], int] = defaultdict(int)
    sec_day_can_cover_p0: Dict[Tuple[str, int, str], Set[str]] = defaultdict(set)
    for idx, t in enumerate(tasks):
        dom_p0_days = {d for (d, ps) in task_domains[idx] if 0 in ps}
        for target_key in t["targets"]:
            sec_task_count[target_key] += 1
            sec_day_can_cover_p0[target_key].update(dom_p0_days)

    required_first_hour_sections: Set[Tuple[str, int, str]] = set()
    if first_hour_days:
        all_sec_keys = set(sec_task_count.keys()) | set(sec_fixed_first_days.keys())
        for sec_key in all_sec_keys:
            fixed_f = sec_fixed_first_days.get(sec_key, set())
            missing_f = [d for d in first_hour_days if d not in fixed_f]
            if not missing_f:
                required_first_hour_sections.add(sec_key)
                continue
            can_cover_all = all(d in sec_day_can_cover_p0.get(sec_key, set()) for d in missing_f)
            if can_cover_all and sec_task_count.get(sec_key, 0) >= len(missing_f):
                required_first_hour_sections.add(sec_key)

    start_time = time.monotonic()
    best_solution: Optional[List[Dict[str, Any]]] = None
    best_score = float("-inf")

    def build_entries(chosen_placements: Dict[int, Tuple[str, Tuple[int, ...]]]) -> List[Dict[str, Any]]:
        result = [dict(fe) for fe in normalized_fixed_entries]
        for idx, (d, ps) in chosen_placements.items():
            t = tasks[idx]
            targets = t["targets"]
            labels = t["target_labels"]
            for p in ps:
                for t_i, (td, ts, tsec) in enumerate(targets):
                    partners = [labels[j] for j in range(len(labels)) if j != t_i] if t["is_merged"] else []
                    result.append({
                        "department": td,
                        "semester": ts,
                        "section": tsec,
                        "day": d,
                        "period_index": p,
                        "slot_label": PERIOD_INDEX_TO_LABEL[p],
                        "subject_id": t["subject_id"],
                        "subject_code": t["subject_code"],
                        "subject_name": t["subject_name"],
                        "subject_type": t["subject_type"],
                        "faculty_id": t["faculty_id"],
                        "faculty_name": t["faculty_name"],
                        "room_id": t["room_id"],
                        "room_name": t["room_name"],
                        "is_lab": t["is_lab"],
                        "lab_session_id": t["lab_session_id"],
                        "duration": t["duration"],
                        "is_manual_edit": False,
                        "is_merged": t["is_merged"],
                        "merge_group_id": t["merge_group_id"],
                        "merge_group_label": t["merge_group_label"],
                        "merged_with": partners,
                    })
        return result

    def can_place(t: Dict[str, Any], d: str, ps: Tuple[int, ...]) -> bool:
        targets = t["targets"]
        fac_id, room_id, subj_id = t["faculty_id"], t["room_id"], t["subject_id"]
        if t["is_lab"]:
            for (td, ts, tsec) in targets:
                existing_labs = section_day_lab_subj[(td, ts, tsec, d)]
                for other_subj, cnt in existing_labs.items():
                    if cnt > 0 and other_subj != subj_id:
                        return False
        for p in ps:
            if any((td, ts, tsec, d, p) in section_busy for (td, ts, tsec) in targets):
                return False
            if (fac_id, d, p) in faculty_busy:
                return False
            if room_id is not None and (room_id, d, p) in room_busy:
                return False
        return True

    def place_task(t: Dict[str, Any], d: str, ps: Tuple[int, ...]) -> None:
        targets = t["targets"]
        fac_id, room_id, subj_id = t["faculty_id"], t["room_id"], t["subject_id"]
        for p in ps:
            for (td, ts, tsec) in targets:
                section_busy.add((td, ts, tsec, d, p))
            faculty_busy.add((fac_id, d, p))
            if room_id is not None:
                room_busy.add((room_id, d, p))
            faculty_day_periods[(fac_id, d)].add(p)
        if t["is_lab"]:
            for (td, ts, tsec) in targets:
                section_day_lab_subj[(td, ts, tsec, d)][subj_id] += 1
                if d in day_to_idx:
                    section_lab_day_indices[(td, ts, tsec)][subj_id].add(day_to_idx[d])
        else:
            for (td, ts, tsec) in targets:
                section_subj_day_count[(td, ts, tsec, subj_id, d)] += 1

    def unplace_task(t: Dict[str, Any], d: str, ps: Tuple[int, ...]) -> None:
        targets = t["targets"]
        fac_id, room_id, subj_id = t["faculty_id"], t["room_id"], t["subject_id"]
        for p in ps:
            for (td, ts, tsec) in targets:
                section_busy.discard((td, ts, tsec, d, p))
            faculty_busy.discard((fac_id, d, p))
            if room_id is not None:
                room_busy.discard((room_id, d, p))
            faculty_day_periods[(fac_id, d)].discard(p)
        if t["is_lab"]:
            for (td, ts, tsec) in targets:
                section_day_lab_subj[(td, ts, tsec, d)][subj_id] -= 1
                if section_day_lab_subj[(td, ts, tsec, d)][subj_id] <= 0:
                    del section_day_lab_subj[(td, ts, tsec, d)][subj_id]
                    if d in day_to_idx:
                        section_lab_day_indices[(td, ts, tsec)][subj_id].discard(day_to_idx[d])
        else:
            for (td, ts, tsec) in targets:
                section_subj_day_count[(td, ts, tsec, subj_id, d)] -= 1

    def score_candidate(t: Dict[str, Any], d: str, ps: Tuple[int, ...], rng: random.Random, jitter: float) -> float:
        s = 0.0
        targets = t["targets"]
        fac_id, subj_id = t["faculty_id"], t["subject_id"]
        d_idx = day_to_idx.get(d, 0)

        # Strongly prioritize filling the 1st hour (period_index == 0) so mornings are never free
        if 0 in ps:
            s += 260.0

        if t["is_lab"]:
            for (td, ts, tsec) in targets:
                existing_subj_days = section_lab_day_indices[(td, ts, tsec)]
                other_day_indices = [
                    di
                    for o_subj, di_set in existing_subj_days.items()
                    if o_subj != subj_id
                    for di in di_set
                ]
                if other_day_indices:
                    min_dist = min(abs(d_idx - od) for od in other_day_indices)
                    if min_dist == 1:
                        s += 120.0 / len(targets)
                    else:
                        s -= (min_dist - 1) * 25.0 / len(targets)
                else:
                    s -= d_idx * 4.0 / len(targets)

        if prefer_relaxation:
            occupied = faculty_day_periods[(fac_id, d)]
            p_start, p_end = ps[0], ps[-1]
            has_adjacent = ((p_start - 1) in occupied) or ((p_end + 1) in occupied)
            if has_adjacent:
                s -= 45.0
            elif occupied:
                s += 25.0
            else:
                s += 8.0
            s -= len(occupied) * 6.0

        if not t["is_lab"]:
            for (td, ts, tsec) in targets:
                same_day_cnt = section_subj_day_count[(td, ts, tsec, subj_id, d)]
                if same_day_cnt > 0:
                    s -= same_day_cnt * 40.0 / len(targets)

        if previous_slot_map:
            novel = sum(
                1
                for (td, ts, tsec) in targets
                for p in ps
                if previous_slot_map.get((td, ts, tsec, d, p)) != subj_id
            )
            s += (novel * 35.0) / max(1, len(targets))

        if jitter > 0:
            s += rng.uniform(0.0, jitter)
        return s

    def has_all_required_first_hours() -> bool:
        for (td, ts, tsec) in required_first_hour_sections:
            for d in first_hour_days:
                if (td, ts, tsec, d, 0) not in section_busy:
                    return False
        return True

    def run_attempt(
        seed: int,
        jitter: float,
        node_budget: int,
        time_budget_end: float,
        require_first_hours: bool = False,
    ) -> Tuple[Optional[List[Dict[str, Any]]], bool]:
        rng = random.Random(seed)
        chosen: Dict[int, Tuple[str, Tuple[int, ...]]] = {}
        remaining = list(indexed_tasks)
        nodes = 0
        timed_out = False

        if seed > 0:
            labs = [i for i in remaining if tasks[i]["is_lab"]]
            merged = [i for i in remaining if not tasks[i]["is_lab"] and tasks[i]["is_merged"]]
            theory = [i for i in remaining if not tasks[i]["is_lab"] and not tasks[i]["is_merged"]]
            rng.shuffle(labs)
            rng.shuffle(merged)
            rng.shuffle(theory)
            remaining = labs + merged + theory

        def backtrack(depth: int) -> bool:
            nonlocal nodes, timed_out
            if nodes >= node_budget or time.monotonic() > time_budget_end:
                timed_out = True
                return False

            if depth == len(remaining):
                if require_first_hours and not has_all_required_first_hours():
                    return False
                entries = build_entries(chosen)
                sig = timetable_signature(entries)
                if sig in exclude_signatures:
                    return False
                return True

            # Forward-check: if enforcing non-empty 1st hours, ensure remaining tasks can still cover missing ones
            if require_first_hours and required_first_hour_sections:
                rem_left = len(remaining) - depth
                needed_by_sec: Dict[Tuple[str, int, str], int] = {}
                for sec_key in required_first_hour_sections:
                    td, ts, tsec = sec_key
                    missing = sum(1 for d in first_hour_days if (td, ts, tsec, d, 0) not in section_busy)
                    if missing > rem_left:
                        return False
                    if missing > 0:
                        needed_by_sec[sec_key] = missing
                if needed_by_sec:
                    rem_count_by_sec: Dict[Tuple[str, int, str], int] = defaultdict(int)
                    for pos in range(depth, len(remaining)):
                        for target_key in tasks[remaining[pos]]["targets"]:
                            if target_key in needed_by_sec:
                                rem_count_by_sec[target_key] += 1
                    for sec_key, missing in needed_by_sec.items():
                        if rem_count_by_sec.get(sec_key, 0) < missing:
                            return False

            best_pos = depth
            best_cands: Optional[List[Tuple[str, Tuple[int, ...]]]] = None
            min_len = 10**9

            for pos in range(depth, len(remaining)):
                t_idx = remaining[pos]
                t = tasks[t_idx]
                cands = [cand for cand in task_domains[t_idx] if can_place(t, cand[0], cand[1])]
                if not cands:
                    return False
                if len(cands) < min_len:
                    min_len = len(cands)
                    best_pos = pos
                    best_cands = cands
                    if min_len == 1:
                        break

            remaining[depth], remaining[best_pos] = remaining[best_pos], remaining[depth]
            t_idx = remaining[depth]
            t = tasks[t_idx]

            scored = [
                (score_candidate(t, d, ps, rng, jitter), d, ps)
                for (d, ps) in best_cands  # type: ignore[union-attr]
            ]
            scored.sort(key=lambda item: item[0], reverse=True)

            for _, d, ps in scored:
                nodes += 1
                place_task(t, d, ps)
                chosen[t_idx] = (d, ps)
                if backtrack(depth + 1):
                    return True
                del chosen[t_idx]
                unplace_task(t, d, ps)
                if timed_out:
                    break

            remaining[depth], remaining[best_pos] = remaining[best_pos], remaining[depth]
            return False

        found = backtrack(0)
        if found:
            sol = build_entries(chosen)
            for t_idx, (d, ps) in chosen.items():
                unplace_task(tasks[t_idx], d, ps)
            return sol, not timed_out
        return None, not timed_out

    num_attempts = 10 if exclude_signatures else 6
    deadline = start_time + time_limit_seconds

    def execute_phase(strict_first_hour: bool) -> None:
        nonlocal best_solution, best_score
        for attempt in range(num_attempts):
            if time.monotonic() >= deadline and best_solution is not None:
                break
            remaining_time = max(0.25, deadline - time.monotonic())
            per_attempt_end = min(deadline, time.monotonic() + (remaining_time if attempt == num_attempts - 1 else min(0.9, remaining_time)))
            jitter = 0.0 if attempt == 0 else (30.0 if exclude_signatures else 14.0)
            sol, exhausted = run_attempt(
                seed=attempt * 97,
                jitter=jitter,
                node_budget=150000 if attempt == 0 else 50000,
                time_budget_end=per_attempt_end,
                require_first_hours=strict_first_hour,
            )
            if sol is not None:
                sc = _score_solution(
                    sol,
                    active_days,
                    prefer_relaxation,
                    previous_slot_map if exclude_signatures else None,
                    first_hour_days,
                )
                if sc > best_score:
                    best_score = sc
                    best_solution = sol
                if attempt >= 3 and best_solution is not None:
                    break
            elif exhausted and attempt == 0:
                break

    # Pass 1: Strictly ensure 1st hour (period 0) is never free for sections with enough sessions
    if required_first_hour_sections:
        execute_phase(strict_first_hour=True)

    # Pass 2: Fallback (maximize filled 1st hours) only if strict 1st-hour coverage was impossible
    if best_solution is None:
        execute_phase(strict_first_hour=False)

    if best_solution is None:
        if exclude_signatures:
            return {
                "success": False,
                "no_alternative": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "reason": "All mandatory constraints (including global faculty clashes, merged classes, room availability, exact weekly hours, and separate lab days) allow no other valid permutation.",
                "entries": previous_entries or normalized_fixed_entries,
            }
        detail = (
            "No valid timetable satisfies all mandatory constraints simultaneously "
            "(global faculty clash prevention, merged class synchronization across sections/departments, "
            "room/laboratory availability, faculty availability, fixed morning break & lunch, and scheduling different lab subjects on different days)."
        )
        return {
            "success": False,
            "error_code": "UNSATISFIABLE_CONSTRAINTS",
            "message": "CANNOT GENERATE A VALID TIMETABLE WITH CURRENT CONSTRAINTS",
            "reason": detail,
            "entries": [],
        }

    best_solution.sort(
        key=lambda e: (
            str(e.get("department") or ""),
            int(e["semester"]),
            str(e["section"]),
            ALL_WEEK_DAYS.index(e["day"]),
            int(e["period_index"]),
        )
    )
    fresh_setup = {**setup_data, "sample_outdated": False}
    validation = validate_timetable(fresh_setup, best_solution, faculty_map, subjects_map, rooms_map)
    if not validation["valid"]:
        return {
            "success": False,
            "error_code": "VALIDATION_REJECTED",
            "message": "GENERATED TIMETABLE FAILED BACKEND VALIDATION",
            "reason": validation["errors"][0].get("reason", "Validation error occurred."),
            "validation": validation,
            "entries": [],
        }

    return {
        "success": True,
        "entries": best_solution,
        "validation": validation,
        "score": best_score,
        "message": (
            "ANOTHER VALID TIMETABLE HAS BEEN GENERATED SUCCESSFULLY."
            if exclude_signatures
            else "SAMPLE TIMETABLE GENERATED AND VALIDATED SUCCESSFULLY."
        ),
    }
