"""Comprehensive unit & integration test suite for Timetable Generator, Validator, Persistence & Regeneration."""

import os
import tempfile
import unittest
import zipfile
import io

from backend.database import Database
from backend.exporter import generate_excel_bytes, generate_pdf_bytes
from backend.main import TimetableService
from backend.timetable_generator import generate_timetable, timetable_signature
from backend.validator import validate_inputs, validate_timetable


class TimetableSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_tt.db")
        self.service = TimetableService(db_path=self.db_path)
        self.db = self.service.db

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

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

        # Reopen DB from disk (simulating restart/refresh)
        reopened = Database(self.db_path)
        latest = reopened.get_latest_setup()
        self.assertEqual(latest["current_step"], 10)
        self.assertEqual(len(latest["entries"]), 4)

        # Modify setup input -> marks sample OUTDATED and blocks confirmation
        reopened.save_setup_progress({"id": setup["id"], "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday"]})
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

    def test_14_legacy_subjects_table_migration_preserves_rows_and_allows_empty_codes(self):
        import sqlite3

        legacy_db_path = os.path.join(self.tmp_dir.name, "legacy.db")
        conn = sqlite3.connect(legacy_db_path)
        conn.execute(
            """
            CREATE TABLE subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL DEFAULT 1,
                subject_type TEXT NOT NULL DEFAULT 'Theory',
                default_weekly_hours INTEGER NOT NULL DEFAULT 3,
                default_lab_duration INTEGER NOT NULL DEFAULT 2,
                default_room_type TEXT NOT NULL DEFAULT 'Classroom',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(code, department)
            )
            """
        )
        conn.execute(
            "INSERT INTO subjects (code, name, department, semester, subject_type, default_weekly_hours, default_lab_duration, default_room_type, created_at, updated_at) "
            "VALUES ('CS201', 'Algorithms', 'CSE', 3, 'Theory', 4, 2, 'Classroom', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.commit()
        conn.close()

        migrated_db = Database(legacy_db_path)
        subjects = migrated_db.list_subjects("CSE")
        self.assertEqual(len(subjects), 1)
        self.assertEqual(subjects[0]["code"], "CS201")
        self.assertEqual(subjects[0]["name"], "Algorithms")

        s_a = migrated_db.create_subject({"code": "", "name": "Ethics", "department": "CSE", "semester": 3, "subject_type": "Theory"})
        s_b = migrated_db.create_subject({"code": "", "name": "Seminar", "department": "CSE", "semester": 3, "subject_type": "Theory"})
        self.assertEqual(s_a["code"], "")
        self.assertEqual(s_b["code"], "")

        fac = migrated_db.create_faculty({"faculty_id": "FAC99", "name": "Prof. Test", "department": "CSE"})["faculty"]
        setup = migrated_db.save_setup_progress({
            "department": "CSE",
            "semesters": [3],
            "sections": {"3": ["A"]},
            "assignments": [
                {"semester": 3, "section": "A", "subject_id": s_a["id"], "weekly_hours": 2, "faculty_id": fac["faculty_id"]},
            ],
        })
        self.assertEqual(len(setup["assignments"]), 1)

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

    def test_16_repair_stale_subjects_legacy_mig_foreign_keys(self):
        import sqlite3

        broken_db_path = os.path.join(self.tmp_dir.name, "broken_fk.db")
        tmp_db = Database(broken_db_path)
        fac = tmp_db.create_faculty({"faculty_id": "FAC01", "name": "Prof. Asha", "department": "CSE"})["faculty"]
        subj = tmp_db.create_subject({"code": "CS101", "name": "Intro", "department": "CSE", "semester": 1})
        setup = tmp_db.save_setup_progress({
            "department": "CSE",
            "semesters": [1],
            "sections": {"1": ["A"]},
            "assignments": [
                {"semester": 1, "section": "A", "subject_id": subj["id"], "weekly_hours": 3, "faculty_id": fac["faculty_id"]},
            ],
        })

        # Simulate SQLite 3.26+ having rewritten child FKs to "subjects_legacy_mig"
        conn = sqlite3.connect(broken_db_path)
        conn.executescript(
            """
            PRAGMA foreign_keys = OFF;
            PRAGMA writable_schema = ON;
            UPDATE sqlite_master
            SET sql = REPLACE(sql, 'REFERENCES subjects(id)', 'REFERENCES "subjects_legacy_mig"(id)')
            WHERE name IN ('faculty_subjects', 'subject_assignments');
            PRAGMA writable_schema = OFF;
            """
        )
        conn.close()

        # Re-initializing Database must automatically repair both tables cleanly
        repaired_db = Database(broken_db_path)
        reloaded = repaired_db.get_setup(setup["id"])
        self.assertEqual(len(reloaded["assignments"]), 1)

        # Updating faculty_subjects and deleting an unused subject must no longer raise subjects_legacy_mig error
        extra_subj = repaired_db.create_subject({"code": "", "name": "Temp", "department": "CSE", "semester": 1})
        repaired_db.delete_subject(extra_subj["id"], force=True)
        repaired_db.update_faculty("FAC01", {"subjects_can_teach": [subj["id"]]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
