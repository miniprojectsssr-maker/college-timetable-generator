"""Pure-Python PDF (PDF 1.4) and Excel (.xlsx OOXML) timetable exporters."""

import io
import re
import zipfile
import zlib
from collections import defaultdict
from typing import Any, Dict, List, Set, Tuple
from xml.sax.saxutils import escape as xml_escape

from backend.constants import ALL_WEEK_DAYS, TIMETABLE_COLUMNS
from backend.validator import get_item_department, get_setup_departments


def _safe_sheet_name(raw: str, used: Set[str]) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", "-", raw).strip() or "Sheet"
    base = cleaned[:31]
    if base not in used:
        used.add(base)
        return base
    i = 2
    while True:
        suffix = f" ({i})"
        candidate = f"{cleaned[:31 - len(suffix)]}{suffix}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        i += 1


def _collect_section_pages(
    setup_snapshot: Dict[str, Any],
    entries: List[Dict[str, Any]],
) -> List[Tuple[str, int, str, List[Dict[str, Any]]]]:
    departments = get_setup_departments(setup_snapshot)
    semesters = [int(s) for s in (setup_snapshot.get("semesters") or [])]
    sections_by_dept = setup_snapshot.get("sections_by_dept") or {}
    sections_map = setup_snapshot.get("sections") or {}

    grouped: Dict[Tuple[str, int, str], List[Dict[str, Any]]] = defaultdict(list)
    for e in entries:
        d_name = get_item_department(e, setup_snapshot)
        grouped[(d_name, int(e["semester"]), str(e["section"]).strip())].append(e)

    pages: List[Tuple[str, int, str, List[Dict[str, Any]]]] = []
    seen_keys: Set[Tuple[str, int, str]] = set()

    active_sem_set = set(semesters)
    active_dept_set = set(departments)

    if isinstance(sections_by_dept, dict) and sections_by_dept and departments:
        for d_name in departments:
            dept_map = sections_by_dept.get(d_name) or {}
            dept_sems = sorted(active_sem_set)
            for sem in dept_sems:
                for sec in dept_map.get(str(sem), dept_map.get(sem, [])):
                    sec_str = str(sec).strip()
                    key = (d_name, sem, sec_str)
                    if sec_str and key not in seen_keys:
                        seen_keys.add(key)
                        pages.append((d_name, sem, sec_str, grouped.get(key, [])))
    else:
        default_dept = departments[0] if departments else (setup_snapshot.get("department") or "")
        for sem in sorted(semesters):
            for sec in sections_map.get(str(sem), sections_map.get(sem, [])):
                sec_str = str(sec).strip()
                key = (default_dept, sem, sec_str)
                if sec_str and key not in seen_keys:
                    seen_keys.add(key)
                    pages.append((default_dept, sem, sec_str, grouped.get(key, [])))

    for key in sorted(grouped.keys()):
        if key not in seen_keys:
            if (active_sem_set and key[1] not in active_sem_set) or (active_dept_set and key[0] not in active_dept_set):
                continue
            pages.append((key[0], key[1], key[2], grouped[key]))
    return pages


def _pdf_escape(text: str) -> str:
    clean = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
    )
    # Strip non-latin1 characters safely for standard Helvetica Type1 encoding
    clean = clean.encode("latin-1", errors="replace").decode("latin-1")
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_section_matrix(
    entries: List[Dict[str, Any]],
    saturday_enabled: bool,
    saturday_periods: List[int],
) -> Dict[str, Dict[int, List[Dict[str, Any]]]]:
    grid: Dict[str, Dict[int, List[Dict[str, Any]]]] = {d: defaultdict(list) for d in ALL_WEEK_DAYS}
    for e in entries:
        d = e["day"]
        if d in grid:
            grid[d][int(e["period_index"])].append(e)
    return grid


