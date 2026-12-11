import React from 'react';
import { Edit2 } from 'lucide-react';
import { motion } from 'motion/react';
import { ALL_WEEK_DAYS, TIMETABLE_COLUMNS, type TimetableEntry } from '../types';

interface SectionGridProps {
  semester: number;
  section: string;
  entries: TimetableEntry[];
  saturdayEnabled: boolean;
  saturdayPeriods: number[];
  editable?: boolean;
  highlightSlot?: { day: string; period_index: number } | null;
  onEditEntry?: (entry: TimetableEntry) => void;
  animateKey?: number;
  animateDelay?: number;
}

export const SectionTimetableGrid: React.FC<SectionGridProps> = ({
  semester,
  section,
  entries,
  saturdayEnabled,
  saturdayPeriods,
  editable = false,
  highlightSlot = null,
  onEditEntry,
  animateKey = 0,
  animateDelay = 0,
}) => {
  const byDayPeriod: Record<string, Record<number, TimetableEntry[]>> = {};
  for (const d of ALL_WEEK_DAYS) byDayPeriod[d] = {};
  for (const e of entries) {
    if (e.semester === semester && e.section === section && byDayPeriod[e.day]) {
      if (!byDayPeriod[e.day][e.period_index]) byDayPeriod[e.day][e.period_index] = [];
      byDayPeriod[e.day][e.period_index].push(e);
    }
  }

  return (
    <motion.div
      key={`sec-${semester}-${section}-${animateKey}`}
      initial={animateKey > 0 ? { opacity: 0, y: 22, scale: 0.98 } : false}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.48, delay: animateDelay, ease: [0.22, 1, 0.36, 1] }}
      className={`bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden ${
        animateKey > 0 ? 'ring-2 ring-blue-500/20 dark:ring-blue-400/25 shadow-md' : ''
      }`}
    >
      <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between">
        <div className="font-display text-base font-bold text-slate-900 dark:text-slate-100">
          Semester {semester} · Section {section}
        </div>
        <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">
          Days Vertical · Time Horizontal · 6 Teaching Periods/Day
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs min-w-[960px]">
          <thead>
            <tr className="bg-slate-900 dark:bg-slate-950 text-white">
              <th className="py-3 px-3 text-left font-semibold border border-slate-700 w-28">DAY</th>
              {TIMETABLE_COLUMNS.map((col) => (
                <th
                  key={col.key}
                  className={`py-2.5 px-2 text-center border border-slate-700 ${
                    col.type === 'teaching' ? 'min-w-[122px]' : 'w-20 bg-slate-800'
                  }`}
                >
                  <div className="font-semibold">{col.title}</div>
                  <div className="font-mono-tabular text-[10px] text-slate-300 mt-0.5">{col.label}</div>
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {ALL_WEEK_DAYS.map((day, dIdx) => {
              const cells: React.ReactNode[] = [];
              let cIdx = 0;

              while (cIdx < TIMETABLE_COLUMNS.length) {
                const col = TIMETABLE_COLUMNS[cIdx];

                if (col.type === 'break' || col.type === 'lunch') {
                  cells.push(
                    <td
                      key={`${day}-${col.key}`}
                      className="p-2 text-center border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 font-semibold tracking-wide"
                    >
                      {col.title}
                    </td>
                  );
                  cIdx += 1;
                  continue;
                }

                const pIdx = col.period_index!;
                const isSatAicte =
                  day === 'Saturday' && (!saturdayEnabled || !saturdayPeriods.includes(pIdx));

                if (isSatAicte) {
                  cells.push(
                    <td
                      key={`${day}-${col.key}`}
                      className="p-2 text-center border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/80 text-slate-600 dark:text-slate-400 font-medium"
                    >
                      AICTE ACTIVITY
                    </td>
                  );
                  cIdx += 1;
                  continue;
                }

                const cellList = byDayPeriod[day]?.[pIdx] || [];
                if (cellList.length === 0) {
                  cells.push(
                    <td
                      key={`${day}-${col.key}`}
                      className="p-2 text-center border border-slate-200 dark:border-slate-800 text-slate-400 dark:text-slate-500"
                    >
                      Free
                    </td>
                  );
                  cIdx += 1;
                  continue;
                }

                const ent = cellList[0];
                let colSpan = 1;
                if (ent.is_lab && cIdx + 1 < TIMETABLE_COLUMNS.length) {
                  const nxtCol = TIMETABLE_COLUMNS[cIdx + 1];
                  if (nxtCol.type === 'teaching' && nxtCol.period_index !== null) {
                    const nxtList = byDayPeriod[day]?.[nxtCol.period_index] || [];
                    if (nxtList.length > 0 && nxtList[0].subject_id === ent.subject_id) {
                      colSpan = 2;
                    }
                  }
                }

                const isHighlighted =
                  highlightSlot &&
                  highlightSlot.day === day &&
                  (highlightSlot.period_index === pIdx ||
                    (colSpan === 2 && highlightSlot.period_index === pIdx + 1));

                const hasCode = Boolean(ent.subject_code && ent.subject_code.trim());

                cells.push(
                  <td
                    key={`${day}-${col.key}`}
                    colSpan={colSpan}
                    className={`p-2 border border-slate-200 dark:border-slate-800 align-top transition-colors ${
                      ent.is_lab
                        ? 'bg-blue-50/70 dark:bg-blue-950/40'
                        : 'bg-white dark:bg-slate-900'
                    } ${isHighlighted ? 'ring-2 ring-inset ring-red-500 bg-red-50 dark:bg-red-950/50' : ''}`}
                  >
                    <div className="flex items-start justify-between gap-1">
                      <div className="space-y-0.5 min-w-0">
                        <div className="font-mono-tabular font-bold text-slate-900 dark:text-slate-100 truncate">
                          {hasCode ? ent.subject_code : ent.subject_name}
                          {ent.is_lab ? ' (LAB)' : ''}
                          {ent.is_manual_edit ? ' *' : ''}
                        </div>
                        {hasCode && (
                          <div className="font-medium text-slate-800 dark:text-slate-200 leading-snug">
                            {ent.subject_name}
                          </div>
                        )}
                        <div className="text-[11px] text-slate-600 dark:text-slate-400">
                          {ent.faculty_name}
                          {ent.room_name ? ` · ${ent.room_name}` : ''}
                        </div>
                      </div>
                      {editable && onEditEntry && (
                        <button
                          type="button"
                          onClick={() => onEditEntry(ent)}
                          title="Edit slot"
                          className="no-print p-1 text-slate-400 hover:text-blue-700 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-slate-800 rounded shrink-0 cursor-pointer"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                );

                cIdx += colSpan;
              }

              return (
                <tr
                  key={day}
                  className={
                    dIdx % 2 === 1
                      ? 'bg-slate-50/40 dark:bg-slate-900/60'
                      : 'bg-white dark:bg-slate-900'
                  }
                >
                  <td className="py-3 px-3 font-display font-bold text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60">
                    {day}
                  </td>
                  {cells}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </motion.div>
  );
};

interface FacultyGridProps {
  facultyId: string;
  facultyName: string;
  entries: TimetableEntry[];
  saturdayEnabled: boolean;
  saturdayPeriods: number[];
  animateKey?: number;
  animateDelay?: number;
}

export const FacultyTimetableGrid: React.FC<FacultyGridProps> = ({
  facultyId,
  facultyName,
  entries,
  saturdayEnabled,
  saturdayPeriods,
  animateKey = 0,
  animateDelay = 0,
}) => {
  const byDayPeriod: Record<string, Record<number, TimetableEntry[]>> = {};
  for (const d of ALL_WEEK_DAYS) byDayPeriod[d] = {};
  for (const e of entries) {
    if (e.faculty_id === facultyId && byDayPeriod[e.day]) {
      if (!byDayPeriod[e.day][e.period_index]) byDayPeriod[e.day][e.period_index] = [];
      byDayPeriod[e.day][e.period_index].push(e);
    }
  }

  return (
    <motion.div
      key={`fac-${facultyId}-${animateKey}`}
      initial={animateKey > 0 ? { opacity: 0, y: 22, scale: 0.98 } : false}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.48, delay: animateDelay, ease: [0.22, 1, 0.36, 1] }}
      className={`bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden ${
        animateKey > 0 ? 'ring-2 ring-blue-500/20 dark:ring-blue-400/25 shadow-md' : ''
      }`}
    >
      <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between">
        <div className="font-display text-base font-bold text-slate-900 dark:text-slate-100">
          {facultyName}{' '}
          <span className="font-mono-tabular text-xs text-slate-500 dark:text-slate-400">· {facultyId}</span>
        </div>
        <div className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
          Total Weekly Hours: {entries.filter((e) => e.faculty_id === facultyId).length}h
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs min-w-[960px]">
          <thead>
            <tr className="bg-slate-900 dark:bg-slate-950 text-white">
              <th className="py-3 px-3 text-left font-semibold border border-slate-700 w-28">DAY</th>
              {TIMETABLE_COLUMNS.map((col) => (
                <th
                  key={col.key}
                  className={`py-2.5 px-2 text-center border border-slate-700 ${
                    col.type === 'teaching' ? 'min-w-[122px]' : 'w-20 bg-slate-800'
                  }`}
                >
                  <div className="font-semibold">{col.title}</div>
                  <div className="font-mono-tabular text-[10px] text-slate-300 mt-0.5">{col.label}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ALL_WEEK_DAYS.map((day) => {
              const cells: React.ReactNode[] = [];
              let cIdx = 0;
              while (cIdx < TIMETABLE_COLUMNS.length) {
                const col = TIMETABLE_COLUMNS[cIdx];
                if (col.type === 'break' || col.type === 'lunch') {
                  cells.push(
                    <td
                      key={`${day}-${col.key}`}
                      className="p-2 text-center border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 font-semibold"
                    >
                      {col.title}
                    </td>
                  );
                  cIdx += 1;
                  continue;
                }
                const pIdx = col.period_index!;
                if (day === 'Saturday' && (!saturdayEnabled || !saturdayPeriods.includes(pIdx))) {
                  cells.push(
                    <td
                      key={`${day}-${col.key}`}
                      className="p-2 text-center border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/80 text-slate-500 dark:text-slate-400"
                    >
                      AICTE ACTIVITY
                    </td>
                  );
                  cIdx += 1;
                  continue;
                }
                const list = byDayPeriod[day]?.[pIdx] || [];
                if (list.length === 0) {
                  cells.push(
                    <td
                      key={`${day}-${col.key}`}
                      className="p-2 text-center border border-slate-200 dark:border-slate-800 text-slate-400 dark:text-slate-500"
                    >
                      Free
                    </td>
                  );
                  cIdx += 1;
                  continue;
                }
                const ent = list[0];
                let colSpan = 1;
                if (ent.is_lab && cIdx + 1 < TIMETABLE_COLUMNS.length) {
                  const nxtCol = TIMETABLE_COLUMNS[cIdx + 1];
                  if (nxtCol.type === 'teaching' && nxtCol.period_index !== null) {
                    const nxt = byDayPeriod[day]?.[nxtCol.period_index] || [];
                    if (
                      nxt.length > 0 &&
                      nxt[0].subject_id === ent.subject_id &&
                      nxt[0].semester === ent.semester &&
                      nxt[0].section === ent.section
                    ) {
                      colSpan = 2;
                    }
                  }
                }
                cells.push(
                  <td
                    key={`${day}-${col.key}`}
                    colSpan={colSpan}
                    className={`p-2 border border-slate-200 dark:border-slate-800 align-top ${
                      ent.is_lab
                        ? 'bg-blue-50/70 dark:bg-blue-950/40'
                        : 'bg-white dark:bg-slate-900'
                    }`}
                  >
                    <div className="font-mono-tabular font-bold text-slate-900 dark:text-slate-100">
                      Sem {ent.semester} · Sec {ent.section}
                    </div>
                    <div className="font-medium text-slate-800 dark:text-slate-200">
                      {ent.subject_code || ent.subject_name} {ent.is_lab ? '(LAB)' : ''}
                    </div>
                    <div className="text-[11px] text-slate-600 dark:text-slate-400">{ent.room_name || 'Room'}</div>
                  </td>
                );
                cIdx += colSpan;
              }
              return (
                <tr key={day}>
                  <td className="py-3 px-3 font-display font-bold text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60">
                    {day}
                  </td>
                  {cells}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </motion.div>
  );
};
