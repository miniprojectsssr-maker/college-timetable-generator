"""In-memory repository for stateless Python service & test suite (Firebase Firestore handles cloud persistence)."""

import copy
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.constants import (
    ALL_WEEK_DAYS,
    DEFAULT_WORKING_DAYS,
    FIXED_LUNCH_BREAK,
    FIXED_MORNING_BREAK,
    TEACHING_PERIODS,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Pure in-memory repository (zero SQLite, zero local .db files)."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or ":memory:"
        self._dept_seq = 0
        self._room_seq = 0
        self._subj_seq = 0
        self._departments: Dict[int, Dict[str, Any]] = {}
        self._rooms: Dict[int, Dict[str, Any]] = {}
        self._faculty: Dict[str, Dict[str, Any]] = {}
        self._subjects: Dict[int, Dict[str, Any]] = {}
        self._setups: Dict[str, Dict[str, Any]] = {}
        self._finalized: Dict[str, Dict[str, Any]] = {}

    # ---------------- DEPARTMENTS ----------------
    def list_departments(self) -> List[Dict[str, Any]]:
        return sorted(
            [copy.deepcopy(d) for d in self._departments.values()],
            key=lambda d: d["name"].lower(),
        )

    def _upsert_department_mem(self, name: str, code: str = "") -> Dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Department name is required.")
        for dept in self._departments.values():
            if dept["name"].lower() == clean_name.lower():
                if code.strip():
                    dept["code"] = code.strip()
                return copy.deepcopy(dept)
        self._dept_seq += 1
        rec = {
            "id": self._dept_seq,
            "name": clean_name,
            "code": code.strip(),
            "created_at": _now_iso(),
        }
        self._departments[self._dept_seq] = rec
        return copy.deepcopy(rec)

    def upsert_department(self, name: str, code: str = "") -> Dict[str, Any]:
        return self._upsert_department_mem(name, code)

    def delete_department(self, dept_id: int) -> Dict[str, Any]:
        if dept_id not in self._departments:
            raise ValueError("Department not found.")
        del self._departments[dept_id]
        return {"deleted": True, "id": dept_id}

    # ---------------- ROOMS & LABS ----------------
    def list_rooms(self) -> List[Dict[str, Any]]:
        return sorted(
            [copy.deepcopy(r) for r in self._rooms.values()],
            key=lambda r: (r["room_type"], r["name"].lower()),
        )

    def create_room(self, data: Dict[str, Any]) -> Dict[str, Any]:
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Room or laboratory name is required.")
        room_type = data.get("room_type") or "Classroom"
        if room_type not in ("Classroom", "Laboratory"):
            raise ValueError("Room type must be Classroom or Laboratory.")
        department = (data.get("department") or "General").strip()
        capacity = int(data.get("capacity") or 60)

        for r in self._rooms.values():
            if r["name"].lower() == name.lower():
                raise ValueError(f"Room or laboratory '{name}' already exists.")

        self._room_seq += 1
        rec = {
            "id": self._room_seq,
            "name": name,
            "room_type": room_type,
            "department": department,
            "capacity": capacity,
            "created_at": _now_iso(),
        }
        self._rooms[self._room_seq] = rec
        return copy.deepcopy(rec)

    def update_room(self, room_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        existing = self._rooms.get(room_id)
        if not existing:
            raise ValueError("Room not found.")
        name = (data.get("name") or existing["name"]).strip()
        room_type = data.get("room_type") or existing["room_type"]
        department = (data.get("department") or existing["department"]).strip()
        capacity = int(data.get("capacity") or existing["capacity"])

        for rid, r in self._rooms.items():
            if rid != room_id and r["name"].lower() == name.lower():
                raise ValueError(f"Another room named '{name}' already exists.")

        existing["name"] = name
        existing["room_type"] = room_type
        existing["department"] = department
        existing["capacity"] = capacity

        for s in self._setups.values():
            for a in s["assignments"]:
                if a.get("room_id") == room_id:
                    a["room_name"] = name
            for e in s["entries"]:
                if e.get("room_id") == room_id:
                    e["room_name"] = name
        return copy.deepcopy(existing)

    def delete_room(self, room_id: int, force: bool = False) -> Dict[str, Any]:
        existing = self._rooms.get(room_id)
        if not existing:
            raise ValueError("Room not found.")
        in_final = []
        for f in self._finalized.values():
            if any(e.get("room_id") == room_id for e in f["entries"]):
                in_final.append(f"{f['department']} ({f['id'][:8]})")
        if in_final:
            raise ValueError(
                f"Cannot delete '{existing['name']}': it is referenced in finalized timetable(s) ({', '.join(in_final)})."
            )
        refs = sum(
            1
            for s in self._setups.values()
            for a in s["assignments"]
            if a.get("room_id") == room_id
        )
        if refs > 0 and not force:
            return {
                "requires_confirmation": True,
                "usage_count": refs,
                "message": f"'{existing['name']}' is used in {refs} timetable assignment(s). Confirm deletion to clear room references in draft setups.",
            }
        for s in self._setups.values():
            for a in s["assignments"]:
                if a.get("room_id") == room_id:
                    a["room_id"] = None
                    a["room_name"] = ""
            for e in s["entries"]:
                if e.get("room_id") == room_id:
                    e["room_id"] = None
                    e["room_name"] = ""
        del self._rooms[room_id]
        return {"deleted": True, "id": room_id}

    # ---------------- FACULTY ----------------
    def list_faculty(self, search: str = "") -> List[Dict[str, Any]]:
        q = search.strip().lower()
        res = []
        for f in self._faculty.values():
            if not q or (
                q in f["faculty_id"].lower()
                or q in f["name"].lower()
                or q in f["department"].lower()
            ):
                res.append(copy.deepcopy(f))
        res.sort(key=lambda f: f["name"].lower())
        return res

    def get_faculty(self, faculty_id: str) -> Optional[Dict[str, Any]]:
        f = self._faculty.get(faculty_id)
        return copy.deepcopy(f) if f else None

    def create_faculty(self, data: Dict[str, Any]) -> Dict[str, Any]:
        name = (data.get("name") or "").strip()
        department = (data.get("department") or "").strip()
        faculty_id = (data.get("faculty_id") or "").strip()
        confirm_duplicate = bool(data.get("confirm_duplicate", False))

        if not name:
            raise ValueError("Faculty name is required.")
        if not department:
            raise ValueError("Faculty department is required.")
        if not faculty_id:
            faculty_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"

        for existing_id in self._faculty:
            if existing_id.lower() == faculty_id.lower():
                raise ValueError(f"Duplicate Faculty ID '{faculty_id}'. Faculty IDs must be unique.")

        if not confirm_duplicate:
            same_name = [
                {"faculty_id": f["faculty_id"], "name": f["name"], "department": f["department"]}
                for f in self._faculty.values()
                if f["name"].lower() == name.lower() and f["department"].lower() == department.lower()
            ]
            if same_name:
                existing_ids = ", ".join(r["faculty_id"] for r in same_name)
                return {
                    "duplicate_warning": True,
                    "message": f"A faculty member named '{name}' already exists in '{department}' (ID: {existing_ids}). Confirm if this is a different person.",
                    "existing": same_name,
                }

        available_days = data.get("available_days")
        if available_days is None:
            available_days = list(DEFAULT_WORKING_DAYS)
        available_periods = data.get("available_periods")
        if available_periods is None:
            available_periods = [0, 1, 2, 3, 4, 5]
        unavailable_slots = data.get("unavailable_slots") or []
        subjects_can_teach = data.get("subjects_can_teach") or []
        preferences = (data.get("preferences") or "").strip()
        now = _now_iso()

        rec = {
            "faculty_id": faculty_id,
            "name": name,
            "department": department,
            "subjects_can_teach": list(subjects_can_teach),
            "available_days": list(available_days),
            "available_periods": [int(p) for p in available_periods],
            "unavailable_slots": list(unavailable_slots),
            "preferences": preferences,
            "created_at": now,
            "updated_at": now,
        }
        self._faculty[faculty_id] = rec
        self._upsert_department_mem(department)
        return {"faculty": copy.deepcopy(rec)}

    def update_faculty(self, faculty_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        cur = self._faculty.get(faculty_id)
        if not cur:
            raise ValueError(f"Faculty '{faculty_id}' not found.")
        name = (data.get("name") if data.get("name") is not None else cur["name"]).strip()
        department = (data.get("department") if data.get("department") is not None else cur["department"]).strip()
        if not name or not department:
            raise ValueError("Faculty name and department are required.")

        cur["name"] = name
        cur["department"] = department
        if "subjects_can_teach" in data:
            cur["subjects_can_teach"] = list(data["subjects_can_teach"])
        if "available_days" in data:
            cur["available_days"] = list(data["available_days"])
        if "available_periods" in data:
            cur["available_periods"] = [int(p) for p in data["available_periods"]]
        if "unavailable_slots" in data:
            cur["unavailable_slots"] = list(data["unavailable_slots"])
        if "preferences" in data:
            cur["preferences"] = (data["preferences"] or "").strip()
        cur["updated_at"] = _now_iso()

        for s in self._setups.values():
            for a in s["assignments"]:
                if a.get("faculty_id") == faculty_id:
                    a["faculty_name"] = name
            for e in s["entries"]:
                if e.get("faculty_id") == faculty_id:
                    e["faculty_name"] = name

        self._upsert_department_mem(department)
        return copy.deepcopy(cur)

    def delete_faculty(self, faculty_id: str, force: bool = False) -> Dict[str, Any]:
        existing = self._faculty.get(faculty_id)
        if not existing:
            raise ValueError(f"Faculty '{faculty_id}' not found.")

        used_in_final = [
            f"{r['department']} ({r['id'][:8]})"
            for r in self._finalized.values()
            if any(e.get("faculty_id") == faculty_id for e in r["entries"])
        ]
        if used_in_final:
            raise ValueError(
                f"Cannot delete faculty '{existing['name']}' ({faculty_id}): assigned in confirmed final timetable(s): {', '.join(used_in_final)}."
            )

        draft_refs = sum(
            1
            for s in self._setups.values()
            for a in s["assignments"]
            if a.get("faculty_id") == faculty_id
        )
        entry_refs = sum(
            1
            for s in self._setups.values()
            for e in s["entries"]
            if e.get("faculty_id") == faculty_id
        )
        if (draft_refs > 0 or entry_refs > 0) and not force:
            return {
                "requires_confirmation": True,
                "usage_count": draft_refs,
                "message": (
                    f"Faculty '{existing['name']}' ({faculty_id}) is currently assigned in {draft_refs} active setup assignment(s). "
                    "Deleting this faculty will also remove those active assignments and mark affected sample timetables outdated."
                ),
            }

        now = _now_iso()
        for s in self._setups.values():
            had_ref = any(a.get("faculty_id") == faculty_id for a in s["assignments"])
            s["entries"] = [e for e in s["entries"] if e.get("faculty_id") != faculty_id]
            s["manual_edits"] = [m for m in s["manual_edits"] if m.get("faculty_id") != faculty_id]
            s["assignments"] = [a for a in s["assignments"] if a.get("faculty_id") != faculty_id]
            if had_ref:
                s["sample_outdated"] = True
                s["status"] = "outdated"
                s["updated_at"] = now

        del self._faculty[faculty_id]
        return {"deleted": True, "faculty_id": faculty_id}

    # ---------------- SUBJECTS ----------------
    def list_subjects(self, search: str = "", department: str = "") -> List[Dict[str, Any]]:
        q = search.strip().lower()
        dept = department.strip().lower()
        res = []
        for s in self._subjects.values():
            if dept and s["department"].lower() != dept:
                continue
            if q and not (q in s["code"].lower() or q in s["name"].lower() or q in s["department"].lower()):
                continue
            res.append(copy.deepcopy(s))
        res.sort(key=lambda s: (s["semester"], s["code"]))
        return res

    def get_subject(self, subject_id: int) -> Optional[Dict[str, Any]]:
        s = self._subjects.get(subject_id)
        return copy.deepcopy(s) if s else None

    def create_subject(self, data: Dict[str, Any]) -> Dict[str, Any]:
        code = (data.get("code") or "").strip().upper()
        name = (data.get("name") or "").strip()
        department = (data.get("department") or "").strip()
        semester = int(data.get("semester") or 1)
        subject_type = data.get("subject_type") or "Theory"
        if subject_type not in ("Theory", "Lab", "Practical", "Project"):
            raise ValueError("Subject type must be Theory, Lab, Practical, or Project.")
        weekly_hours = int(data.get("default_weekly_hours") or data.get("weekly_hours") or (2 if subject_type == "Lab" else 3))
        lab_duration = int(data.get("default_lab_duration") or data.get("lab_duration") or (2 if subject_type in ("Lab", "Practical") else 1))
        default_room_type = data.get("default_room_type") or ("Laboratory" if subject_type in ("Lab", "Practical") else "Classroom")
        preferences = (data.get("preferences") or "").strip()

        if not name or not department:
            raise ValueError("Subject name and department are required.")
        if weekly_hours < 1 or weekly_hours > 20:
            raise ValueError("Weekly hours must be between 1 and 20.")

        if code:
            for s in self._subjects.values():
                if s["code"].lower() == code.lower() and s["department"].lower() == department.lower():
                    raise ValueError(f"Subject code '{code}' already exists in department '{department}'.")

        self._subj_seq += 1
        now = _now_iso()
        rec = {
            "id": self._subj_seq,
            "code": code,
            "name": name,
            "department": department,
            "semester": semester,
            "subject_type": subject_type,
            "default_weekly_hours": weekly_hours,
            "default_lab_duration": lab_duration,
            "default_room_type": default_room_type,
            "preferences": preferences,
            "created_at": now,
            "updated_at": now,
        }
        self._subjects[self._subj_seq] = rec
        self._upsert_department_mem(department)
        return copy.deepcopy(rec)

    def update_subject(self, subject_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        existing = self._subjects.get(subject_id)
        if not existing:
            raise ValueError("Subject not found.")
        code = (data.get("code") if data.get("code") is not None else existing["code"]).strip().upper()
        name = (data.get("name") if data.get("name") is not None else existing["name"]).strip()
        department = (data.get("department") if data.get("department") is not None else existing["department"]).strip()
        semester = int(data.get("semester") if data.get("semester") is not None else existing["semester"])
        subject_type = data.get("subject_type") or existing["subject_type"]
        weekly_hours = int(
            data.get("default_weekly_hours")
            or data.get("weekly_hours")
            or existing["default_weekly_hours"]
        )
        lab_duration = int(
            data.get("default_lab_duration")
            or data.get("lab_duration")
            or existing["default_lab_duration"]
        )
        default_room_type = data.get("default_room_type") or existing["default_room_type"]
        preferences = (data.get("preferences") if data.get("preferences") is not None else existing["preferences"]).strip()

        if not name or not department:
            raise ValueError("Subject name and department are required.")

        if code:
            for sid, s in self._subjects.items():
                if sid != subject_id and s["code"].lower() == code.lower() and s["department"].lower() == department.lower():
                    raise ValueError(f"Another subject with code '{code}' already exists in '{department}'.")

        existing.update({
            "code": code,
            "name": name,
            "department": department,
            "semester": semester,
            "subject_type": subject_type,
            "default_weekly_hours": weekly_hours,
            "default_lab_duration": lab_duration,
            "default_room_type": default_room_type,
            "preferences": preferences,
            "updated_at": _now_iso(),
        })
        for s in self._setups.values():
            for a in s["assignments"]:
                if a.get("subject_id") == subject_id:
                    a["subject_code"] = code
                    a["subject_name"] = name
                    a["subject_type"] = subject_type
            for e in s["entries"]:
                if e.get("subject_id") == subject_id:
                    e["subject_code"] = code
                    e["subject_name"] = name
                    e["subject_type"] = subject_type
        self._upsert_department_mem(department)
        return copy.deepcopy(existing)

    def delete_subject(self, subject_id: int, force: bool = False) -> Dict[str, Any]:
        existing = self._subjects.get(subject_id)
        if not existing:
            raise ValueError("Subject not found.")

        used_in_final = [
            f"{r['department']} ({r['id'][:8]})"
            for r in self._finalized.values()
            if any(e.get("subject_id") == subject_id for e in r["entries"])
        ]
        if used_in_final:
            subj_disp = f"{existing['code']} - {existing['name']}" if existing["code"] else existing["name"]
            raise ValueError(
                f"Cannot delete subject '{subj_disp}': used in confirmed final timetable(s): {', '.join(used_in_final)}."
            )

        draft_refs = sum(
            1
            for s in self._setups.values()
            for a in s["assignments"]
            if a.get("subject_id") == subject_id
        )
        if draft_refs > 0 and not force:
            return {
                "requires_confirmation": True,
                "usage_count": draft_refs,
                "message": (
                    f"Subject '{existing['code']} - {existing['name']}' is used in {draft_refs} active timetable assignment(s). "
                    "Confirm deletion to remove it from active setups."
                ),
            }

        now = _now_iso()
        for s in self._setups.values():
            had_ref = any(a.get("subject_id") == subject_id for a in s["assignments"])
            s["entries"] = [e for e in s["entries"] if e.get("subject_id") != subject_id]
            s["manual_edits"] = [m for m in s["manual_edits"] if m.get("subject_id") != subject_id]
            s["assignments"] = [a for a in s["assignments"] if a.get("subject_id") != subject_id]
            if had_ref:
                s["sample_outdated"] = True
                s["status"] = "outdated"
                s["updated_at"] = now

        del self._subjects[subject_id]
        return {"deleted": True, "id": subject_id}

    # ---------------- TIMETABLE SETUPS ----------------
    def get_latest_setup(self) -> Optional[Dict[str, Any]]:
        setups = self.list_setups()
        return setups[0] if setups else None

    def get_setup(self, setup_id: str) -> Optional[Dict[str, Any]]:
        s = self._setups.get(setup_id)
        return copy.deepcopy(s) if s else None

    def list_setups(self) -> List[Dict[str, Any]]:
        return sorted(
            [copy.deepcopy(s) for s in self._setups.values()],
            key=lambda s: s["updated_at"],
            reverse=True,
        )

    def save_setup_progress(self, data: Dict[str, Any]) -> Dict[str, Any]:
        setup_id = data.get("id") or uuid.uuid4().hex
        now = _now_iso()
        existing = self._setups.get(setup_id)

        college_name = (data.get("college_name") if "college_name" in data else (existing["college_name"] if existing else "")).strip()
        raw_depts = data.get("departments") if "departments" in data else (existing.get("departments") if existing else None)
        if isinstance(raw_depts, list) and len(raw_depts) > 0:
            departments = [str(d).strip() for d in raw_depts if str(d).strip()]
        else:
            single_d = (data.get("department") if "department" in data else (existing["department"] if existing else "")).strip()
            departments = [single_d] if single_d else []
        department = (data.get("department") if "department" in data else ", ".join(departments)).strip() or ", ".join(departments)
        semester_group = data.get("semester_group") if "semester_group" in data else (existing["semester_group"] if existing else "odd")
        semesters = [int(s) for s in (data.get("semesters") if "semesters" in data else (existing["semesters"] if existing else []))]
        sections = copy.deepcopy(data.get("sections") if "sections" in data else (existing["sections"] if existing else {}))
        sections_by_dept = copy.deepcopy(
            data.get("sections_by_dept") if "sections_by_dept" in data else (existing.get("sections_by_dept", {}) if existing else {})
        )
        working_days = list(data.get("working_days") if "working_days" in data else (existing["working_days"] if existing else list(DEFAULT_WORKING_DAYS)))
        saturday_enabled = bool(data.get("saturday_enabled")) if "saturday_enabled" in data else (bool(existing["saturday_enabled"]) if existing else False)
        saturday_periods = [int(p) for p in (data.get("saturday_periods") if "saturday_periods" in data else (existing["saturday_periods"] if existing else [0, 1, 2, 3]))]
        prefer_relaxation = bool(data.get("prefer_relaxation")) if "prefer_relaxation" in data else (bool(existing["prefer_relaxation"]) if existing else True)
        current_step = int(data.get("current_step") if "current_step" in data else (existing["current_step"] if existing else 1))

        for d_name in departments:
            self._upsert_department_mem(d_name)

        mark_outdated = bool(data.get("mark_outdated", False))
        status = data.get("status") or (existing["status"] if existing else "draft")
        sample_outdated = bool(existing["sample_outdated"]) if existing else False
        has_manual_edits = bool(existing["has_manual_edits"]) if existing else False

        if existing and not mark_outdated and len(existing["entries"]) > 0:
            assignments_changed = False
            if "assignments" in data and data["assignments"] is not None:
                default_dept = departments[0] if departments else ""
                existing_default_dept = (
                    (existing.get("departments") or [existing["department"]])[0]
                    if (existing.get("departments") or existing.get("department"))
                    else ""
                )
                existing_norm = sorted(
                    [
                        (
                            str(a.get("department") or existing_default_dept).strip(),
                            int(a["semester"]),
                            str(a["section"]).strip(),
                            int(a["subject_id"]),
                            int(a["weekly_hours"]),
                            str(a["faculty_id"]),
                            int(a["room_id"]) if a.get("room_id") else None,
                            int(a.get("lab_duration") or 1),
                            str(a.get("merge_group_id") or "").strip(),
                        )
                        for a in existing["assignments"]
                    ],
                    key=lambda x: (x[0], x[1], x[2], x[3]),
                )
                incoming_norm = sorted(
                    [
                        (
                            str(a.get("department") or default_dept).strip(),
                            int(a["semester"]),
                            str(a["section"]).strip(),
                            int(a["subject_id"]),
                            int(a["weekly_hours"]),
                            str(a["faculty_id"]),
                            int(a["room_id"]) if a.get("room_id") else None,
                            int(a.get("lab_duration") or (2 if a.get("subject_type") in ("Lab", "Practical") else 1)),
                            str(a.get("merge_group_id") or "").strip(),
                        )
                        for a in data["assignments"]
                    ],
                    key=lambda x: (x[0], x[1], x[2], x[3]),
                )
                assignments_changed = existing_norm != incoming_norm

            inputs_changed = (
                department != existing["department"]
                or departments != existing.get("departments", [existing["department"]] if existing["department"] else [])
                or sorted(semesters) != sorted(existing["semesters"])
                or sections != existing["sections"]
                or sections_by_dept != existing.get("sections_by_dept", {})
                or working_days != existing["working_days"]
                or saturday_enabled != existing["saturday_enabled"]
                or sorted(saturday_periods) != sorted(existing["saturday_periods"])
                or assignments_changed
            )
            if inputs_changed:
                mark_outdated = True

        if mark_outdated:
            sample_outdated = True
            if status in ("sample_generated", "finalized"):
                status = "outdated"

        assignments = list(existing["assignments"]) if existing else []
        if "assignments" in data and data["assignments"] is not None:
            assignments = []
            for a in data["assignments"]:
                subj = self._subjects.get(int(a["subject_id"]))
                fac = self._faculty.get(str(a["faculty_id"]))
                room = self._rooms.get(int(a["room_id"])) if a.get("room_id") else None
                subj_code = subj["code"] if subj else (a.get("subject_code") or "")
                subj_name = subj["name"] if subj else (a.get("subject_name") or "")
                subj_type = a.get("subject_type") or (subj["subject_type"] if subj else "Theory")
                fac_name = fac["name"] if fac else (a.get("faculty_name") or "")
                room_name = room["name"] if room else (a.get("room_name") or "")
                lab_dur = int(a.get("lab_duration") or (2 if subj_type in ("Lab", "Practical") else 1))
                assignments.append({
                    "setup_id": setup_id,
                    "department": str(a.get("department") or (departments[0] if departments else "")).strip(),
                    "semester": int(a["semester"]),
                    "section": str(a["section"]).strip(),
                    "subject_id": int(a["subject_id"]),
                    "subject_code": subj_code,
                    "subject_name": subj_name,
                    "subject_type": subj_type,
                    "weekly_hours": int(a["weekly_hours"]),
                    "faculty_id": str(a["faculty_id"]),
                    "faculty_name": fac_name,
                    "room_id": int(a["room_id"]) if a.get("room_id") else None,
                    "room_name": room_name,
                    "lab_duration": lab_dur,
                    "preferences": (a.get("preferences") or "").strip(),
                    "merge_group_id": str(a.get("merge_group_id") or "").strip(),
                    "merge_group_label": str(a.get("merge_group_label") or "").strip(),
                })

        rec = {
            "id": setup_id,
            "college_name": college_name,
            "department": department,
            "departments": departments,
            "semester_group": semester_group,
            "semesters": semesters,
            "sections": sections,
            "sections_by_dept": sections_by_dept,
            "working_days": working_days,
            "saturday_enabled": saturday_enabled,
            "saturday_periods": saturday_periods,
            "prefer_relaxation": prefer_relaxation,
            "current_step": current_step,
            "status": status,
            "sample_outdated": sample_outdated,
            "has_manual_edits": has_manual_edits,
            "assignments": assignments,
            "entries": copy.deepcopy(existing["entries"]) if existing else [],
            "manual_edits": copy.deepcopy(existing["manual_edits"]) if existing else [],
            "created_at": existing["created_at"] if existing else now,
            "updated_at": now,
        }
        self._setups[setup_id] = rec
        return copy.deepcopy(rec)

    def save_generated_entries(
        self,
        setup_id: str,
        entries: List[Dict[str, Any]],
        has_manual_edits: bool = False,
        clear_manual_edits: bool = True,
    ) -> Dict[str, Any]:
        s = self._setups[setup_id]
        s["entries"] = [
            {
                "department": str(e.get("department") or "").strip(),
                "semester": int(e["semester"]),
                "section": str(e["section"]),
                "day": str(e["day"]),
                "period_index": int(e["period_index"]),
                "slot_label": str(e.get("slot_label") or ""),
                "subject_id": int(e["subject_id"]),
                "subject_code": str(e["subject_code"]),
                "subject_name": str(e["subject_name"]),
                "subject_type": str(e["subject_type"]),
                "faculty_id": str(e["faculty_id"]),
                "faculty_name": str(e["faculty_name"]),
                "room_id": int(e["room_id"]) if e.get("room_id") else None,
                "room_name": str(e.get("room_name") or ""),
                "is_lab": bool(e.get("is_lab")),
                "lab_session_id": str(e.get("lab_session_id") or ""),
                "duration": int(e.get("duration") or 1),
                "is_manual_edit": bool(e.get("is_manual_edit")),
                "is_merged": bool(e.get("is_merged")),
                "merge_group_id": str(e.get("merge_group_id") or ""),
                "merge_group_label": str(e.get("merge_group_label") or ""),
                "merged_with": list(e.get("merged_with") or []),
            }
            for e in entries
        ]
        if clear_manual_edits:
            s["manual_edits"] = []
        s["status"] = "sample_generated"
        s["sample_outdated"] = False
        s["has_manual_edits"] = bool(has_manual_edits)
        s["updated_at"] = _now_iso()
        return copy.deepcopy(s)

    def record_manual_edit_entries(self, setup_id: str, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        s = self._setups[setup_id]
        now = _now_iso()
        s["entries"] = [copy.deepcopy(e) for e in entries]
        s["manual_edits"] = [
            {
                "setup_id": setup_id,
                "department": str(e.get("department") or "").strip(),
                "semester": int(e["semester"]),
                "section": str(e["section"]),
                "day": str(e["day"]),
                "period_index": int(e["period_index"]),
                "subject_id": int(e["subject_id"]),
                "faculty_id": str(e["faculty_id"]),
                "room_id": int(e["room_id"]) if e.get("room_id") else None,
                "lab_session_id": str(e.get("lab_session_id") or ""),
                "merge_group_id": str(e.get("merge_group_id") or ""),
                "edited_at": now,
            }
            for e in entries
            if e.get("is_manual_edit")
        ]
        s["has_manual_edits"] = len(s["manual_edits"]) > 0
        s["updated_at"] = now
        return copy.deepcopy(s)

    def confirm_final_timetable(
        self,
        setup_id: str,
        setup_snapshot: Dict[str, Any],
        entries: List[Dict[str, Any]],
        validation: Dict[str, Any],
        workload: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        final_id = uuid.uuid4().hex
        now = _now_iso()
        rec = {
            "id": final_id,
            "setup_id": setup_id,
            "college_name": setup_snapshot.get("college_name") or "",
            "department": setup_snapshot.get("department") or "",
            "setup_snapshot": copy.deepcopy(setup_snapshot),
            "entries": copy.deepcopy(entries),
            "validation": copy.deepcopy(validation),
            "workload": copy.deepcopy(workload),
            "confirmed_at": now,
        }
        self._finalized[final_id] = rec
        if setup_id in self._setups:
            self._setups[setup_id]["status"] = "finalized"
            self._setups[setup_id]["sample_outdated"] = False
            self._setups[setup_id]["updated_at"] = now
        return copy.deepcopy(rec)

    def list_finalized_timetables(self) -> List[Dict[str, Any]]:
        return sorted(
            [copy.deepcopy(r) for r in self._finalized.values()],
            key=lambda r: r["confirmed_at"],
            reverse=True,
        )

    def get_finalized_timetable(self, final_id: str) -> Optional[Dict[str, Any]]:
        r = self._finalized.get(final_id)
        return copy.deepcopy(r) if r else None

    def get_schedule_config(self) -> Dict[str, Any]:
        return {
            "college_start": "9:00 AM",
            "college_end": "4:00 PM",
            "period_duration_minutes": 60,
            "morning_break": FIXED_MORNING_BREAK,
            "lunch_break": FIXED_LUNCH_BREAK,
            "teaching_periods": list(TEACHING_PERIODS),
            "all_days": ALL_WEEK_DAYS,
            "default_working_days": DEFAULT_WORKING_DAYS,
        }