def generate_pdf_bytes(
    setup_snapshot: Dict[str, Any],
    entries: List[Dict[str, Any]],
    workload_report: List[Dict[str, Any]],
    is_sample: bool = True,
) -> bytes:
    """Generate a landscape A4 PDF with Days vertical, Time slots horizontal, and merged lab cells."""
    # A4 Landscape: 842 x 595 pt
    page_w, page_h = 842.0, 595.0
    college_name = setup_snapshot.get("college_name") or "College Timetable"
    departments = get_setup_departments(setup_snapshot)
    dept_header = ", ".join(departments) if departments else (setup_snapshot.get("department") or "Department")
    saturday_enabled = bool(setup_snapshot.get("saturday_enabled", False))
    saturday_periods = set(int(p) for p in (setup_snapshot.get("saturday_periods") or [0, 1, 2, 3]))

    section_pages = _collect_section_pages(setup_snapshot, entries)

    content_streams: List[bytes] = []

    margin_x = 36.0
    col_widths = [68.0, 102.0, 102.0, 46.0, 102.0, 102.0, 46.0, 102.0, 102.0]  # sum = 772

    for page_dept, sem, sec, sec_entries in section_pages:
        cmds: List[str] = []

        # Header
        cmds.append("0.06 0.09 0.16 rg")
        display_dept = page_dept or dept_header
        cmds.append("BT /F2 15 Tf 36 558 Td (%s) Tj ET" % _pdf_escape(f"{college_name} - {display_dept}"))
        cmds.append("0.28 0.33 0.41 rg")
        cmds.append("BT /F1 11 Tf 36 540 Td (%s) Tj ET" % _pdf_escape(f"Semester {sem}  |  Section {sec}  |  Weekly Timetable (9:00 AM - 4:00 PM)"))

        if is_sample:
            cmds.append("0.85 0.47 0.02 rg")
            cmds.append("BT /F2 11 Tf 610 558 Td (SAMPLE - NOT FINAL) Tj ET")
        else:
            cmds.append("0.09 0.64 0.29 rg")
            cmds.append("BT /F2 11 Tf 635 558 Td (FINAL CONFIRMED) Tj ET")

        # Table geometry
        table_top = 515.0
        header_h = 34.0
        row_h = 62.0

        # Draw Header Row background
        x = margin_x
        total_w = sum(col_widths)
        cmds.append("0.06 0.09 0.16 rg")
        cmds.append(f"{x:.2f} {table_top - header_h:.2f} {total_w:.2f} {header_h:.2f} re f")

        # Header text
        headers = ["DAY"] + [c["label"] for c in TIMETABLE_COLUMNS]
        sub_headers = [""] + [c["title"] for c in TIMETABLE_COLUMNS]
        cx = x
        for i, w in enumerate(col_widths):
            cmds.append("1 1 1 rg")
            cmds.append(f"BT /F2 7.5 Tf {cx + 4:.2f} {table_top - 14:.2f} Td ({_pdf_escape(headers[i])}) Tj ET")
            if sub_headers[i]:
                cmds.append("0.78 0.84 0.92 rg")
                cmds.append(f"BT /F1 7 Tf {cx + 4:.2f} {table_top - 25:.2f} Td ({_pdf_escape(sub_headers[i])}) Tj ET")
            cx += w

        grid = _build_section_matrix(sec_entries, saturday_enabled, list(saturday_periods))

        for r_idx, day in enumerate(ALL_WEEK_DAYS):
            y_top = table_top - header_h - r_idx * row_h
            y_bot = y_top - row_h

            # Row alternating subtle bg
            if r_idx % 2 == 1:
                cmds.append("0.98 0.99 1.00 rg")
                cmds.append(f"{x:.2f} {y_bot:.2f} {total_w:.2f} {row_h:.2f} re f")

            # Day cell
            cmds.append("0.06 0.09 0.16 rg")
            cmds.append(f"BT /F2 9 Tf {x + 6:.2f} {y_top - 34:.2f} Td ({_pdf_escape(day)}) Tj ET")

            # Build column cells (handling 2-period lab merge)
            cx = x + col_widths[0]
            col_cursor = 0
            while col_cursor < len(TIMETABLE_COLUMNS):
                col = TIMETABLE_COLUMNS[col_cursor]
                w = col_widths[col_cursor + 1]

                if col["type"] in ("break", "lunch"):
                    cmds.append("0.95 0.96 0.98 rg")
                    cmds.append(f"{cx:.2f} {y_bot:.2f} {w:.2f} {row_h:.2f} re f")
                    cmds.append("0.39 0.45 0.55 rg")
                    cmds.append(f"BT /F2 7 Tf {cx + 7:.2f} {y_top - 33:.2f} Td ({_pdf_escape(col['title'])}) Tj ET")
                    cx += w
                    col_cursor += 1
                    continue

                p_idx = col["period_index"]
                is_sat_aicte = day == "Saturday" and (not saturday_enabled or p_idx not in saturday_periods)
                if is_sat_aicte:
                    cmds.append("0.97 0.98 0.99 rg")
                    cmds.append(f"{cx:.2f} {y_bot:.2f} {w:.2f} {row_h:.2f} re f")
                    cmds.append("0.39 0.45 0.55 rg")
                    cmds.append(f"BT /F1 7.5 Tf {cx + 6:.2f} {y_top - 28:.2f} Td (AICTE) Tj ET")
                    cmds.append(f"BT /F1 7.5 Tf {cx + 6:.2f} {y_top - 39:.2f} Td (ACTIVITY) Tj ET")
                    cx += w
                    col_cursor += 1
                    continue

                cell_entries = grid[day].get(p_idx, [])
                if not cell_entries:
                    cmds.append("0.55 0.60 0.68 rg")
                    cmds.append(f"BT /F2 9 Tf {cx + (w / 2) - 2:.2f} {y_top - 33:.2f} Td (-) Tj ET")
                    cmds.append("0.82 0.85 0.90 RG 0.6 w")
                    cmds.append(f"{cx + w:.2f} {y_bot:.2f} m {cx + w:.2f} {y_top:.2f} l S")
                    cx += w
                    col_cursor += 1
                    continue

                ent = cell_entries[0]
                merged = False
                if ent.get("is_lab") and col_cursor + 1 < len(TIMETABLE_COLUMNS):
                    nxt_col = TIMETABLE_COLUMNS[col_cursor + 1]
                    if nxt_col["type"] == "teaching":
                        nxt_entries = grid[day].get(nxt_col["period_index"], [])
                        if nxt_entries and nxt_entries[0].get("subject_id") == ent.get("subject_id"):
                            merged = True
                            w = w + col_widths[col_cursor + 2]

                is_merged_cls = bool(ent.get("is_merged"))
                if ent.get("is_lab"):
                    cmds.append("0.93 0.95 1.00 rg")
                    cmds.append(f"{cx + 1:.2f} {y_bot + 1:.2f} {w - 2:.2f} {row_h - 2:.2f} re f")
                elif is_merged_cls:
                    cmds.append("0.95 0.93 1.00 rg")
                    cmds.append(f"{cx + 1:.2f} {y_bot + 1:.2f} {w - 2:.2f} {row_h - 2:.2f} re f")

                code_str = (ent.get("subject_code") or "").strip()
                name_str = (ent.get("subject_name") or "").strip()
                tag = (" (LAB)" if ent.get("is_lab") else "") + (" [M]" if is_merged_cls else "")
                if code_str:
                    line1 = f"{code_str}{tag}"
                    line2 = name_str[: (32 if merged else 17)]
                else:
                    line1 = f"{name_str[: (26 if merged else 14)]}{tag}"
                    line2 = ""
                line3 = (ent.get("faculty_name") or "")[: (32 if merged else 17)]
                room_part = (ent.get("room_name") or "")
                partners = ent.get("merged_with") or []
                if is_merged_cls and partners:
                    partner_short = "+".join(p.replace("Sem ", "") for p in partners)
                    line4 = (f"{room_part} | w/{partner_short}" if room_part else f"Merged w/{partner_short}")[: (34 if merged else 19)]
                else:
                    line4 = room_part[: (28 if merged else 15)]

                cmds.append("0.11 0.25 0.69 rg" if ent.get("is_lab") else ("0.36 0.13 0.71 rg" if is_merged_cls else "0.06 0.09 0.16 rg"))
                cmds.append(f"BT /F2 8 Tf {cx + 5:.2f} {y_top - 15:.2f} Td ({_pdf_escape(line1)}) Tj ET")
                if line2:
                    cmds.append("0.15 0.20 0.28 rg")
                    cmds.append(f"BT /F1 7.5 Tf {cx + 5:.2f} {y_top - 27:.2f} Td ({_pdf_escape(line2)}) Tj ET")
                cmds.append("0.33 0.39 0.49 rg")
                cmds.append(f"BT /F1 7 Tf {cx + 5:.2f} {y_top - (39 if line2 else 29):.2f} Td ({_pdf_escape(line3)}) Tj ET")
                if line4:
                    cmds.append("0.36 0.13 0.71 rg" if is_merged_cls else "0.33 0.39 0.49 rg")
                    cmds.append(f"BT /F1 6.5 Tf {cx + 5:.2f} {y_top - 50:.2f} Td ({_pdf_escape(line4)}) Tj ET")

                cmds.append("0.82 0.85 0.90 RG 0.6 w")
                cmds.append(f"{cx + w:.2f} {y_bot:.2f} m {cx + w:.2f} {y_top:.2f} l S")

                cx += w
                col_cursor += 2 if merged else 1

            # Row outer border lines
            cmds.append("0.78 0.82 0.88 RG 0.7 w")
            cmds.append(f"{x:.2f} {y_bot:.2f} m {x + total_w:.2f} {y_bot:.2f} l S")

        # Outer table rectangle and Day column divider
        table_bot = table_top - header_h - len(ALL_WEEK_DAYS) * row_h
        cmds.append("0.45 0.52 0.62 RG 1.0 w")
        cmds.append(f"{x:.2f} {table_bot:.2f} {total_w:.2f} {table_top - table_bot:.2f} re S")
        cmds.append(f"{x + col_widths[0]:.2f} {table_bot:.2f} m {x + col_widths[0]:.2f} {table_top:.2f} l S")

        # Footer note
        cmds.append("0.39 0.45 0.55 rg")
        cmds.append(
            "BT /F1 8 Tf 36 44 Td (%s) Tj ET"
            % _pdf_escape("Fixed Schedule: Morning Break 11:00-11:15 AM  |  Lunch Break 1:15-2:00 PM  |  6 Teaching Periods/Day")
        )
        content_streams.append("\n".join(cmds).encode("latin-1"))

    # Optional Faculty Workload Report Page
    if workload_report:
        w_cmds: List[str] = []
        w_cmds.append("0.06 0.09 0.16 rg")
        w_cmds.append("BT /F2 14 Tf 36 555 Td (%s) Tj ET" % _pdf_escape(f"{college_name} - {dept_header} | Faculty Workload Report"))
        y = 520.0
        w_cmds.append("0.06 0.09 0.16 rg 36 502 770 24 re f")
        w_cmds.append("1 1 1 rg")
        w_cmds.append("BT /F2 8.5 Tf 44 510 Td (Faculty Name) Tj ET")
        w_cmds.append("BT /F2 8.5 Tf 210 510 Td (Weekly Hrs) Tj ET")
        w_cmds.append("BT /F2 8.5 Tf 285 510 Td (Consecutive) Tj ET")
        w_cmds.append("BT /F2 8.5 Tf 365 510 Td (1-Hr Relaxations) Tj ET")
        w_cmds.append("BT /F2 8.5 Tf 475 510 Td (Classes Per Day) Tj ET")
        y = 486.0
        for row in workload_report[:20]:
            per_day_str = ", ".join(f"{d[:3]}:{c}" for d, c in (row.get("classes_per_day") or {}).items())
            w_cmds.append("0.10 0.15 0.24 rg")
            w_cmds.append(f"BT /F1 8.5 Tf 44 {y:.1f} Td ({_pdf_escape(str(row['faculty_name'])[:28])}) Tj ET")
            w_cmds.append(f"BT /F1 8.5 Tf 220 {y:.1f} Td ({row['total_weekly_hours']}) Tj ET")
            w_cmds.append(f"BT /F1 8.5 Tf 300 {y:.1f} Td ({row['consecutive_teaching_periods']}) Tj ET")
            w_cmds.append(f"BT /F1 8.5 Tf 385 {y:.1f} Td ({row['relaxation_periods_achieved']}) Tj ET")
            w_cmds.append(f"BT /F1 8 Tf 475 {y:.1f} Td ({_pdf_escape(per_day_str[:55])}) Tj ET")
            w_cmds.append(f"0.88 0.90 0.94 RG 0.5 w 36 {y - 6:.1f} m 806 {y - 6:.1f} l S")
            y -= 22.0
        content_streams.append("\n".join(w_cmds).encode("latin-1"))

    # Assemble PDF 1.4 objects
    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    f1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    f2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: List[int] = []
    pages_placeholder_id = add_obj(b"")  # will fill later

    for stream_bytes in content_streams:
        compressed = zlib.compress(stream_bytes)
        content_id = add_obj(
            f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
            + compressed
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_placeholder_id} 0 R "
            f"/MediaBox [0 0 {int(page_w)} {int(page_h)}] "
            f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_placeholder_id - 1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder_id} 0 R >>".encode("ascii"))

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: List[int] = []
    for idx, obj_bytes in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{idx} 0 obj\n".encode("ascii"))
        buf.write(obj_bytes)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buf.getvalue()


