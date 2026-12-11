"""Python HTTP REST API server for College Automatic Timetable Generator."""

import argparse
import json
import os
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

# Ensure workspace root is on sys.path when invoked directly as `python3 backend/main.py`
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.constants import PERIOD_INDEX_TO_LABEL, VALID_LAB_PAIRS
from backend.database import Database
from backend.exporter import generate_excel_bytes, generate_pdf_bytes
from backend.timetable_generator import generate_timetable, timetable_signature
from backend.validator import (
    suggest_alternatives_for_entry,
    validate_inputs,
    validate_timetable,
)


class TimetableService:
    """Core service layer shared by HTTP handler and unit/integration tests."""

    def __init__(self, db_path: Optional[str] = None):
        self.db = Database(db_path) if db_path else Database()
        # Session memory of previous signatures per setup_id to cycle through alternatives cleanly
        self.seen_signatures: Dict[str, List[Tuple[Tuple[Any, ...], ...]]] = {}

    def _maps(self):
        faculty_list = self.db.list_faculty()
        subjects_list = self.db.list_subjects()
        rooms_list = self.db.list_rooms()
        return (
            {f["faculty_id"]: f for f in faculty_list},
            {int(s["id"]): s for s in subjects_list},
            {int(r["id"]): r for r in rooms_list},
        )

    def _maps_from_payload(
        self, payload: Dict[str, Any]
    ) -> Tuple[Dict[str, Dict[str, Any]], Dict[int, Dict[str, Any]], Dict[int, Dict[str, Any]]]:
        faculty_list = payload.get("faculty") or []
        subjects_list = payload.get("subjects") or []
        rooms_list = payload.get("rooms") or []
        return (
            {str(f["faculty_id"]): f for f in faculty_list},
            {int(s["id"]): s for s in subjects_list},
            {int(r["id"]): r for r in rooms_list},
        )

    def compute_validate_inputs(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        setup = payload.get("setup") or {}
        fac_map, subj_map, room_map = self._maps_from_payload(payload)
        return validate_inputs(setup, fac_map, subj_map, room_map)

    def compute_validate_timetable(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        setup = payload.get("setup") or {}
        entries = payload.get("entries") if payload.get("entries") is not None else (setup.get("entries") or [])
        fac_map, subj_map, room_map = self._maps_from_payload(payload)
        return validate_timetable(setup, entries, fac_map, subj_map, room_map)

    def compute_generate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        setup = payload.get("setup") or {}
        fac_map, subj_map, room_map = self._maps_from_payload(payload)
        res = generate_timetable(setup, fac_map, subj_map, room_map)
        if not res["success"]:
            return res
        sig_list = [list(item) for item in timetable_signature(res["entries"])]
        return {
            "success": True,
            "message": res["message"],
            "entries": res["entries"],
            "validation": res["validation"],
            "signature": sig_list,
        }

    def compute_edit_entry(self, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        setup = payload.get("setup") or {}
        fac_map, subj_map, room_map = self._maps_from_payload(payload)
        edit_req = payload.get("edit") or payload
        entries = [dict(e) for e in (setup.get("entries") or [])]

        sem = int(edit_req["semester"])
        sec = str(edit_req["section"]).strip()
        old_day = str(edit_req["old_day"])
        old_p = int(edit_req["old_period_index"])
        new_day = str(edit_req.get("new_day") or old_day)
        new_p = int(edit_req.get("new_period_index") if edit_req.get("new_period_index") is not None else old_p)

        target_idx = next(
            (
                i
                for i, e in enumerate(entries)
                if int(e["semester"]) == sem
                and str(e["section"]).strip() == sec
                and e["day"] == old_day
                and int(e["period_index"]) == old_p
            ),
            None,
        )
        if target_idx is None:
            return 404, {"error": "Target timetable entry not found."}

        target = entries[target_idx]
        new_fac_id = str(edit_req.get("new_faculty_id") or target["faculty_id"])
        new_room_id = int(edit_req["new_room_id"]) if edit_req.get("new_room_id") else target.get("room_id")

        if new_fac_id not in fac_map:
            return 400, {"error": f"Faculty '{new_fac_id}' does not exist."}
        if new_room_id is not None and int(new_room_id) not in room_map:
            return 400, {"error": f"Room ID '{new_room_id}' does not exist."}

        new_fac_name = fac_map[new_fac_id]["name"]
        new_room_name = room_map[int(new_room_id)]["name"] if new_room_id else ""

        is_lab_block = bool(target.get("is_lab")) and int(target.get("duration") or 1) == 2
        if is_lab_block:
            lab_sess_id = target.get("lab_session_id") or ""
            group_indices = [
                i
                for i, e in enumerate(entries)
                if int(e["semester"]) == sem
                and str(e["section"]).strip() == sec
                and e["day"] == old_day
                and int(e["subject_id"]) == int(target["subject_id"])
                and (
                    (lab_sess_id and e.get("lab_session_id") == lab_sess_id)
                    or abs(int(e["period_index"]) - old_p) <= 1
                )
            ]
            matching_pair = next((pair for pair in VALID_LAB_PAIRS if pair[0] == new_p or pair[1] == new_p), None)
            if not matching_pair:
                return 409, {
                    "valid": False,
                    "error": "A 2-hour lab session must start at Period 1 (9:00 AM), Period 3 (11:15 AM), or Period 5 (2:00 PM).",
                    "validation": {
                        "valid": False,
                        "total_errors": 1,
                        "errors": [{
                            "error_code": "LAB_BREAK_SPLIT",
                            "category": "Consecutive Lab Periods",
                            "message": "INVALID LAB TIME SLOT",
                            "reason": "Lab sessions occupy 2 consecutive periods and cannot cross morning break or lunch.",
                            "suggestion": "Choose 9:00–11:00 AM, 11:15 AM–1:15 PM, or 2:00–4:00 PM.",
                        }],
                        "warnings": [],
                    },
                    "suggestions": suggest_alternatives_for_entry(setup, entries, target, fac_map, subj_map, room_map),
                }
            if len(group_indices) == 2:
                group_indices.sort(key=lambda idx: int(entries[idx]["period_index"]))
                for offset, g_idx in enumerate(group_indices):
                    p_val = matching_pair[offset]
                    entries[g_idx]["day"] = new_day
                    entries[g_idx]["period_index"] = p_val
                    entries[g_idx]["slot_label"] = PERIOD_INDEX_TO_LABEL[p_val]
                    entries[g_idx]["faculty_id"] = new_fac_id
                    entries[g_idx]["faculty_name"] = new_fac_name
                    entries[g_idx]["room_id"] = int(new_room_id) if new_room_id else None
                    entries[g_idx]["room_name"] = new_room_name
                    entries[g_idx]["is_manual_edit"] = True
            else:
                entries[target_idx]["day"] = new_day
                entries[target_idx]["period_index"] = new_p
                entries[target_idx]["slot_label"] = PERIOD_INDEX_TO_LABEL.get(new_p, "")
                entries[target_idx]["faculty_id"] = new_fac_id
                entries[target_idx]["faculty_name"] = new_fac_name
                entries[target_idx]["room_id"] = int(new_room_id) if new_room_id else None
                entries[target_idx]["room_name"] = new_room_name
                entries[target_idx]["is_manual_edit"] = True
        else:
            entries[target_idx]["day"] = new_day
            entries[target_idx]["period_index"] = new_p
            entries[target_idx]["slot_label"] = PERIOD_INDEX_TO_LABEL.get(new_p, "")
            entries[target_idx]["faculty_id"] = new_fac_id
            entries[target_idx]["faculty_name"] = new_fac_name
            entries[target_idx]["room_id"] = int(new_room_id) if new_room_id else None
            entries[target_idx]["room_name"] = new_room_name
            entries[target_idx]["is_manual_edit"] = True

        validation = validate_timetable(setup, entries, fac_map, subj_map, room_map)
        if not validation["valid"]:
            suggestions = suggest_alternatives_for_entry(
                setup, setup.get("entries") or [], target, fac_map, subj_map, room_map
            )
            return 409, {
                "saved": False,
                "valid": False,
                "validation": validation,
                "suggestions": suggestions,
                "message": validation["errors"][0].get("message", "Conflict detected."),
            }

        return 200, {
            "saved": True,
            "valid": True,
            "entries": entries,
            "validation": validation,
            "message": "Manual timetable edit validated and saved.",
        }

    def compute_regenerate(self, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        setup = payload.get("setup") or {}
        mode = payload.get("mode")
        has_manual = bool(setup.get("has_manual_edits"))

        if has_manual and mode not in ("keep_manual", "discard_manual"):
            return 409, {
                "requires_manual_edit_decision": True,
                "message": "Your current sample timetable contains manual edits. Choose how to proceed before regenerating.",
                "options": ["keep_manual", "discard_manual"],
            }

        current_entries = setup.get("entries") or []
        if not current_entries:
            res = self.compute_generate(payload)
            return (200 if res.get("success") else 400), res

        fac_map, subj_map, room_map = self._maps_from_payload(payload)
        current_sig = timetable_signature(current_entries)

        setup_id = str(setup.get("id") or "stateless")
        seen_list = self.seen_signatures.setdefault(setup_id, [])
        for raw_sig in (payload.get("seen_signatures") or []):
            sig_t = tuple(tuple(item) for item in raw_sig)
            if sig_t not in seen_list:
                seen_list.append(sig_t)
        if current_sig not in seen_list:
            seen_list.append(current_sig)

        fixed_entries = (
            [dict(e) for e in current_entries if e.get("is_manual_edit")]
            if mode == "keep_manual"
            else []
        )

        exclude_set = set(seen_list)
        res = generate_timetable(
            setup,
            fac_map,
            subj_map,
            room_map,
            exclude_signatures=exclude_set,
            previous_entries=current_entries,
            fixed_entries=fixed_entries,
        )

        if not res.get("success") and len(exclude_set) > 1:
            res = generate_timetable(
                setup,
                fac_map,
                subj_map,
                room_map,
                exclude_signatures={current_sig},
                previous_entries=current_entries,
                fixed_entries=fixed_entries,
            )

        if not res.get("success"):
            current_validation = validate_timetable(setup, current_entries, fac_map, subj_map, room_map)
            return 200, {
                "regenerated": False,
                "same_as_current": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "entries": current_entries,
                "validation": current_validation,
            }

        new_entries = res["entries"]
        new_sig = timetable_signature(new_entries)
        if new_sig == current_sig:
            current_validation = validate_timetable(setup, current_entries, fac_map, subj_map, room_map)
            return 200, {
                "regenerated": False,
                "same_as_current": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "entries": current_entries,
                "validation": current_validation,
            }

        if mode == "keep_manual" and fixed_entries:
            fixed_keys = {
                (int(fe["semester"]), str(fe["section"]), str(fe["day"]), int(fe["period_index"]))
                for fe in fixed_entries
            }
            for ne in new_entries:
                if (int(ne["semester"]), str(ne["section"]), str(ne["day"]), int(ne["period_index"])) in fixed_keys:
                    ne["is_manual_edit"] = True

        seen_list.append(new_sig)
        return 200, {
            "regenerated": True,
            "same_as_current": False,
            "message": "ANOTHER VALID TIMETABLE HAS BEEN GENERATED SUCCESSFULLY.",
            "entries": new_entries,
            "has_manual_edits": (mode == "keep_manual" and len(fixed_entries) > 0),
            "clear_manual_edits": (mode != "keep_manual"),
            "validation": res["validation"],
        }

    def compute_confirm_check(self, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        setup = payload.get("setup") or {}
        if setup.get("sample_outdated"):
            return 409, {
                "confirmed": False,
                "error": "Sample timetable is OUTDATED because earlier inputs were modified. Please regenerate and validate a new sample first.",
            }
        entries = setup.get("entries") or []
        if not entries:
            return 400, {
                "confirmed": False,
                "error": "No generated sample timetable entries found to confirm.",
            }
        fac_map, subj_map, room_map = self._maps_from_payload(payload)
        validation = validate_timetable(setup, entries, fac_map, subj_map, room_map)
        if not validation["valid"]:
            return 409, {
                "confirmed": False,
                "error": "Cannot confirm final timetable: mandatory validation conflicts detected.",
                "validation": validation,
            }
        return 200, {
            "confirmed": True,
            "message": "TIMETABLE CONFIRMED AS FINAL SUCCESSFULLY.",
            "validation": validation,
            "workload": validation.get("workload_report") or [],
        }

    def validate_setup_inputs(self, setup_id: str) -> Dict[str, Any]:
        setup = self.db.get_setup(setup_id)
        if not setup:
            raise KeyError("Timetable setup not found.")
        fac_map, subj_map, room_map = self._maps()
        return validate_inputs(setup, fac_map, subj_map, room_map)

    def validate_setup_timetable(self, setup_id: str) -> Dict[str, Any]:
        setup = self.db.get_setup(setup_id)
        if not setup:
            raise KeyError("Timetable setup not found.")
        fac_map, subj_map, room_map = self._maps()
        return validate_timetable(setup, setup["entries"], fac_map, subj_map, room_map)

    def generate_sample(self, setup_id: str) -> Dict[str, Any]:
        setup = self.db.get_setup(setup_id)
        if not setup:
            raise KeyError("Timetable setup not found.")
        fac_map, subj_map, room_map = self._maps()
        res = generate_timetable(setup, fac_map, subj_map, room_map)
        if not res["success"]:
            return res
        updated = self.db.save_generated_entries(
            setup_id, res["entries"], has_manual_edits=False, clear_manual_edits=True
        )
        self.seen_signatures[setup_id] = [timetable_signature(res["entries"])]
        return {
            "success": True,
            "message": res["message"],
            "setup": updated,
            "validation": res["validation"],
        }

    def edit_entry(self, setup_id: str, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        setup = self.db.get_setup(setup_id)
        if not setup:
            raise KeyError("Timetable setup not found.")
        fac_map, subj_map, room_map = self._maps()

        sem = int(payload["semester"])
        sec = str(payload["section"]).strip()
        old_day = str(payload["old_day"])
        old_p = int(payload["old_period_index"])
        new_day = str(payload.get("new_day") or old_day)
        new_p = int(payload.get("new_period_index") if payload.get("new_period_index") is not None else old_p)

        entries = [dict(e) for e in setup["entries"]]
        target_idx = next(
            (
                i
                for i, e in enumerate(entries)
                if int(e["semester"]) == sem
                and str(e["section"]).strip() == sec
                and e["day"] == old_day
                and int(e["period_index"]) == old_p
            ),
            None,
        )
        if target_idx is None:
            return 404, {"error": "Target timetable entry not found."}

        target = entries[target_idx]
        new_fac_id = str(payload.get("new_faculty_id") or target["faculty_id"])
        new_room_id = int(payload["new_room_id"]) if payload.get("new_room_id") else target.get("room_id")

        if new_fac_id not in fac_map:
            return 400, {"error": f"Faculty '{new_fac_id}' does not exist."}
        if new_room_id is not None and int(new_room_id) not in room_map:
            return 400, {"error": f"Room ID '{new_room_id}' does not exist."}

        new_fac_name = fac_map[new_fac_id]["name"]
        new_room_name = room_map[int(new_room_id)]["name"] if new_room_id else ""

        # Identify whether moving a 2-period lab session
        is_lab_block = bool(target.get("is_lab")) and int(target.get("duration") or 1) == 2
        if is_lab_block:
            lab_sess_id = target.get("lab_session_id") or ""
            # Find matching indices in this lab session on old_day
            group_indices = [
                i
                for i, e in enumerate(entries)
                if int(e["semester"]) == sem
                and str(e["section"]).strip() == sec
                and e["day"] == old_day
                and int(e["subject_id"]) == int(target["subject_id"])
                and (
                    (lab_sess_id and e.get("lab_session_id") == lab_sess_id)
                    or abs(int(e["period_index"]) - old_p) <= 1
                )
            ]
            # Validate new_p starts a valid lab pair
            matching_pair = next((pair for pair in VALID_LAB_PAIRS if pair[0] == new_p or pair[1] == new_p), None)
            if not matching_pair:
                return 409, {
                    "valid": False,
                    "error": "A 2-hour lab session must start at Period 1 (9:00 AM), Period 3 (11:15 AM), or Period 5 (2:00 PM).",
                    "validation": {
                        "valid": False,
                        "total_errors": 1,
                        "errors": [{
                            "error_code": "LAB_BREAK_SPLIT",
                            "category": "Consecutive Lab Periods",
                            "message": "INVALID LAB TIME SLOT",
                            "reason": "Lab sessions occupy 2 consecutive periods and cannot cross morning break or lunch.",
                            "suggestion": "Choose 9:00–11:00 AM, 11:15 AM–1:15 PM, or 2:00–4:00 PM.",
                        }],
                        "warnings": [],
                    },
                    "suggestions": suggest_alternatives_for_entry(setup, entries, target, fac_map, subj_map, room_map),
                }
            if len(group_indices) == 2:
                group_indices.sort(key=lambda idx: int(entries[idx]["period_index"]))
                for offset, g_idx in enumerate(group_indices):
                    p_val = matching_pair[offset]
                    entries[g_idx]["day"] = new_day
                    entries[g_idx]["period_index"] = p_val
                    entries[g_idx]["slot_label"] = PERIOD_INDEX_TO_LABEL[p_val]
                    entries[g_idx]["faculty_id"] = new_fac_id
                    entries[g_idx]["faculty_name"] = new_fac_name
                    entries[g_idx]["room_id"] = int(new_room_id) if new_room_id else None
                    entries[g_idx]["room_name"] = new_room_name
                    entries[g_idx]["is_manual_edit"] = True
            else:
                entries[target_idx]["day"] = new_day
                entries[target_idx]["period_index"] = new_p
                entries[target_idx]["slot_label"] = PERIOD_INDEX_TO_LABEL.get(new_p, "")
                entries[target_idx]["faculty_id"] = new_fac_id
                entries[target_idx]["faculty_name"] = new_fac_name
                entries[target_idx]["room_id"] = int(new_room_id) if new_room_id else None
                entries[target_idx]["room_name"] = new_room_name
                entries[target_idx]["is_manual_edit"] = True
        else:
            entries[target_idx]["day"] = new_day
            entries[target_idx]["period_index"] = new_p
            entries[target_idx]["slot_label"] = PERIOD_INDEX_TO_LABEL.get(new_p, "")
            entries[target_idx]["faculty_id"] = new_fac_id
            entries[target_idx]["faculty_name"] = new_fac_name
            entries[target_idx]["room_id"] = int(new_room_id) if new_room_id else None
            entries[target_idx]["room_name"] = new_room_name
            entries[target_idx]["is_manual_edit"] = True

        # Check if new faculty/room differs from original setup assignment? Note: manual edit might change room or faculty!
        # Temporarily build setup copy with updated faculty/room for this assignment only if faculty/room changed in manual edit,
        # OR validate against original rules (note: if user explicitly changed faculty/room on a single period of a multi-hour subject,
        # validator still checks clashes, availability, room clashes, hours, lab continuity, separate lab days!).
        validation = validate_timetable(setup, entries, fac_map, subj_map, room_map)
        if not validation["valid"]:
            suggestions = suggest_alternatives_for_entry(setup, setup["entries"], target, fac_map, subj_map, room_map)
            return 409, {
                "saved": False,
                "valid": False,
                "validation": validation,
                "suggestions": suggestions,
                "message": validation["errors"][0].get("message", "Conflict detected."),
            }

        updated = self.db.record_manual_edit_entries(setup_id, entries)
        return 200, {
            "saved": True,
            "valid": True,
            "setup": updated,
            "validation": validation,
            "message": "Manual timetable edit validated and saved.",
        }

    def regenerate(self, setup_id: str, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        setup = self.db.get_setup(setup_id)
        if not setup:
            raise KeyError("Timetable setup not found.")

        mode = payload.get("mode")  # None | "keep_manual" | "discard_manual"
        has_manual = bool(setup.get("has_manual_edits"))

        if has_manual and mode not in ("keep_manual", "discard_manual"):
            return 409, {
                "requires_manual_edit_decision": True,
                "message": "Your current sample timetable contains manual edits. Choose how to proceed before regenerating.",
                "options": ["keep_manual", "discard_manual"],
            }

        current_entries = setup.get("entries") or []
        if not current_entries:
            res = self.generate_sample(setup_id)
            return (200 if res.get("success") else 400), res

        fac_map, subj_map, room_map = self._maps()
        current_sig = timetable_signature(current_entries)

        # Exclude current signature (plus any previously seen signatures in this cycle)
        seen_list = self.seen_signatures.setdefault(setup_id, [])
        if current_sig not in seen_list:
            seen_list.append(current_sig)

        fixed_entries = (
            [dict(e) for e in current_entries if e.get("is_manual_edit")]
            if mode == "keep_manual"
            else []
        )

        # First try excluding all seen signatures in this session so repeated clicks explore fresh arrangements
        exclude_set = set(seen_list)
        res = generate_timetable(
            setup,
            fac_map,
            subj_map,
            room_map,
            exclude_signatures=exclude_set,
            previous_entries=current_entries,
            fixed_entries=fixed_entries,
        )

        # If all seen signatures were exhausted (e.g., 2 valid solutions total and user clicked 3rd time),
        # retry excluding ONLY current_sig so it still finds a timetable different from the currently displayed one!
        if not res.get("success") and len(exclude_set) > 1:
            res = generate_timetable(
                setup,
                fac_map,
                subj_map,
                room_map,
                exclude_signatures={current_sig},
                previous_entries=current_entries,
                fixed_entries=fixed_entries,
            )

        if not res.get("success"):
            # Do NOT erase or replace current timetable! Retain current timetable and validation.
            current_validation = validate_timetable(setup, current_entries, fac_map, subj_map, room_map)
            return 200, {
                "regenerated": False,
                "same_as_current": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "setup": setup,
                "validation": current_validation,
            }

        new_entries = res["entries"]
        new_sig = timetable_signature(new_entries)
        if new_sig == current_sig:
            current_validation = validate_timetable(setup, current_entries, fac_map, subj_map, room_map)
            return 200, {
                "regenerated": False,
                "same_as_current": True,
                "message": "No different valid timetable arrangement was found. Your current timetable has been retained.",
                "setup": setup,
                "validation": current_validation,
            }

        # Preserve is_manual_edit flag on fixed_entries if keep_manual was chosen
        if mode == "keep_manual" and fixed_entries:
            fixed_keys = {
                (int(fe["semester"]), str(fe["section"]), str(fe["day"]), int(fe["period_index"]))
                for fe in fixed_entries
            }
            for ne in new_entries:
                if (int(ne["semester"]), str(ne["section"]), str(ne["day"]), int(ne["period_index"])) in fixed_keys:
                    ne["is_manual_edit"] = True

        updated = self.db.save_generated_entries(
            setup_id,
            new_entries,
            has_manual_edits=(mode == "keep_manual" and len(fixed_entries) > 0),
            clear_manual_edits=(mode != "keep_manual"),
        )
        seen_list.append(new_sig)
        return 200, {
            "regenerated": True,
            "same_as_current": False,
            "message": "ANOTHER VALID TIMETABLE HAS BEEN GENERATED SUCCESSFULLY.",
            "setup": updated,
            "validation": res["validation"],
        }

    def confirm_final(self, setup_id: str) -> Tuple[int, Dict[str, Any]]:
        setup = self.db.get_setup(setup_id)
        if not setup:
            raise KeyError("Timetable setup not found.")
        if setup.get("sample_outdated"):
            return 409, {
                "confirmed": False,
                "error": "Sample timetable is OUTDATED because earlier inputs were modified. Please regenerate and validate a new sample first.",
            }
        if not setup.get("entries"):
            return 400, {
                "confirmed": False,
                "error": "No generated sample timetable entries found to confirm.",
            }
        fac_map, subj_map, room_map = self._maps()
        validation = validate_timetable(setup, setup["entries"], fac_map, subj_map, room_map)
        if not validation["valid"]:
            return 409, {
                "confirmed": False,
                "error": "Cannot confirm final timetable: mandatory validation conflicts detected.",
                "validation": validation,
            }
        final_record = self.db.confirm_final_timetable(
            setup_id=setup_id,
            setup_snapshot=setup,
            entries=setup["entries"],
            validation=validation,
            workload=validation.get("workload_report") or [],
        )
        return 200, {
            "confirmed": True,
            "message": "TIMETABLE CONFIRMED AS FINAL SUCCESSFULLY.",
            "finalized": final_record,
        }


SERVICE = TimetableService()


class RequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Clean concise stdout logging
        sys.stdout.write(f"[py-api] {self.address_string()} - {format % args}\n")
        sys.stdout.flush()

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, content_type: str, filename: str, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        db = SERVICE.db

        try:
            if method == "GET" and path == "/api/health":
                return self._send_json(200, {"ok": True, "engine": "python-firebase-stateless"})

            if method == "GET" and path == "/api/schedule-config":
                return self._send_json(200, db.get_schedule_config())

            # ---- Stateless Compute Endpoints (for Firebase Firestore client) ----
            if method == "POST" and path == "/api/compute/validate-inputs":
                return self._send_json(200, SERVICE.compute_validate_inputs(self._read_json_body()))
            if method == "POST" and path == "/api/compute/validate-timetable":
                return self._send_json(200, SERVICE.compute_validate_timetable(self._read_json_body()))
            if method == "POST" and path == "/api/compute/generate":
                res = SERVICE.compute_generate(self._read_json_body())
                return self._send_json(200 if res.get("success") else 422, res)
            if method == "POST" and path == "/api/compute/edit-entry":
                status, res = SERVICE.compute_edit_entry(self._read_json_body())
                return self._send_json(status, res)
            if method == "POST" and path == "/api/compute/regenerate":
                status, res = SERVICE.compute_regenerate(self._read_json_body())
                return self._send_json(status, res)
            if method == "POST" and path == "/api/compute/confirm-check":
                status, res = SERVICE.compute_confirm_check(self._read_json_body())
                return self._send_json(status, res)
            if method == "POST" and path == "/api/compute/export/pdf":
                body = self._read_json_body()
                setup = body.get("setup") or {}
                entries = body.get("entries") if body.get("entries") is not None else (setup.get("entries") or [])
                workload = body.get("workload") or []
                is_sample = bool(body.get("is_sample", True))
                if not entries:
                    return self._send_json(400, {"error": "No timetable entries available to export."})
                dept_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", setup.get("department") or "Timetable")
                suffix = "SAMPLE" if is_sample else "FINAL"
                pdf = generate_pdf_bytes(setup, entries, workload, is_sample=is_sample)
                return self._send_bytes(200, "application/pdf", f"{dept_slug}_{suffix}_Timetable.pdf", pdf)
            if method == "POST" and path == "/api/compute/export/excel":
                body = self._read_json_body()
                setup = body.get("setup") or {}
                entries = body.get("entries") if body.get("entries") is not None else (setup.get("entries") or [])
                workload = body.get("workload") or []
                is_sample = bool(body.get("is_sample", True))
                if not entries:
                    return self._send_json(400, {"error": "No timetable entries available to export."})
                dept_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", setup.get("department") or "Timetable")
                suffix = "SAMPLE" if is_sample else "FINAL"
                xlsx = generate_excel_bytes(setup, entries, workload, is_sample=is_sample)
                return self._send_bytes(
                    200,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    f"{dept_slug}_{suffix}_Timetable.xlsx",
                    xlsx,
                )

            # ---- Departments ----
            if method == "GET" and path == "/api/departments":
                return self._send_json(200, db.list_departments())
            if method == "POST" and path == "/api/departments":
                body = self._read_json_body()
                return self._send_json(201, db.upsert_department(body.get("name", ""), body.get("code", "")))
            m = re.fullmatch(r"/api/departments/(\d+)", path)
            if m and method == "DELETE":
                return self._send_json(200, db.delete_department(int(m.group(1))))

            # ---- Rooms ----
            if method == "GET" and path == "/api/rooms":
                return self._send_json(200, db.list_rooms())
            if method == "POST" and path == "/api/rooms":
                return self._send_json(201, db.create_room(self._read_json_body()))
            m = re.fullmatch(r"/api/rooms/(\d+)", path)
            if m and method == "PUT":
                return self._send_json(200, db.update_room(int(m.group(1)), self._read_json_body()))
            if m and method == "DELETE":
                force = qs.get("force", ["false"])[0].lower() == "true"
                res = db.delete_room(int(m.group(1)), force=force)
                return self._send_json(409 if res.get("requires_confirmation") else 200, res)

            # ---- Faculty ----
            if method == "GET" and path == "/api/faculty":
                return self._send_json(200, db.list_faculty(qs.get("search", [""])[0]))
            if method == "POST" and path == "/api/faculty":
                res = db.create_faculty(self._read_json_body())
                if res.get("duplicate_warning"):
                    return self._send_json(409, res)
                return self._send_json(201, res["faculty"])
            m = re.fullmatch(r"/api/faculty/([^/]+)", path)
            if m:
                fac_id = unquote(m.group(1))
                if method == "PUT":
                    return self._send_json(200, db.update_faculty(fac_id, self._read_json_body()))
                if method == "DELETE":
                    force = qs.get("force", ["false"])[0].lower() == "true"
                    res = db.delete_faculty(fac_id, force=force)
                    return self._send_json(409 if res.get("requires_confirmation") else 200, res)

            # ---- Subjects ----
            if method == "GET" and path == "/api/subjects":
                return self._send_json(
                    200,
                    db.list_subjects(qs.get("search", [""])[0], qs.get("department", [""])[0]),
                )
            if method == "POST" and path == "/api/subjects":
                return self._send_json(201, db.create_subject(self._read_json_body()))
            m = re.fullmatch(r"/api/subjects/(\d+)", path)
            if m:
                subj_id = int(m.group(1))
                if method == "PUT":
                    return self._send_json(200, db.update_subject(subj_id, self._read_json_body()))
                if method == "DELETE":
                    force = qs.get("force", ["false"])[0].lower() == "true"
                    res = db.delete_subject(subj_id, force=force)
                    return self._send_json(409 if res.get("requires_confirmation") else 200, res)

            # ---- Timetable Setups ----
            if method == "GET" and path == "/api/setups":
                return self._send_json(200, db.list_setups())
            if method == "GET" and path == "/api/setups/latest":
                latest = db.get_latest_setup()
                return self._send_json(200, latest)
            if method == "POST" and path == "/api/setups/progress":
                saved = db.save_setup_progress(self._read_json_body())
                return self._send_json(200, saved)

            m = re.fullmatch(r"/api/setups/([^/]+)", path)
            if m and method == "GET":
                s = db.get_setup(unquote(m.group(1)))
                if not s:
                    return self._send_json(404, {"error": "Setup not found."})
                return self._send_json(200, s)

            m = re.fullmatch(r"/api/setups/([^/]+)/validate-inputs", path)
            if m and method == "POST":
                return self._send_json(200, SERVICE.validate_setup_inputs(unquote(m.group(1))))

            m = re.fullmatch(r"/api/setups/([^/]+)/generate", path)
            if m and method == "POST":
                res = SERVICE.generate_sample(unquote(m.group(1)))
                return self._send_json(200 if res.get("success") else 422, res)

            m = re.fullmatch(r"/api/setups/([^/]+)/validate", path)
            if m and method == "POST":
                return self._send_json(200, SERVICE.validate_setup_timetable(unquote(m.group(1))))

            m = re.fullmatch(r"/api/setups/([^/]+)/edit-entry", path)
            if m and method == "POST":
                status, res = SERVICE.edit_entry(unquote(m.group(1)), self._read_json_body())
                return self._send_json(status, res)

            m = re.fullmatch(r"/api/setups/([^/]+)/regenerate", path)
            if m and method == "POST":
                status, res = SERVICE.regenerate(unquote(m.group(1)), self._read_json_body())
                return self._send_json(status, res)

            m = re.fullmatch(r"/api/setups/([^/]+)/confirm", path)
            if m and method == "POST":
                status, res = SERVICE.confirm_final(unquote(m.group(1)))
                return self._send_json(status, res)

            m = re.fullmatch(r"/api/setups/([^/]+)/export/(pdf|excel)", path)
            if m and method == "GET":
                setup_id = unquote(m.group(1))
                fmt = m.group(2)
                setup = db.get_setup(setup_id)
                if not setup or not setup.get("entries"):
                    return self._send_json(400, {"error": "No sample timetable entries available to export."})
                fac_map, subj_map, room_map = SERVICE._maps()
                val = validate_timetable(setup, setup["entries"], fac_map, subj_map, room_map)
                dept_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", setup.get("department") or "Timetable")
                if fmt == "pdf":
                    pdf = generate_pdf_bytes(setup, setup["entries"], val.get("workload_report") or [], is_sample=True)
                    return self._send_bytes(200, "application/pdf", f"{dept_slug}_SAMPLE_Timetable.pdf", pdf)
                xlsx = generate_excel_bytes(setup, setup["entries"], val.get("workload_report") or [], is_sample=True)
                return self._send_bytes(
                    200,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    f"{dept_slug}_SAMPLE_Timetable.xlsx",
                    xlsx,
                )

            # ---- Finalized Timetables ----
            if method == "GET" and path == "/api/finalized":
                return self._send_json(200, db.list_finalized_timetables())
            m = re.fullmatch(r"/api/finalized/([^/]+)", path)
            if m and method == "GET":
                rec = db.get_finalized_timetable(unquote(m.group(1)))
                if not rec:
                    return self._send_json(404, {"error": "Finalized timetable not found."})
                return self._send_json(200, rec)

            m = re.fullmatch(r"/api/finalized/([^/]+)/export/(pdf|excel)", path)
            if m and method == "GET":
                final_id = unquote(m.group(1))
                fmt = m.group(2)
                rec = db.get_finalized_timetable(final_id)
                if not rec:
                    return self._send_json(404, {"error": "Finalized timetable not found."})
                dept_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", rec.get("department") or "Timetable")
                if fmt == "pdf":
                    pdf = generate_pdf_bytes(rec["setup_snapshot"], rec["entries"], rec.get("workload") or [], is_sample=False)
                    return self._send_bytes(200, "application/pdf", f"{dept_slug}_FINAL_Timetable.pdf", pdf)
                xlsx = generate_excel_bytes(rec["setup_snapshot"], rec["entries"], rec.get("workload") or [], is_sample=False)
                return self._send_bytes(
                    200,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    f"{dept_slug}_FINAL_Timetable.xlsx",
                    xlsx,
                )

            return self._send_json(404, {"error": f"Endpoint not found: {method} {path}"})
        except KeyError as exc:
            return self._send_json(404, {"error": str(exc)})
        except ValueError as exc:
            return self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            traceback.print_exc()
            return self._send_json(500, {"error": f"Server error: {exc}"})


def run_server(host: str = "127.0.0.1", port: int = 8001) -> None:
    server = ThreadingHTTPServer((host, port), RequestHandler)
    sys.stdout.write(f"[py-api] Listening on http://{host}:{port}\n")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    run_server(args.host, args.port)
