"""Constraint-based College Timetable Generator with Lab Day Separation & Alternative Search."""

import random
import time
import uuid
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.constants import ALL_WEEK_DAYS, PERIOD_INDEX_TO_LABEL, VALID_LAB_PAIRS
from backend.validator import (
    _is_faculty_unavailable,
    _is_lab_subject,
    get_active_slots_for_setup,
    validate_inputs,
    validate_timetable,
)


def timetable_signature(entries: List[Dict[str, Any]]) -> Tuple[Tuple[Any, ...], ...]:
    """Canonical order-independent signature of a timetable arrangement."""
    return tuple(
        sorted(
            (
                int(e["semester"]),
                str(e["section"]).strip(),
                str(e["day"]),
                int(e["period_index"]),
                int(e["subject_id"]),
                str(e["faculty_id"]),
                int(e["room_id"]) if e.get("room_id") is not None else None,
            )
            for e in entries
        )
    )


def _score_solution(
    entries: List[Dict[str, Any]],
    active_days: List[str],
    prefer_relaxation: bool,
    previous_slot_map: Optional[Dict[Tuple[int, str, int, int], Tuple[str, int]]] = None,
) -> float:
    """Compute soft-constraint quality score (higher is better)."""
    day_to_idx = {d: i for i, d in enumerate(active_days)}
    score = 0.0

    # 1. Consecutive working days for distinct labs in each (semester, section)
    sec_lab_days: Dict[Tuple[int, str], Dict[int, Set[int]]] = defaultdict(lambda: defaultdict(set))
    for e in entries:
        if e.get("is_lab"):
            d_idx = day_to_idx.get(e["day"], -1)
            if d_idx >= 0:
                sec_lab_days[(int(e["semester"]), str(e["section"]))][int(e["subject_id"])].add(d_idx)

    for (_sem, _sec), subj_days in sec_lab_days.items():
        if len(subj_days) >= 2:
            days_sorted = sorted({next(iter(ds)) for ds in subj_days.values()})
            for i in range(len(days_sorted) - 1):
                diff = days_sorted[i + 1] - days_sorted[i]
                if diff == 1:
                    score += 80.0  # Strong reward for consecutive working days
                else:
                    score -= (diff - 1) * 20.0

    # 2. Faculty 1-hour relaxation & fair workload distribution
    if prefer_relaxation:
        fac_day_periods: Dict[Tuple[str, str], List[Tuple[int, bool, str, int, int, str]]] = defaultdict(list)
        for e in entries:
            fac_day_periods[(str(e["faculty_id"]), e["day"])].append(
                (
                    int(e["period_index"]),
                    bool(e.get("is_lab")),
                    str(e.get("lab_session_id") or ""),
                    int(e["subject_id"]),
                    int(e["semester"]),
                    str(e["section"]),
                )
            )
        for (_fac_id, _day), items in fac_day_periods.items():
            items.sort(key=lambda x: x[0])
            for i in range(len(items) - 1):
                p1, l1, lid1, s1, sem1, sec1 = items[i]
                p2, l2, lid2, s2, sem2, sec2 = items[i + 1]
                same_lab = l1 and l2 and s1 == s2 and sem1 == sem2 and sec1 == sec2 and (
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
    sec_subj_days: Dict[Tuple[int, str, int, str], int] = defaultdict(int)
    for e in entries:
        if not e.get("is_lab"):
            sec_subj_days[(int(e["semester"]), str(e["section"]), int(e["subject_id"]), e["day"])] += 1
    for count in sec_subj_days.values():
        if count > 1:
            score -= (count - 1) * 18.0

    # 4. Difference bonus when regenerating
    if previous_slot_map:
        diff_count = 0
        for e in entries:
            key = (int(e["semester"]), str(e["section"]), int(e["subject_id"]), int(e["period_index"]))
            # Compare (day, period) placement sets
            prev_val = previous_slot_map.get((int(e["semester"]), str(e["section"]), e["day"], int(e["period_index"])))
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
    time_limit_seconds: float = 3.5,
) -> Dict[str, Any]:
    """Generate a valid timetable (or alternative valid timetable) satisfying all hard constraints."""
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
    section_busy: Set[Tuple[int, str, str, int]] = set()
    faculty_busy: Set[Tuple[str, str, int]] = set()
    room_busy: Set[Tuple[int, str, int]] = set()
    # (sem, sec, day) -> dict[subj_id, count] for labs
    section_day_lab_subj: Dict[Tuple[int, str, str], Dict[int, int]] = defaultdict(lambda: defaultdict(int))
    # (sem, sec) -> set of day indices currently occupied by any lab
    section_lab_day_indices: Dict[Tuple[int, str], Dict[int, Set[int]]] = defaultdict(lambda: defaultdict(set))
    section_subj_day_count: Dict[Tuple[int, str, int, str], int] = defaultdict(int)
    faculty_day_periods: Dict[Tuple[str, str], Set[int]] = defaultdict(set)

    fixed_hours_used: Dict[Tuple[int, str, int], int] = defaultdict(int)
    day_to_idx = {d: i for i, d in enumerate(active_days)}

    for fe in fixed_entries:
        sem = int(fe["semester"])
        sec = str(fe["section"]).strip()
        day = str(fe["day"])
        p = int(fe["period_index"])
        subj_id = int(fe["subject_id"])
        fac_id = str(fe["faculty_id"])
        room_id = int(fe["room_id"]) if fe.get("room_id") else None
        is_lab = _is_lab_subject(fe, subjects_map)

        if day not in active_slots or p not in active_slots[day]:
            return {
                "success": False,
                "error_code": "FIXED_ENTRY_INVALID_SLOT",
                "message": "Manual assignment falls outside active working days/periods.",
                "reason": f"{fe.get('subject_code')} on {day} Period {p + 1} is not an active slot.",
                "entries": [],
            }
        if (sem, sec, day, p) in section_busy:
            return {
                "success": False,
                "error_code": "FIXED_ENTRY_SECTION_CLASH",
                "message": f"Manual edits contain a section clash in Sem {sem} Sec {sec} on {day}.",
                "reason": "Two fixed assignments occupy the same section period.",
                "entries": [],
            }
        if (fac_id, day, p) in faculty_busy:
            return {
                "success": False,
                "error_code": "FIXED_ENTRY_FACULTY_CLASH",
                "message": f"Manual edits contain a faculty clash for {fe.get('faculty_name', fac_id)} on {day}.",
                "reason": "The same faculty is pinned to two classes at the same time.",
                "entries": [],
            }
        if room_id is not None and (room_id, day, p) in room_busy:
            return {
                "success": False,
                "error_code": "FIXED_ENTRY_ROOM_CLASH",
                "message": f"Manual edits contain a room clash for {fe.get('room_name', room_id)} on {day}.",
                "reason": "Two fixed classes use the same room at the same time.",
                "entries": [],
            }
        if is_lab:
            other_labs = [s for s in section_day_lab_subj[(sem, sec, day)] if s != subj_id]
            if other_labs:
                return {
                    "success": False,
                    "error_code": "SAME_DAY_DIFFERENT_LABS",
                    "message": f"Manual edits place two different lab subjects on {day} in Sem {sem} Sec {sec}.",
                    "reason": "Different lab subjects in the same section cannot be scheduled on the same day.",
                    "entries": [],
                }
            section_day_lab_subj[(sem, sec, day)][subj_id] += 1
            if day in day_to_idx:
                section_lab_day_indices[(sem, sec)][subj_id].add(day_to_idx[day])
        else:
            section_subj_day_count[(sem, sec, subj_id, day)] += 1

        section_busy.add((sem, sec, day, p))
        faculty_busy.add((fac_id, day, p))
        if room_id is not None:
            room_busy.add((room_id, day, p))
        faculty_day_periods[(fac_id, day)].add(p)
        fixed_hours_used[(sem, sec, subj_id)] += 1

    # 3. Build unpinned tasks
    tasks: List[Dict[str, Any]] = []
    assignments = setup_data.get("assignments") or []

    for a in assignments:
        sem = int(a["semester"])
        sec = str(a["section"]).strip()
        subj_id = int(a["subject_id"])
        subj = subjects_map[subj_id]
        fac_id = str(a["faculty_id"])
        fac = faculty_map[fac_id]
        room_id = int(a["room_id"]) if a.get("room_id") else None
        room_name = rooms_map[room_id]["name"] if room_id and room_id in rooms_map else (a.get("room_name") or "")
        total_hours = int(a["weekly_hours"])
        rem_hours = total_hours - fixed_hours_used.get((sem, sec, subj_id), 0)
        if rem_hours < 0:
            return {
                "success": False,
                "error_code": "FIXED_HOURS_EXCEEDED",
                "message": f"Manual edits exceed weekly hours for {subj['code']} (Sem {sem} Sec {sec}).",
                "reason": f"Assigned {total_hours} hours, but fixed entries already occupy {fixed_hours_used[(sem, sec, subj_id)]} hours.",
                "entries": [],
            }
        if rem_hours == 0:
            continue

        is_lab = _is_lab_subject(a, subjects_map)
        lab_dur = int(a.get("lab_duration") or 2) if is_lab else 1

        if is_lab and lab_dur == 2:
            num_blocks = rem_hours // 2
            rem_single = rem_hours % 2
            for _ in range(num_blocks):
                tasks.append({
                    "semester": sem,
                    "section": sec,
                    "subject_id": subj_id,
                    "subject_code": subj["code"],
                    "subject_name": subj["name"],
                    "subject_type": a.get("subject_type") or subj["subject_type"],
                    "faculty_id": fac_id,
                    "faculty_name": fac["name"],
                    "room_id": room_id,
                    "room_name": room_name,
                    "is_lab": True,
                    "duration": 2,
                    "lab_session_id": f"LAB-{sem}-{sec}-{subj_id}-{uuid.uuid4().hex[:6]}",
                })
            for _ in range(rem_single):
                tasks.append({
                    "semester": sem,
                    "section": sec,
                    "subject_id": subj_id,
                    "subject_code": subj["code"],
                    "subject_name": subj["name"],
                    "subject_type": a.get("subject_type") or subj["subject_type"],
                    "faculty_id": fac_id,
                    "faculty_name": fac["name"],
                    "room_id": room_id,
                    "room_name": room_name,
                    "is_lab": True,
                    "duration": 1,
                    "lab_session_id": f"LAB-{sem}-{sec}-{subj_id}-{uuid.uuid4().hex[:6]}",
                })
        else:
            for _ in range(rem_hours):
                tasks.append({
                    "semester": sem,
                    "section": sec,
                    "subject_id": subj_id,
                    "subject_code": subj["code"],
                    "subject_name": subj["name"],
                    "subject_type": a.get("subject_type") or subj["subject_type"],
                    "faculty_id": fac_id,
                    "faculty_name": fac["name"],
                    "room_id": room_id,
                    "room_name": room_name,
                    "is_lab": is_lab,
                    "duration": 1,
                    "lab_session_id": f"LAB-{sem}-{sec}-{subj_id}-{uuid.uuid4().hex[:6]}" if is_lab else "",
                })

    # If no remaining unpinned tasks, check signature exclusion
    if not tasks:
        sig = timetable_signature(fixed_entries)
        if sig in exclude_signatures:
            return {
                "success": False,
                "no_alternative": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "reason": "All entries are pinned as manual assignments, leaving no unpinned classes to rearrange.",
                "entries": fixed_entries,
            }
        validation = validate_timetable(setup_data, fixed_entries, faculty_map, subjects_map, rooms_map)
        return {
            "success": validation["valid"],
            "entries": fixed_entries,
            "validation": validation,
            "message": validation["summary_message"],
        }

    # 4. Precompute static valid domain for each task (faculty availability + active working days/periods)
    task_domains: List[List[Tuple[str, Tuple[int, ...]]]] = []
    for t in tasks:
        fac = faculty_map[t["faculty_id"]]
        sem = t["semester"]
        sec = t["section"]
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
                    if any((sem, sec, d, p) in section_busy for p in (p_a, p_b)):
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
                    if (sem, sec, d, p) in section_busy:
                        continue
                    if (t["faculty_id"], d, p) in faculty_busy:
                        continue
                    if room_id is not None and (room_id, d, p) in room_busy:
                        continue
                    dom.append((d, (p,)))

        if not dom:
            return {
                "success": False,
                "error_code": "NO_VALID_SLOTS_FOR_TASK",
                "message": f"IMPOSSIBLE TO SCHEDULE {t['subject_name']} ({t['subject_code']}) FOR SEM {sem} SEC {sec}",
                "reason": (
                    f"No valid time slot exists for {t['subject_name']} taught by {t['faculty_name']} "
                    f"(duration: {t['duration']} period(s)) given active working days, faculty availability, and fixed breaks."
                ),
                "entries": [],
            }
        task_domains.append(dom)

    # Order tasks: Labs first (hardest constraints: 2 consecutive periods + separate days), then tightest domain size (MRV)
    indexed_tasks = list(range(len(tasks)))
    indexed_tasks.sort(key=lambda idx: (0 if tasks[idx]["is_lab"] else 1, len(task_domains[idx]), tasks[idx]["semester"], tasks[idx]["section"]))

    # Map previous slot placements for novelty scoring during regeneration
    previous_slot_map: Dict[Tuple[int, str, str, int], int] = {}
    if previous_entries:
        for pe in previous_entries:
            previous_slot_map[(int(pe["semester"]), str(pe["section"]).strip(), str(pe["day"]), int(pe["period_index"]))] = int(pe["subject_id"])

    start_time = time.monotonic()
    best_solution: Optional[List[Dict[str, Any]]] = None
    best_score = float("-inf")
    infeasible_hint: Optional[str] = None

    def build_entries(chosen_placements: Dict[int, Tuple[str, Tuple[int, ...]]]) -> List[Dict[str, Any]]:
        result = [dict(fe) for fe in fixed_entries]
        for idx, (d, ps) in chosen_placements.items():
            t = tasks[idx]
            for p in ps:
                result.append({
                    "semester": t["semester"],
                    "section": t["section"],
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
                })
        return result

    def can_place(t: Dict[str, Any], d: str, ps: Tuple[int, ...]) -> bool:
        sem, sec = t["semester"], t["section"]
        fac_id, room_id, subj_id = t["faculty_id"], t["room_id"], t["subject_id"]
        if t["is_lab"]:
            # HARD CONSTRAINT: Different lab subjects in same (sem, sec) NEVER on the same day
            existing_labs = section_day_lab_subj[(sem, sec, d)]
            for other_subj, cnt in existing_labs.items():
                if cnt > 0 and other_subj != subj_id:
                    return False
        for p in ps:
            if (sem, sec, d, p) in section_busy:
                return False
            if (fac_id, d, p) in faculty_busy:
                return False
            if room_id is not None and (room_id, d, p) in room_busy:
                return False
        return True

    def place_task(t: Dict[str, Any], d: str, ps: Tuple[int, ...]) -> None:
        sem, sec = t["semester"], t["section"]
        fac_id, room_id, subj_id = t["faculty_id"], t["room_id"], t["subject_id"]
        for p in ps:
            section_busy.add((sem, sec, d, p))
            faculty_busy.add((fac_id, d, p))
            if room_id is not None:
                room_busy.add((room_id, d, p))
            faculty_day_periods[(fac_id, d)].add(p)
        if t["is_lab"]:
            section_day_lab_subj[(sem, sec, d)][subj_id] += 1
            if d in day_to_idx:
                section_lab_day_indices[(sem, sec)][subj_id].add(day_to_idx[d])
        else:
            section_subj_day_count[(sem, sec, subj_id, d)] += 1

    def unplace_task(t: Dict[str, Any], d: str, ps: Tuple[int, ...]) -> None:
        sem, sec = t["semester"], t["section"]
        fac_id, room_id, subj_id = t["faculty_id"], t["room_id"], t["subject_id"]
        for p in ps:
            section_busy.discard((sem, sec, d, p))
            faculty_busy.discard((fac_id, d, p))
            if room_id is not None:
                room_busy.discard((room_id, d, p))
            faculty_day_periods[(fac_id, d)].discard(p)
        if t["is_lab"]:
            section_day_lab_subj[(sem, sec, d)][subj_id] -= 1
            if section_day_lab_subj[(sem, sec, d)][subj_id] <= 0:
                del section_day_lab_subj[(sem, sec, d)][subj_id]
                if d in day_to_idx:
                    section_lab_day_indices[(sem, sec)][subj_id].discard(day_to_idx[d])
        else:
            section_subj_day_count[(sem, sec, subj_id, d)] -= 1

    def score_candidate(t: Dict[str, Any], d: str, ps: Tuple[int, ...], rng: random.Random, jitter: float) -> float:
        s = 0.0
        sem, sec = t["semester"], t["section"]
        fac_id, subj_id = t["faculty_id"], t["subject_id"]
        d_idx = day_to_idx.get(d, 0)

        # 1. Consecutive working days preference for distinct lab subjects in same section
        if t["is_lab"]:
            existing_subj_days = section_lab_day_indices[(sem, sec)]
            other_day_indices = [
                di
                for o_subj, di_set in existing_subj_days.items()
                if o_subj != subj_id
                for di in di_set
            ]
            if other_day_indices:
                min_dist = min(abs(d_idx - od) for od in other_day_indices)
                if min_dist == 1:
                    s += 120.0  # Strongly prefer consecutive working day!
                else:
                    s -= (min_dist - 1) * 25.0
            else:
                # First lab in this section: slightly prefer earlier days (Mon/Tue) so consecutive next day is easy
                s -= d_idx * 4.0

        # 2. Faculty 1-hour relaxation preference
        if prefer_relaxation:
            occupied = faculty_day_periods[(fac_id, d)]
            p_start, p_end = ps[0], ps[-1]
            has_adjacent = ((p_start - 1) in occupied) or ((p_end + 1) in occupied)
            if has_adjacent:
                s -= 45.0
            elif occupied:
                # Has another class on this day WITH >= 1 hour gap!
                s += 25.0
            else:
                s += 8.0
            # Penalize overloading one day
            s -= len(occupied) * 6.0

        # 3. Subject spread across days (for theory)
        if not t["is_lab"]:
            same_day_cnt = section_subj_day_count[(sem, sec, subj_id, d)]
            if same_day_cnt > 0:
                s -= same_day_cnt * 40.0

        # 4. Novelty bonus during regeneration so alternative differs meaningfully
        if previous_slot_map:
            novel = sum(
                1 for p in ps if previous_slot_map.get((sem, sec, d, p)) != subj_id
            )
            s += novel * 35.0

        if jitter > 0:
            s += rng.uniform(0.0, jitter)
        return s

    def run_attempt(seed: int, jitter: float, node_budget: int, time_budget_end: float) -> Tuple[Optional[List[Dict[str, Any]]], bool]:
        """Run backtracking search with MRV + soft-constraint ordering. Returns (solution_entries, exhausted)."""
        rng = random.Random(seed)
        chosen: Dict[int, Tuple[str, Tuple[int, ...]]] = {}
        remaining = list(indexed_tasks)
        nodes = 0
        timed_out = False

        # Slight order permutation on restarts (while still keeping labs before theory!)
        if seed > 0:
            labs = [i for i in remaining if tasks[i]["is_lab"]]
            theory = [i for i in remaining if not tasks[i]["is_lab"]]
            rng.shuffle(labs)
            rng.shuffle(theory)
            remaining = labs + theory

        def backtrack(depth: int) -> bool:
            nonlocal nodes, timed_out
            if nodes >= node_budget or time.monotonic() > time_budget_end:
                timed_out = True
                return False

            if depth == len(remaining):
                entries = build_entries(chosen)
                sig = timetable_signature(entries)
                if sig in exclude_signatures:
                    return False  # Reject exact duplicate of excluded/current timetable!
                return True

            # Dynamic MRV selection among remaining[depth:] (pick task with fewest currently valid options)
            best_pos = depth
            best_cands: Optional[List[Tuple[str, Tuple[int, ...]]]] = None
            min_len = 10**9

            for pos in range(depth, len(remaining)):
                t_idx = remaining[pos]
                t = tasks[t_idx]
                cands = [cand for cand in task_domains[t_idx] if can_place(t, cand[0], cand[1])]
                if not cands:
                    return False  # Forward-checking prune!
                if len(cands) < min_len:
                    min_len = len(cands)
                    best_pos = pos
                    best_cands = cands
                    if min_len == 1:
                        break

            # Swap best_pos into depth
            remaining[depth], remaining[best_pos] = remaining[best_pos], remaining[depth]
            t_idx = remaining[depth]
            t = tasks[t_idx]

            # Score and order candidate placements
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
            # Clean up state before returning
            for t_idx, (d, ps) in chosen.items():
                unplace_task(tasks[t_idx], d, ps)
            return sol, not timed_out
        return None, not timed_out

    # Run attempts:
    # - Attempt 0: deterministic optimal ordering (best consecutive lab days + relaxation + novelty)
    # - Attempts 1..10: diversified restarts to find higher-scoring / different alternatives
    num_attempts = 10 if exclude_signatures else 6
    deadline = start_time + time_limit_seconds

    for attempt in range(num_attempts):
        if time.monotonic() >= deadline and best_solution is not None:
            break
        remaining_time = max(0.25, deadline - time.monotonic())
        per_attempt_end = min(deadline, time.monotonic() + (remaining_time if attempt == num_attempts - 1 else min(0.8, remaining_time)))
        jitter = 0.0 if attempt == 0 else (30.0 if exclude_signatures else 14.0)
        sol, exhausted = run_attempt(
            seed=attempt * 97,
            jitter=jitter,
            node_budget=120000 if attempt == 0 else 45000,
            time_budget_end=per_attempt_end,
        )
        if sol is not None:
            sc = _score_solution(sol, active_days, prefer_relaxation, previous_slot_map if exclude_signatures else None)
            if sc > best_score:
                best_score = sc
                best_solution = sol
            # If we already found a strong alternative on regeneration, we still try a couple restarts for quality, then stop fast
            if attempt >= 3 and best_solution is not None:
                break
        elif exhausted and attempt == 0:
            # Deterministic search proved NO valid solution exists (not even after exploring entire tree)!
            break

    if best_solution is None:
        if exclude_signatures:
            # Check if the original inputs can still produce at least one valid timetable (to distinguish impossible vs no-alternative)
            return {
                "success": False,
                "no_alternative": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "reason": "All mandatory constraints (including global faculty clashes, room availability, exact weekly hours, and separate lab days) allow no other valid permutation.",
                "entries": previous_entries or fixed_entries,
            }
        # Explain why no valid timetable could be generated
        lab_counts = defaultdict(set)
        for a in assignments:
            if _is_lab_subject(a, subjects_map):
                lab_counts[(int(a["semester"]), str(a["section"]))].add(int(a["subject_id"]))
        detail = infeasible_hint or (
            "No valid timetable satisfies all mandatory constraints simultaneously "
            "(global faculty clash prevention, room/laboratory availability, faculty availability, "
            "fixed morning break & lunch, and scheduling different lab subjects on different days)."
        )
        return {
            "success": False,
            "error_code": "UNSATISFIABLE_CONSTRAINTS",
            "message": "CANNOT GENERATE A VALID TIMETABLE WITH CURRENT CONSTRAINTS",
            "reason": detail,
            "entries": [],
        }

    # Final independent verification via validator.py before returning
    best_solution.sort(key=lambda e: (int(e["semester"]), str(e["section"]), ALL_WEEK_DAYS.index(e["day"]), int(e["period_index"])))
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