def _col_letter(idx: int) -> str:
    """1-based column index to Excel column letter (1->A, 2->B, ...)."""
    res = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res = chr(65 + rem) + res
    return res


def _build_sheet_xml(rows: List[List[str]], merges: List[str], style_grid: Dict[Tuple[int, int], int] = None) -> str:
    style_grid = style_grid or {}
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        '<cols>',
        '<col min="1" max="1" width="16" customWidth="1"/>',
        '<col min="2" max="10" width="22" customWidth="1"/>',
        '</cols>',
        '<sheetData>',
    ]
    for r_i, row in enumerate(rows, start=1):
        lines.append(f'<row r="{r_i}">')
        for c_i, val in enumerate(row, start=1):
            ref = f"{_col_letter(c_i)}{r_i}"
            st = style_grid.get((r_i, c_i), 0)
            s_attr = f' s="{st}"' if st else ""
            lines.append(f'<c r="{ref}" t="inlineStr"{s_attr}><is><t>{xml_escape(str(val))}</t></is></c>')
        lines.append('</row>')
    lines.append('</sheetData>')
    if merges:
        lines.append(f'<mergeCells count="{len(merges)}">')
        for m in merges:
            lines.append(f'<mergeCell ref="{m}"/>')
        lines.append('</mergeCells>')
    lines.append('</worksheet>')
    return "\n".join(lines)


