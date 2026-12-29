"""Comprehensive unit & integration test suite for Timetable Generator, Validator, Persistence & Regeneration."""

import os
import tempfile
import unittest
import io
import re
import zipfile
import zlib

from backend.database import Database
from backend.exporter import generate_excel_bytes, generate_pdf_bytes
from backend.main import TimetableService
from backend.timetable_generator import generate_timetable, timetable_signature
from backend.validator import validate_inputs, validate_timetable


class TimetableSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = TimetableService()
        self.db = self.service.db

    def tearDown(self) -> None:
        pass

    def _seed_base_entities(self):
        f1 = self.db.create_faculty({"faculty_id": "FAC01", "name": "Prof. Asha", "department": "CSE"})["faculty"]
        f2 = self.db.create_faculty({"faculty_id": "FAC02", "name": "Prof. Kiran", "department": "CSE"})["faculty"]
        f3 = self.db.create_faculty({"faculty_id": "FAC03", "name": "Prof. Meera", "department": "CSE"})["faculty"]

        s_dsa = self.db.create_subject({"code": "CS301", "name": "DSA", "department": "CSE", "semester": 3, "subject_type": "Theory", "default_weekly_hours": 3})
        s_dbms = self.db.create_subject({"code": "CS302", "name": "DBMS", "department": "CSE", "semester": 3, "subject_type": "Theory", "default_weekly_hours": 3})
        s_dsa_lab = self.db.create_subject({"code": "CSL31", "name": "DSA Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})
        s_web_lab = self.db.create_subject({"code": "CSL32", "name": "Web Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})
        s_dbms_lab = self.db.create_subject({"code": "CSL33", "name": "DBMS Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})

        r1 = self.db.create_room({"name": "LH-101", "room_type": "Classroom", "department": "CSE"})
        r2 = self.db.create_room({"name": "LH-102", "room_type": "Classroom", "department": "CSE"})
        lab1 = self.db.create_room({"name": "Lab-A", "room_type": "Laboratory", "department": "CSE"})
        lab2 = self.db.create_room({"name": "Lab-B", "room_type": "Laboratory", "department": "CSE"})
        return {
            "f1": f1, "f2": f2, "f3": f3,
            "s_dsa": s_dsa, "s_dbms": s_dbms,
            "s_dsa_lab": s_dsa_lab, "s_web_lab": s_web_lab, "s_dbms_lab": s_dbms_lab,
            "r1": r1, "r2": r2, "lab1": lab1, "lab2": lab2,
        }

    # ---------------- NEW REQUIREMENT 1: SEPARATE LAB DAYS ----------------
    def test_01_two_different_labs_same_section_never_on_same_day_validator(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab2"]["id"], "lab_duration": 2},
            ],
        })
        # Deliberately put BOTH labs on Monday!
        bad_entries = [
            {"semester": 3, "section": "A", "day": "Monday", "period_index": 0, "subject_id": d["s_dsa_lab"]["id"], "subject_code": "CSL31", "subject_name": "DSA Lab", "subject_type": "Lab", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["lab1"]["id"], "room_name": "Lab-A", "is_lab": True, "duration": 2, "lab_session_id": "L1"},
            {"semester": 3, "section": "A", "day": "Monday", "period_index": 1, "subject_id": d["s_dsa_lab"]["id"], "subject_code": "CSL31", "subject_name": "DSA Lab", "subject_type": "Lab", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["lab1"]["id"], "room_name": "Lab-A", "is_lab": True, "duration": 2, "lab_session_id": "L1"},
            {"semester": 3, "section": "A", "day": "Monday", "period_index": 2, "subject_id": d["s_web_lab"]["id"], "subject_code": "CSL32", "subject_name": "Web Lab", "subject_type": "Lab", "faculty_id": "FAC02", "faculty_name": "Prof. Kiran", "room_id": d["lab2"]["id"], "room_name": "Lab-B", "is_lab": True, "duration": 2, "lab_session_id": "L2"},
            {"semester": 3, "section": "A", "day": "Monday", "period_index": 3, "subject_id": d["s_web_lab"]["id"], "subject_code": "CSL32", "subject_name": "Web Lab", "subject_type": "Lab", "faculty_id": "FAC02", "faculty_name": "Prof. Kiran", "room_id": d["lab2"]["id"], "room_name": "Lab-B", "is_lab": True, "duration": 2, "lab_session_id": "L2"},
        ]
        fac_map, subj_map, room_map = self.service._maps()
        res = validate_timetable(setup, bad_entries, fac_map, subj_map, room_map)
        self.assertFalse(res["valid"])
        codes = [e["error_code"] for e in res["errors"]]
        self.assertIn("SAME_DAY_DIFFERENT_LABS", codes)

    def test_02_two_consecutive_periods_same_lab_allowed(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2},
            ],
        })
        entries = [
            {"semester": 3, "section": "A", "day": "Monday", "period_index": 0, "subject_id": d["s_dsa_lab"]["id"], "subject_code": "CSL31", "subject_name": "DSA Lab", "subject_type": "Lab", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["lab1"]["id"], "room_name": "Lab-A", "is_lab": True, "duration": 2, "lab_session_id": "L1"},
            {"semester": 3, "section": "A", "day": "Monday", "period_index": 1, "subject_id": d["s_dsa_lab"]["id"], "subject_code": "CSL31", "subject_name": "DSA Lab", "subject_type": "Lab", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["lab1"]["id"], "room_name": "Lab-A", "is_lab": True, "duration": 2, "lab_session_id": "L1"},
        ]
        fac_map, subj_map, room_map = self.service._maps()
        res = validate_timetable(setup, entries, fac_map, subj_map, room_map)
        self.assertTrue(res["valid"], f"Expected valid but got: {res['errors']}")

    def test_03_three_different_labs_distributed_across_different_days(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab2"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_dbms_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC03", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        res = self.service.generate_sample(setup["id"])
        self.assertTrue(res["success"], res)
        self.assertTrue(res["validation"]["valid"])
        lab_days = {}
        for e in res["setup"]["entries"]:
            if e["is_lab"]:
                lab_days.setdefault(e["subject_id"], set()).add(e["day"])
        # 3 distinct labs -> 3 distinct days!
        all_days_used = [next(iter(days)) for days in lab_days.values()]
        self.assertEqual(len(set(all_days_used)), 3)

    def test_04_consecutive_working_days_preferred_for_labs_and_fallback_when_blocked(self):
        d = self._seed_base_entities()
        # Case A: Unconstrained -> should prefer consecutive working days (e.g., Mon+Tue or Tue+Wed, diff == 1)
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab2"]["id"], "lab_duration": 2},
            ],
        })
        res = self.service.generate_sample(setup["id"])
        self.assertTrue(res["success"])
        day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
        lab_day_indices = sorted({day_order.index(e["day"]) for e in res["setup"]["entries"] if e["is_lab"]})
        self.assertEqual(len(lab_day_indices), 2)
        self.assertEqual(lab_day_indices[1] - lab_day_indices[0], 1)

        # Case B: Consecutive days blocked (FAC01 only Monday, FAC02 only Thursday) -> still succeeds on Mon & Thu!
        self.db.update_faculty("FAC01", {"available_days": ["Monday"]})
        self.db.update_faculty("FAC02", {"available_days": ["Thursday"]})
        res_fallback = self.service.generate_sample(setup["id"])
        self.assertTrue(res_fallback["success"], res_fallback)
        self.assertTrue(res_fallback["validation"]["valid"])
        days_used = {e["day"] for e in res_fallback["setup"]["entries"] if e["is_lab"]}
        self.assertEqual(days_used, {"Monday", "Thursday"})

    def test_05_impossible_more_labs_than_working_days_explains_reason(self):
        d = self._seed_base_entities()
        l4 = self.db.create_subject({"code": "CSL34", "name": "OS Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})
        l5 = self.db.create_subject({"code": "CSL35", "name": "CN Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})
        l6 = self.db.create_subject({"code": "CSL36", "name": "AI Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            "saturday_enabled": False,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab2"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_dbms_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC03", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": l4["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab2"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": l5["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": l6["id"], "weekly_hours": 2, "faculty_id": "FAC03", "room_id": d["lab2"]["id"], "lab_duration": 2},
            ],
        })
        res = self.service.generate_sample(setup["id"])
        self.assertFalse(res["success"])
        self.assertEqual(res["error_code"], "DIFFERENT_LAB_DAYS_IMPOSSIBLE")
        self.assertIn("different lab subjects", res["reason"].lower())

    # ---------------- NEW REQUIREMENT 2: REGENERATE TIMETABLE ----------------
    def test_06_regenerate_produces_different_valid_timetable_when_alternative_exists(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "A", "subject_id": d["s_dbms"]["id"], "weekly_hours": 3, "faculty_id": "FAC02", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab2"]["id"], "lab_duration": 2},
            ],
        })
        first = self.service.generate_sample(setup["id"])
        self.assertTrue(first["success"])
        sig1 = timetable_signature(first["setup"]["entries"])

        status, regen = self.service.regenerate(setup["id"], {})
        self.assertEqual(status, 200)
        self.assertTrue(regen["regenerated"])
        self.assertEqual(regen["message"], "ANOTHER VALID TIMETABLE HAS BEEN GENERATED SUCCESSFULLY.")
        self.assertTrue(regen["validation"]["valid"])
        sig2 = timetable_signature(regen["setup"]["entries"])
        self.assertNotEqual(sig1, sig2)

    def test_07_regenerate_retains_current_timetable_when_no_alternative_exists(self):
        d = self._seed_base_entities()
        # Constrain FAC01 to ONLY Monday Period 0 (9:00-10:00) for a 1-hour subject -> literally 1 possible arrangement!
        self.db.update_faculty("FAC01", {"available_days": ["Monday"], "available_periods": [0]})
        s_one = self.db.create_subject({"code": "CS101", "name": "Intro", "department": "CSE", "semester": 1, "subject_type": "Theory", "default_weekly_hours": 1})
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [1],
            "sections": {"1": ["A"]},
            "assignments": [
                {"semester": 1, "section": "A", "subject_id": s_one["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        first = self.service.generate_sample(setup["id"])
        self.assertTrue(first["success"])
        sig1 = timetable_signature(first["setup"]["entries"])

        status, regen = self.service.regenerate(setup["id"], {})
        self.assertEqual(status, 200)
        self.assertFalse(regen["regenerated"])
        self.assertTrue(regen["same_as_current"])
        self.assertEqual(regen["message"], "No different valid timetable arrangement was found. Your current timetable has been retained.")
        sig_after = timetable_signature(self.db.get_setup(setup["id"])["entries"])
        self.assertEqual(sig1, sig_after)

    def test_08_regenerate_with_manual_edits_asks_confirmation_and_supports_both_modes(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "A", "subject_id": d["s_dbms"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["r1"]["id"]},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])
        entries = gen["setup"]["entries"]
        target = entries[0]

        # Find an empty slot to manually move target into
        occupied = {(e["day"], e["period_index"]) for e in entries}
        empty_day, empty_p = next(
            (day, p)
            for day in ["Friday", "Thursday", "Wednesday", "Tuesday", "Monday"]
            for p in range(6)
            if (day, p) not in occupied
        )
        edit_status, edit_res = self.service.edit_entry(setup["id"], {
            "semester": target["semester"],
            "section": target["section"],
            "old_day": target["day"],
            "old_period_index": target["period_index"],
            "new_day": empty_day,
            "new_period_index": empty_p,
        })
        self.assertEqual(edit_status, 200, edit_res)
        self.assertTrue(self.db.get_setup(setup["id"])["has_manual_edits"])

        # 1. Calling regenerate WITHOUT explicit mode must NOT discard manual edits -> returns 409 decision prompt
        st_ask, res_ask = self.service.regenerate(setup["id"], {})
        self.assertEqual(st_ask, 409)
        self.assertTrue(res_ask["requires_manual_edit_decision"])

        # 2. Choosing keep_manual must keep the manually edited slot fixed and produce another valid arrangement
        st_keep, res_keep = self.service.regenerate(setup["id"], {"mode": "keep_manual"})
        self.assertEqual(st_keep, 200)
        self.assertTrue(res_keep["regenerated"], res_keep)
        self.assertTrue(res_keep["validation"]["valid"])
        kept_entries = res_keep["setup"]["entries"]
        self.assertTrue(
            any(
                e["day"] == empty_day and e["period_index"] == empty_p and e["subject_id"] == target["subject_id"] and e["is_manual_edit"]
                for e in kept_entries
            )
        )

        # 3. Choosing discard_manual clears manual edits and generates a fresh alternative
        st_disc, res_disc = self.service.regenerate(setup["id"], {"mode": "discard_manual"})
        self.assertEqual(st_disc, 200)
        self.assertTrue(res_disc["regenerated"])
        self.assertFalse(res_disc["setup"]["has_manual_edits"])

    # ---------------- CORE MANDATORY CONSTRAINTS & VALIDATOR ----------------
    def test_09_global_faculty_clash_across_semesters_sections_and_labs(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [2, 4],
            "sections": {"2": ["A"], "4": ["B"]},
            "assignments": [
                {"semester": 2, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 4, "section": "B", "subject_id": d["s_dbms"]["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r2"]["id"]},
            ],
        })
        fac_map, subj_map, room_map = self.service._maps()

        # Overlapping assignment for FAC01 across Sem 2 Sec A & Sem 4 Sec B
        clash_entries = [
            {"semester": 2, "section": "A", "day": "Monday", "period_index": 0, "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101", "is_lab": False},
            {"semester": 4, "section": "B", "day": "Monday", "period_index": 0, "subject_id": d["s_dbms"]["id"], "subject_code": "CS302", "subject_name": "DBMS", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r2"]["id"], "room_name": "LH-102", "is_lab": False},
        ]
        val = validate_timetable(setup, clash_entries, fac_map, subj_map, room_map)
        self.assertFalse(val["valid"])
        self.assertIn("FACULTY_CLASH", [e["error_code"] for e in val["errors"]])

        # Generator must resolve global clash automatically and provide 1-hr relaxation when possible
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])
        self.assertTrue(gen["validation"]["valid"])

    def test_10_all_mandatory_validator_checks(self):
        d = self._seed_base_entities()
        self.db.update_faculty("FAC01", {"unavailable_slots": ["Tuesday:0"]})
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A", "B"]},
            "saturday_enabled": False,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "B", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab1"]["id"], "lab_duration": 2},
            ],
        })
        fac_map, subj_map, room_map = self.service._maps()

        # Section clash, Room clash, Sunday, Morning Break, Lunch, Saturday disabled, Unavailable slot, Nonconsecutive lab across break
        bad = [
            {"semester": 3, "section": "A", "day": "Sunday", "period_index": 0, "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101"},
            {"semester": 3, "section": "A", "day": "Monday", "period_index": None, "slot_label": "11:00–11:15 AM", "slot_type": "break", "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101"},
            {"semester": 3, "section": "A", "day": "Monday", "period_index": None, "slot_label": "1:15–2:00 PM", "slot_type": "lunch", "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101"},
            {"semester": 3, "section": "A", "day": "Saturday", "period_index": 0, "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101"},
            {"semester": 3, "section": "A", "day": "Tuesday", "period_index": 0, "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101"},
            # Lab split across 11:00-11:15 morning break (period 1 and 2)
            {"semester": 3, "section": "B", "day": "Wednesday", "period_index": 1, "subject_id": d["s_dsa_lab"]["id"], "subject_code": "CSL31", "subject_name": "DSA Lab", "subject_type": "Lab", "faculty_id": "FAC02", "faculty_name": "Prof. Kiran", "room_id": d["lab1"]["id"], "room_name": "Lab-A", "is_lab": True},
            {"semester": 3, "section": "B", "day": "Wednesday", "period_index": 2, "subject_id": d["s_dsa_lab"]["id"], "subject_code": "CSL31", "subject_name": "DSA Lab", "subject_type": "Lab", "faculty_id": "FAC02", "faculty_name": "Prof. Kiran", "room_id": d["lab1"]["id"], "room_name": "Lab-A", "is_lab": True},
        ]
        val = validate_timetable(setup, bad, fac_map, subj_map, room_map)
        codes = {e["error_code"] for e in val["errors"]}
        self.assertIn("SUNDAY_CLASS_FORBIDDEN", codes)
        self.assertIn("BREAK_VIOLATION", codes)
        self.assertIn("LUNCH_VIOLATION", codes)
        self.assertIn("SATURDAY_NOT_ENABLED", codes)
        self.assertIn("FACULTY_UNAVAILABLE", codes)
        self.assertIn("LAB_BREAK_SPLIT", codes)

    def test_11_faculty_relaxation_soft_constraint_and_workload_report(self):
        d = self._seed_base_entities()
        # Constrain FAC01 to Monday periods 0 and 1 only -> forced consecutive teaching periods (must STILL succeed!)
        self.db.update_faculty("FAC01", {"available_days": ["Monday"], "available_periods": [0, 1]})
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "prefer_relaxation": True,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "A", "subject_id": d["s_dbms"]["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])
        self.assertTrue(gen["validation"]["valid"])
        self.assertGreater(len(gen["validation"]["warnings"]), 0)
        self.assertEqual(gen["validation"]["warnings"][0]["error_code"], "FACULTY_RELAXATION_NOT_MET")
        wl = gen["validation"]["workload_report"][0]
        self.assertEqual(wl["total_weekly_hours"], 2)
        self.assertEqual(wl["consecutive_teaching_periods"], 1)

    def test_12_persistence_resume_outdated_confirm_and_exports(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "college_name": "National Engineering College",
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "current_step": 10,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab1"]["id"], "lab_duration": 2},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])

        # Retrieve latest setup
        latest = self.db.get_latest_setup()
        self.assertEqual(latest["current_step"], 10)
        self.assertEqual(len(latest["entries"]), 4)

        # Modify setup input -> marks sample OUTDATED and blocks confirmation
        self.db.save_setup_progress({"id": setup["id"], "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday"]})
        st_outdated, res_outdated = self.service.confirm_final(setup["id"])
        self.assertEqual(st_outdated, 409)
        self.assertFalse(res_outdated["confirmed"])

        # Regenerate fresh valid sample and confirm final
        gen2 = self.service.generate_sample(setup["id"])
        self.assertTrue(gen2["success"])
        st_conf, res_conf = self.service.confirm_final(setup["id"])
        self.assertEqual(st_conf, 200)
        self.assertTrue(res_conf["confirmed"])

        # Cannot delete faculty used in finalized timetable
        with self.assertRaises(ValueError):
            self.db.delete_faculty("FAC01", force=True)

        # Export valid PDF and valid XLSX
        final_rec = res_conf["finalized"]
        pdf_bytes = generate_pdf_bytes(final_rec["setup_snapshot"], final_rec["entries"], final_rec["workload"], is_sample=False)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf_bytes)

        xlsx_bytes = generate_excel_bytes(final_rec["setup_snapshot"], final_rec["entries"], final_rec["workload"], is_sample=False)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            names = zf.namelist()
            self.assertIn("xl/workbook.xml", names)
            self.assertIn("xl/worksheets/sheet1.xml", names)

    def test_13_optional_subject_code_generation_validation_and_exports(self):
        d = self._seed_base_entities()
        # Create two different subjects in the same department with empty subject codes
        opt1 = self.db.create_subject({"code": "", "name": "Cloud Computing", "department": "CSE", "semester": 3, "subject_type": "Theory", "default_weekly_hours": 2})
        opt2 = self.db.create_subject({"name": "Operating Systems Lab", "department": "CSE", "semester": 3, "subject_type": "Lab", "default_weekly_hours": 2})
        self.assertEqual(opt1["code"], "")
        self.assertEqual(opt2["code"], "")

        # Non-empty duplicate codes in the same department must still be rejected
        with self.assertRaises(ValueError):
            self.db.create_subject({"code": "CS301", "name": "Duplicate Code Subject", "department": "CSE", "semester": 3, "subject_type": "Theory"})

        setup = self.db.save_setup_progress({
            "college_name": "National Engineering College",
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": opt1["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"semester": 3, "section": "A", "subject_id": opt2["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab1"]["id"], "lab_duration": 2},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"])

        pdf_bytes = generate_pdf_bytes(gen["setup"], gen["setup"]["entries"], gen["validation"]["workload_report"], is_sample=True)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        xlsx_bytes = generate_excel_bytes(gen["setup"], gen["setup"]["entries"], gen["validation"]["workload_report"], is_sample=True)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())

    def test_14_stateless_compute_endpoints_for_firebase(self):
        d = self._seed_base_entities()
        setup = {
            "id": "fb-setup-1",
            "college_name": "Firebase Engineering College",
            "department": "CSE",
            "semester_group": "odd",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            "saturday_enabled": False,
            "saturday_periods": [0, 1, 2, 3],
            "prefer_relaxation": True,
            "current_step": 11,
            "status": "draft",
            "sample_outdated": False,
            "has_manual_edits": False,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "lab_duration": 1},
                {"semester": 3, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab1"]["id"], "lab_duration": 2},
                {"semester": 3, "section": "A", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC03", "room_id": d["lab2"]["id"], "lab_duration": 2},
            ],
            "entries": [],
        }
        payload = {
            "setup": setup,
            "faculty": self.db.list_faculty(),
            "subjects": self.db.list_subjects(),
            "rooms": self.db.list_rooms(),
        }
        val_in = self.service.compute_validate_inputs(payload)
        self.assertTrue(val_in["valid"], val_in)

        gen = self.service.compute_generate(payload)
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"])
        setup["entries"] = gen["entries"]

        status_regen, regen = self.service.compute_regenerate({**payload, "setup": setup})
        self.assertEqual(status_regen, 200)
        self.assertTrue(regen["regenerated"])
        setup["entries"] = regen["entries"]

        status_conf, conf = self.service.compute_confirm_check({**payload, "setup": setup})
        self.assertEqual(status_conf, 200)
        self.assertTrue(conf["confirmed"])

    def test_15_saving_unchanged_assignments_preserves_valid_sample_timetable(self):
        d = self._seed_base_entities()
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "current_step": 10,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])
        self.assertFalse(gen["setup"]["sample_outdated"])

        # Saving identical assignments & navigating steps must NOT mark sample_outdated=True
        updated = self.db.save_setup_progress({
            "id": setup["id"],
            "current_step": 9,
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        self.assertFalse(updated["sample_outdated"])

    # ---------------- MULTI-DEPARTMENT & MERGED ELECTIVES ----------------
    def test_16_multi_dept_same_section_names_do_not_collide(self):
        d = self._seed_base_entities()
        s_ece = self.db.create_subject({"code": "EC501", "name": "DSP", "department": "ECE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 3})
        setup = self.db.save_setup_progress({
            "college_name": "Multi-Dept Engineering College",
            "department": "CSE, ECE",
            "departments": ["CSE", "ECE"],
            "semesters": [5],
            "sections": {"5": ["A"]},
            "sections_by_dept": {"CSE": {"5": ["A"]}, "ECE": {"5": ["A"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"department": "ECE", "semester": 5, "section": "A", "subject_id": s_ece["id"], "weekly_hours": 1, "faculty_id": "FAC02", "room_id": d["r2"]["id"]},
            ],
        })
        # Put both CSE 5-A and ECE 5-A at the exact same time with different faculty/rooms -> MUST be valid!
        entries = [
            {"department": "CSE", "semester": 5, "section": "A", "day": "Monday", "period_index": 0, "subject_id": d["s_dsa"]["id"], "subject_code": "CS301", "subject_name": "DSA", "subject_type": "Theory", "faculty_id": "FAC01", "faculty_name": "Prof. Asha", "room_id": d["r1"]["id"], "room_name": "LH-101", "is_lab": False},
            {"department": "ECE", "semester": 5, "section": "A", "day": "Monday", "period_index": 0, "subject_id": s_ece["id"], "subject_code": "EC501", "subject_name": "DSP", "subject_type": "Theory", "faculty_id": "FAC02", "faculty_name": "Prof. Kiran", "room_id": d["r2"]["id"], "room_name": "LH-102", "is_lab": False},
        ]
        fac_map, subj_map, room_map = self.service._maps()
        val = validate_timetable(setup, entries, fac_map, subj_map, room_map)
        self.assertTrue(val["valid"], f"Expected cross-dept same section names valid, got: {val['errors']}")

    def test_17_cross_dept_merged_elective_schedules_together_and_single_counts_workload(self):
        d = self._seed_base_entities()
        s_oe = self.db.create_subject({"code": "OE501", "name": "Cloud Elective", "department": "CSE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 3})
        setup = self.db.save_setup_progress({
            "college_name": "Multi-Dept College",
            "department": "CSE, ECE",
            "departments": ["CSE", "ECE"],
            "semesters": [5],
            "sections": {"5": ["S", "E"]},
            "sections_by_dept": {"CSE": {"5": ["S"]}, "ECE": {"5": ["E"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "S", "subject_id": s_oe["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-OE1", "merge_group_label": "CSE 5-S + ECE 5-E"},
                {"department": "ECE", "semester": 5, "section": "E", "subject_id": s_oe["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-OE1", "merge_group_label": "CSE 5-S + ECE 5-E"},
                {"department": "CSE", "semester": 5, "section": "S", "subject_id": d["s_dsa"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["r2"]["id"]},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"], gen["validation"]["errors"])

        entries = gen["setup"]["entries"]
        cse_oe = sorted((e["day"], e["period_index"]) for e in entries if e["department"] == "CSE" and e["section"] == "S" and e["merge_group_id"] == "MG-OE1")
        ece_oe = sorted((e["day"], e["period_index"]) for e in entries if e["department"] == "ECE" and e["section"] == "E" and e["merge_group_id"] == "MG-OE1")
        self.assertEqual(len(cse_oe), 3)
        self.assertEqual(cse_oe, ece_oe)

        # Verify partner metadata
        cse_sample = next(e for e in entries if e["department"] == "CSE" and e["merge_group_id"] == "MG-OE1")
        self.assertTrue(cse_sample["is_merged"])
        self.assertTrue(any("ECE" in p and "E" in p for p in cse_sample["merged_with"]))

        # Faculty FAC01 workload must be counted ONCE (3h, NOT 6h)
        wl_fac1 = next(w for w in gen["validation"]["workload_report"] if w["faculty_id"] == "FAC01")
        self.assertEqual(wl_fac1["total_weekly_hours"], 3)

    def test_18_same_dept_merged_elective_schedules_together(self):
        d = self._seed_base_entities()
        s_oe = self.db.create_subject({"code": "CS509", "name": "AI Elective", "department": "CSE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 2})
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "departments": ["CSE"],
            "semesters": [5],
            "sections": {"5": ["A", "B"]},
            "sections_by_dept": {"CSE": {"5": ["A", "B"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": s_oe["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-SAME1", "merge_group_label": "CSE 5-A + CSE 5-B"},
                {"department": "CSE", "semester": 5, "section": "B", "subject_id": s_oe["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-SAME1", "merge_group_label": "CSE 5-A + CSE 5-B"},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"], gen["validation"]["errors"])
        a_slots = sorted((e["day"], e["period_index"]) for e in gen["setup"]["entries"] if e["section"] == "A")
        b_slots = sorted((e["day"], e["period_index"]) for e in gen["setup"]["entries"] if e["section"] == "B")
        self.assertEqual(a_slots, b_slots)
        wl_fac1 = next(w for w in gen["validation"]["workload_report"] if w["faculty_id"] == "FAC01")
        self.assertEqual(wl_fac1["total_weekly_hours"], 2)

    def test_19_merged_lab_respects_separate_lab_days_across_all_sections(self):
        d = self._seed_base_entities()
        # Constrain FAC02 (CSE 5-S own lab) to Monday ONLY.
        # Merged lab (CSE 5-S + ECE 5-E) must therefore NOT be placed on Monday!
        self.db.update_faculty("FAC02", {"available_days": ["Monday"]})
        setup = self.db.save_setup_progress({
            "department": "CSE, ECE",
            "departments": ["CSE", "ECE"],
            "semesters": [5],
            "sections": {"5": ["S", "E"]},
            "sections_by_dept": {"CSE": {"5": ["S"]}, "ECE": {"5": ["E"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "S", "subject_id": d["s_web_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab2"]["id"], "lab_duration": 2},
                {"department": "CSE", "semester": 5, "section": "S", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2, "merge_group_id": "MG-LAB1", "merge_group_label": "CSE 5-S + ECE 5-E Lab"},
                {"department": "ECE", "semester": 5, "section": "E", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["lab1"]["id"], "lab_duration": 2, "merge_group_id": "MG-LAB1", "merge_group_label": "CSE 5-S + ECE 5-E Lab"},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"], gen["validation"]["errors"])
        merged_lab_days = {e["day"] for e in gen["setup"]["entries"] if e["merge_group_id"] == "MG-LAB1"}
        self.assertEqual(len(merged_lab_days), 1)
        self.assertNotIn("Monday", merged_lab_days)

    def test_20_manual_edit_moves_merged_group_in_lockstep_and_detects_mismatch(self):
        d = self._seed_base_entities()
        s_oe = self.db.create_subject({"code": "OE502", "name": "IoT Elective", "department": "CSE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 1})
        setup = self.db.save_setup_progress({
            "department": "CSE, ECE",
            "departments": ["CSE", "ECE"],
            "semesters": [5],
            "sections": {"5": ["S", "E"]},
            "sections_by_dept": {"CSE": {"5": ["S"]}, "ECE": {"5": ["E"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "S", "subject_id": s_oe["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-LOCK", "merge_group_label": "CSE 5-S + ECE 5-E"},
                {"department": "ECE", "semester": 5, "section": "E", "subject_id": s_oe["id"], "weekly_hours": 1, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-LOCK", "merge_group_label": "CSE 5-S + ECE 5-E"},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])
        cse_entry = next(e for e in gen["setup"]["entries"] if e["department"] == "CSE")
        target_day = "Friday" if cse_entry["day"] != "Friday" else "Thursday"
        target_p = 5 if cse_entry["period_index"] != 5 else 4

        st, edit_res = self.service.edit_entry(setup["id"], {
            "department": "CSE",
            "semester": 5,
            "section": "S",
            "old_day": cse_entry["day"],
            "old_period_index": cse_entry["period_index"],
            "new_day": target_day,
            "new_period_index": target_p,
        })
        self.assertEqual(st, 200, edit_res)
        for e in edit_res["setup"]["entries"]:
            self.assertEqual(e["day"], target_day)
            self.assertEqual(e["period_index"], target_p)
            self.assertTrue(e["is_manual_edit"])

        # Deliberately split merged entries -> validator must emit MERGED_GROUP_MISMATCH
        split_entries = [dict(e) for e in edit_res["setup"]["entries"]]
        for e in split_entries:
            if e["department"] == "ECE":
                e["day"] = "Monday"
                e["period_index"] = 0
        fac_map, subj_map, room_map = self.service._maps()
        bad_val = validate_timetable(setup, split_entries, fac_map, subj_map, room_map)
        self.assertFalse(bad_val["valid"])
        self.assertIn("MERGED_GROUP_MISMATCH", [er["error_code"] for er in bad_val["errors"]])

    def test_21_exports_show_dash_not_free_and_include_multi_dept_sheets(self):
        d = self._seed_base_entities()
        s_oe = self.db.create_subject({"code": "OE503", "name": "Cyber Security", "department": "CSE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 2})
        setup = self.db.save_setup_progress({
            "college_name": "Export Check College",
            "department": "CSE, ECE",
            "departments": ["CSE", "ECE"],
            "semesters": [5],
            "sections": {"5": ["S", "E"]},
            "sections_by_dept": {"CSE": {"5": ["S"]}, "ECE": {"5": ["E"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "S", "subject_id": s_oe["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-EXP", "merge_group_label": "CSE 5-S + ECE 5-E"},
                {"department": "ECE", "semester": 5, "section": "E", "subject_id": s_oe["id"], "weekly_hours": 2, "faculty_id": "FAC01", "room_id": d["r1"]["id"], "merge_group_id": "MG-EXP", "merge_group_label": "CSE 5-S + ECE 5-E"},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"])
        entries = gen["setup"]["entries"]
        workload = gen["validation"]["workload_report"]

        pdf_bytes = generate_pdf_bytes(gen["setup"], entries, workload, is_sample=False)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        chunks = re.findall(rb"stream\n(.*?)\nendstream", pdf_bytes, flags=re.S)
        pdf_decoded = "\n".join(zlib.decompress(c).decode("latin-1", errors="ignore") for c in chunks)
        self.assertIn("(-) Tj", pdf_decoded)
        self.assertNotIn("(Free)", pdf_decoded)
        self.assertIn("CSE", pdf_decoded)
        self.assertIn("ECE", pdf_decoded)

        xlsx_bytes = generate_excel_bytes(gen["setup"], entries, workload, is_sample=False)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
            self.assertIn("CSE", wb_xml)
            self.assertIn("ECE", wb_xml)
            sheet_xmls = [zf.read(n).decode("utf-8") for n in zf.namelist() if n.startswith("xl/worksheets/sheet")]
            combined_sheets = "\n".join(sheet_xmls)
            self.assertNotIn(">Free<", combined_sheets)
            self.assertIn(">−<", combined_sheets) if ">−<" in combined_sheets else self.assertIn(">–<", combined_sheets) if ">–<" in combined_sheets else self.assertIn("> - <", combined_sheets) if "> - <" in combined_sheets else self.assertIn(">-<", combined_sheets)
            self.assertIn("MERGED", combined_sheets)

    def test_22_single_semester_only_ignores_stale_unselected_semesters(self):
        d = self._seed_base_entities()
        # Simulate user choosing Odd Semesters, previously having Sem 1 & Sem 3 configured
        # in sections_by_dept and stale assignments, then selecting ONLY Semester 5.
        setup = self.db.save_setup_progress({
            "college_name": "Single Sem Check College",
            "department": "CSE",
            "departments": ["CSE"],
            "semester_group": "odd",
            "semesters": [5],
            "sections": {"5": ["A"]},
            "sections_by_dept": {"CSE": {"1": ["A"], "3": ["A"], "5": ["A"]}},
            "assignments": [
                # Stale Sem 1 & Sem 3 assignments that should be ignored (not error or generate)
                {"department": "CSE", "semester": 1, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 30, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"department": "CSE", "semester": 3, "section": "A", "subject_id": d["s_dbms"]["id"], "weekly_hours": 30, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                # Active Sem 5 assignment
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        val = self.service.validate_setup_inputs(setup["id"])
        self.assertTrue(val["valid"], val["errors"])

        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"], gen["validation"]["errors"])
        entries = gen["setup"]["entries"]
        self.assertEqual(len(entries), 3)
        self.assertEqual({int(e["semester"]) for e in entries}, {5})

        # Exports should include Semester 5 ONLY (no stale Sem 1 or Sem 3 pages/sheets)
        workload = gen["validation"]["workload_report"]
        pdf_bytes = generate_pdf_bytes(gen["setup"], entries, workload, is_sample=False)
        chunks = re.findall(rb"stream\n(.*?)\nendstream", pdf_bytes, flags=re.S)
        pdf_decoded = "\n".join(zlib.decompress(c).decode("latin-1", errors="ignore") for c in chunks)
        self.assertIn("Semester 5", pdf_decoded)
        self.assertNotIn("Semester 1", pdf_decoded)
        self.assertNotIn("Semester 3", pdf_decoded)

        xlsx_bytes = generate_excel_bytes(gen["setup"], entries, workload, is_sample=False)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
            self.assertIn("Sem 5 Sec A", wb_xml)
            self.assertNotIn("Sem 1", wb_xml)
            self.assertNotIn("Sem 3", wb_xml)

        # If ONLY stale Sem 1/3 assignments exist and active Sem 5 has none, validate_inputs must report missing assignments
        setup_empty_s5 = self.db.save_setup_progress({
            "department": "CSE",
            "departments": ["CSE"],
            "semester_group": "odd",
            "semesters": [5],
            "sections": {"5": ["A"]},
            "sections_by_dept": {"CSE": {"1": ["A"], "3": ["A"], "5": ["A"]}},
            "assignments": [
                {"department": "CSE", "semester": 1, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        val_empty = self.service.validate_setup_inputs(setup_empty_s5["id"])
        self.assertFalse(val_empty["valid"])
        error_codes = {er["error_code"] for er in val_empty["errors"]}
        self.assertIn("EMPTY_SECTION_ASSIGNMENTS", error_codes)
        for er in val_empty["errors"]:
            self.assertNotIn("Sem 1", er["message"])
            self.assertNotIn("Sem 3", er["message"])

    def test_23_first_hour_never_free_on_active_days(self):
        d = self._seed_base_entities()
        s_cn = self.db.create_subject({"code": "CS502", "name": "CN", "department": "CSE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 3})
        s_se = self.db.create_subject({"code": "CS503", "name": "SE", "department": "CSE", "semester": 5, "subject_type": "Theory", "default_weekly_hours": 3})
        setup = self.db.save_setup_progress({
            "college_name": "First Hour Check",
            "department": "CSE",
            "departments": ["CSE"],
            "semester_group": "odd",
            "semesters": [5],
            "sections": {"5": ["A"]},
            "sections_by_dept": {"CSE": {"5": ["A"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": d["s_dbms"]["id"], "weekly_hours": 3, "faculty_id": "FAC02", "room_id": d["r1"]["id"]},
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": s_cn["id"], "weekly_hours": 3, "faculty_id": "FAC03", "room_id": d["r1"]["id"]},
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": s_se["id"], "weekly_hours": 3, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": d["s_dsa_lab"]["id"], "weekly_hours": 2, "faculty_id": "FAC02", "room_id": d["lab1"]["id"], "lab_duration": 2},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"], gen["validation"]["errors"])
        p0_days = {e["day"] for e in gen["setup"]["entries"] if int(e["period_index"]) == 0}
        self.assertEqual(p0_days, {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"})
        warn_codes = [w["error_code"] for w in gen["validation"]["warnings"]]
        self.assertNotIn("FIRST_HOUR_FREE", warn_codes)

        # Regenerating must STILL fill every active working day's 1st hour
        st, regen = self.service.regenerate(setup["id"], {})
        self.assertEqual(st, 200, regen)
        self.assertTrue(regen["regenerated"])
        p0_days_regen = {e["day"] for e in regen["setup"]["entries"] if int(e["period_index"]) == 0}
        self.assertEqual(p0_days_regen, {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"})
        self.assertNotIn("FIRST_HOUR_FREE", [w["error_code"] for w in regen["validation"]["warnings"]])

    def test_24_first_hour_fallback_and_warning_when_blocked(self):
        d = self._seed_base_entities()
        # Block the sole assigned faculty from Monday Period 0 (9:00-10:00 AM)
        self.db.update_faculty("FAC01", {"unavailable_slots": [{"day": "Monday", "period_index": 0}]})
        setup = self.db.save_setup_progress({
            "department": "CSE",
            "departments": ["CSE"],
            "semester_group": "odd",
            "semesters": [5],
            "sections": {"5": ["A"]},
            "sections_by_dept": {"CSE": {"5": ["A"]}},
            "assignments": [
                {"department": "CSE", "semester": 5, "section": "A", "subject_id": d["s_dsa"]["id"], "weekly_hours": 6, "faculty_id": "FAC01", "room_id": d["r1"]["id"]},
            ],
        })
        gen = self.service.generate_sample(setup["id"])
        self.assertTrue(gen["success"], gen)
        self.assertTrue(gen["validation"]["valid"], gen["validation"]["errors"])
        p0_days = {e["day"] for e in gen["setup"]["entries"] if int(e["period_index"]) == 0}
        # Tue-Fri 1st hours MUST still be filled even though Mon Period 0 is blocked!
        self.assertEqual(p0_days, {"Tuesday", "Wednesday", "Thursday", "Friday"})
        # If Monday has another class later, FIRST_HOUR_FREE warning is emitted for Monday
        mon_periods = {int(e["period_index"]) for e in gen["setup"]["entries"] if e["day"] == "Monday"}
        if mon_periods:
            self.assertIn("FIRST_HOUR_FREE", [w["error_code"] for w in gen["validation"]["warnings"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