def generate_excel_bytes(
    setup_snapshot: Dict[str, Any],
    entries: List[Dict[str, Any]],
    workload_report: List[Dict[str, Any]],
    is_sample: bool = True,
) -> bytes:
    """Generate a valid .xlsx workbook with Section sheets, Faculty-wise sheet, Overall sheet, and Workload report."""
    college_name = setup_snapshot.get("college_name") or "College Timetable"
    departments = get_setup_departments(setup_snapshot)
    dept_header = ", ".join(departments) if departments else (setup_snapshot.get("department") or "Department")
    saturday_enabled = bool(setup_snapshot.get("saturday_enabled", False))
    saturday_periods = set(int(p) for p in (setup_snapshot.get("saturday_periods") or [0, 1, 2, 3]))
    banner = "SAMPLE - NOT FINAL" if is_sample else "FINAL CONFIRMED TIMETABLE"

    section_pages = _collect_section_pages(setup_snapshot, entries)
    used_sheet_names: Set[str] = set()
    sheets: List[Tuple[str, str]] = []

    # 1. Separate sheets per (Department, Semester, Section)
    for page_dept, sem, sec_str, sec_entries in section_pages:
        display_dept = page_dept or dept_header
        grid = _build_section_matrix(sec_entries, saturday_enabled, list(saturday_periods))
        rows: List[List[str]] = [
            [f"{college_name} - {display_dept} | Semester {sem} Section {sec_str} | {banner}"],
            ["DAY"] + [f"{c['title']} ({c['label']})" for c in TIMETABLE_COLUMNS],
        ]
        merges = ["A1:I1"]
        style_grid: Dict[Tuple[int, int], int] = {(1, 1): 1}
        for c_i in range(1, 10):
            style_grid[(2, c_i)] = 1

        for d_idx, day in enumerate(ALL_WEEK_DAYS):
            r_num = 3 + d_idx
            row = [day]
            style_grid[(r_num, 1)] = 2
            col_cursor = 0
            while col_cursor < len(TIMETABLE_COLUMNS):
                col = TIMETABLE_COLUMNS[col_cursor]
                c_num = 2 + col_cursor
                if col["type"] in ("break", "lunch"):
                    row.append(col["title"])
                    style_grid[(r_num, c_num)] = 3
                    col_cursor += 1
                    continue
                p_idx = col["period_index"]
                if day == "Saturday" and (not saturday_enabled or p_idx not in saturday_periods):
                    row.append("AICTE ACTIVITY")
                    style_grid[(r_num, c_num)] = 3
                    col_cursor += 1
                    continue
                cell_entries = grid[day].get(p_idx, [])
                if not cell_entries:
                    row.append("-")
                    style_grid[(r_num, c_num)] = 2
                    col_cursor += 1
                    continue
                ent = cell_entries[0]
                subj_title = f"{ent['subject_code']} - {ent['subject_name']}" if ent.get("subject_code") else ent["subject_name"]
                text = f"{subj_title} ({ent['faculty_name']})" + (f" [{ent['room_name']}]" if ent.get("room_name") else "")
                if ent.get("is_merged"):
                    partners = ent.get("merged_with") or []
                    text += f" [MERGED w/ {', '.join(partners)}]" if partners else " [MERGED]"
                merged = False
                if ent.get("is_lab") and col_cursor + 1 < len(TIMETABLE_COLUMNS):
                    nxt_col = TIMETABLE_COLUMNS[col_cursor + 1]
                    if nxt_col["type"] == "teaching":
                        nxt_entries = grid[day].get(nxt_col["period_index"], [])
                        if nxt_entries and nxt_entries[0].get("subject_id") == ent.get("subject_id"):
                            merged = True
                if merged:
                    row.append(text + " [LAB]")
                    row.append("")
                    style_grid[(r_num, c_num)] = 4
                    style_grid[(r_num, c_num + 1)] = 4
                    merges.append(f"{_col_letter(c_num)}{r_num}:{_col_letter(c_num + 1)}{r_num}")
                    col_cursor += 2
                else:
                    row.append(text)
                    style_grid[(r_num, c_num)] = 4 if ent.get("is_lab") else 2
                    col_cursor += 1
            rows.append(row)

        raw_title = f"{display_dept} {sem}-{sec_str}" if len(departments) > 1 else f"Sem {sem} Sec {sec_str}"
        sheet_title = _safe_sheet_name(raw_title, used_sheet_names)
        sheets.append((sheet_title, _build_sheet_xml(rows, merges, style_grid)))

    # 2. Faculty-Wise Timetable Sheet (deduplicating merged classes so combined branches show in one cell)
    fac_entries: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in entries:
        fac_entries[f"{e['faculty_name']} ({e['faculty_id']})"].append(e)

    fac_rows: List[List[str]] = [[f"Faculty-Wise Timetable | {dept_header} | {banner}"]]
    fac_merges = ["A1:I1"]
    fac_styles: Dict[Tuple[int, int], int] = {(1, 1): 1}
    row_ptr = 2
    for fac_label, f_items in sorted(fac_entries.items()):
        fac_rows.append([fac_label])
        fac_styles[(row_ptr, 1)] = 1
        fac_merges.append(f"A{row_ptr}:I{row_ptr}")
        row_ptr += 1
        fac_rows.append(["DAY"] + [f"{c['title']} ({c['label']})" for c in TIMETABLE_COLUMNS])
        for c_i in range(1, 10):
            fac_styles[(row_ptr, c_i)] = 1
        row_ptr += 1
        f_grid = _build_section_matrix(f_items, saturday_enabled, list(saturday_periods))
        for day in ALL_WEEK_DAYS:
            row = [day]
            for col in TIMETABLE_COLUMNS:
                if col["type"] in ("break", "lunch"):
                    row.append(col["title"])
                else:
                    p_idx = col["period_index"]
                    c_list = f_grid[day].get(p_idx, [])
                    if c_list:
                        first = c_list[0]
                        subj_ref = first.get("subject_code") or first.get("subject_name") or "Subject"
                        cls_labels = []
                        seen_cls: Set[str] = set()
                        for ce in c_list:
                            ce_dept = get_item_department(ce, setup_snapshot)
                            lbl = f"{ce_dept} {ce['semester']}-{ce['section']}" if ce_dept else f"Sem {ce['semester']} {ce['section']}"
                            if lbl not in seen_cls:
                                seen_cls.add(lbl)
                                cls_labels.append(lbl)
                        merged_tag = " [MERGED]" if len(cls_labels) > 1 or first.get("is_merged") else ""
                        row.append(f"{' + '.join(cls_labels)}: {subj_ref} ({first.get('room_name') or 'Room'}){merged_tag}")
                    elif day == "Saturday" and (not saturday_enabled or p_idx not in saturday_periods):
                        row.append("AICTE ACTIVITY")
                    else:
                        row.append("-")
            fac_rows.append(row)
            row_ptr += 1
        fac_rows.append([""])
        row_ptr += 1

    sheets.append((_safe_sheet_name("Faculty Timetable", used_sheet_names), _build_sheet_xml(fac_rows, fac_merges, fac_styles)))

    # 3. Overall Timetable Sheet (includes Department & Merged columns)
    overall_rows: List[List[str]] = [
        [f"Overall Timetable | {dept_header} | {banner}"],
        ["Department", "Semester", "Section", "Day", "Period / Time", "Subject Code", "Subject Name", "Type", "Faculty", "Room/Lab", "Merged"],
    ]
    overall_styles: Dict[Tuple[int, int], int] = {(1, 1): 1}
    for c_i in range(1, 12):
        overall_styles[(2, c_i)] = 1
    for e in sorted(
        entries,
        key=lambda x: (
            get_item_department(x, setup_snapshot),
            int(x["semester"]),
            str(x["section"]),
            ALL_WEEK_DAYS.index(x["day"]),
            int(x["period_index"]),
        ),
    ):
        e_dept = get_item_department(e, setup_snapshot)
        merged_str = (
            f"Yes ({', '.join(e.get('merged_with') or [])})"
            if e.get("is_merged") and (e.get("merged_with") or [])
            else ("Yes" if e.get("is_merged") else "-")
        )
        overall_rows.append([
            e_dept or "-",
            f"Sem {e['semester']}",
            str(e["section"]),
            e["day"],
            e.get("slot_label") or f"Period {int(e['period_index']) + 1}",
            e.get("subject_code") or "-",
            e["subject_name"],
            e["subject_type"],
            f"{e['faculty_name']} ({e['faculty_id']})",
            e.get("room_name") or "-",
            merged_str,
        ])
    sheets.append((_safe_sheet_name("Overall Timetable", used_sheet_names), _build_sheet_xml(overall_rows, ["A1:K1"], overall_styles)))

    # 4. Faculty Workload Report Sheet
    wl_rows: List[List[str]] = [
        [f"Faculty Workload Report | {dept_header} | {banner}"],
        ["Faculty ID", "Faculty Name", "Total Weekly Hours", "Consecutive Periods", "1-Hr Relaxations Achieved", "Classes Per Day"],
    ]
    wl_styles: Dict[Tuple[int, int], int] = {(1, 1): 1}
    for c_i in range(1, 7):
        wl_styles[(2, c_i)] = 1
    for w in workload_report:
        per_day_str = ", ".join(f"{d}: {c}" for d, c in (w.get("classes_per_day") or {}).items())
        wl_rows.append([
            w["faculty_id"],
            w["faculty_name"],
            str(w["total_weekly_hours"]),
            str(w["consecutive_teaching_periods"]),
            str(w["relaxation_periods_achieved"]),
            per_day_str,
        ])
    sheets.append((_safe_sheet_name("Workload Report", used_sheet_names), _build_sheet_xml(wl_rows, ["A1:F1"], wl_styles)))

    # Package as .xlsx ZIP archive
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        content_types = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
        ]
        wb_sheets = []
        wb_rels = []
        for idx, (title, xml_str) in enumerate(sheets, start=1):
            safe_title = xml_escape(title)
            content_types.append(
                f'<Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            wb_sheets.append(f'<sheet name="{safe_title}" sheetId="{idx}" r:id="rId{idx}"/>')
            wb_rels.append(
                f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>'
            )
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", xml_str.encode("utf-8"))

        content_types.append("</Types>")
        zf.writestr("[Content_Types].xml", "\n".join(content_types).encode("utf-8"))

        zf.writestr(
            "_rels/.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                "</Relationships>"
            ).encode("utf-8"),
        )

        zf.writestr(
            "xl/workbook.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f"<sheets>{''.join(wb_sheets)}</sheets></workbook>"
            ).encode("utf-8"),
        )

        styles_rel = f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f"{''.join(wb_rels)}{styles_rel}</Relationships>"
            ).encode("utf-8"),
        )

        # Minimal valid styles.xml with 5 styles: 0=default, 1=header(dark), 2=normal-bordered, 3=break(gray), 4=lab(blue tint)
        styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="2">
    <font><sz val="10"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF0F172A"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEFF6FF"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border><left style="thin"><color rgb="FFCBD5E1"/></left><right style="thin"><color rgb="FFCBD5E1"/></right><top style="thin"><color rgb="FFCBD5E1"/></top><bottom style="thin"><color rgb="FFCBD5E1"/></bottom></border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
  </cellXfs>
</styleSheet>"""
        zf.writestr("xl/styles.xml", styles_xml.encode("utf-8"))

    return buf.getvalue()
