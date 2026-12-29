import React from 'react';
import {
  ArrowRight,
  BookOpen,
  Building2,
  CalendarClock,
  FolderCheck,
  History,
  PlusCircle,
  Users,
} from 'lucide-react';
import type { FinalizedTimetable, TimetableSetup, ViewRoute } from '../types';

interface DashboardProps {
  latestSetup: TimetableSetup | null;
  departmentsCount: number;
  facultyCount: number;
  subjectsCount: number;
  roomsCount: number;
  finalizedList: FinalizedTimetable[];
  onStartNew: () => void;
  onContinueSetup: () => void;
  onNavigate: (view: ViewRoute) => void;
}

export const Dashboard: React.FC<DashboardProps> = ({
  latestSetup,
  departmentsCount,
  facultyCount,
  subjectsCount,
  roomsCount,
  finalizedList,
  onStartNew,
  onContinueSetup,
  onNavigate,
}) => {
  const latestDeptLabel = latestSetup
    ? latestSetup.departments && latestSetup.departments.length > 0
      ? latestSetup.departments.join(', ')
      : latestSetup.department
    : '';
  const canContinue = Boolean(
    latestSetup &&
      (latestDeptLabel ||
        latestSetup.college_name ||
        latestSetup.semesters.length > 0 ||
        latestSetup.current_step > 1 ||
        latestSetup.assignments.length > 0)
  );

  return (
    <div className="max-w-[1440px] mx-auto px-6 py-8 space-y-8">
      {/* Hero / Workspace Summary */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-8 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
        <div className="space-y-2 max-w-2xl">
          <p className="text-xs font-medium text-blue-700 dark:text-blue-400 tracking-wide">
            Academic Scheduling Workspace · Fixed Schedule 9:00 AM – 4:00 PM
          </p>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-slate-900 dark:text-slate-100 tracking-tight text-balance">
            College Automatic Timetable Generator
          </h1>
          <p className="text-sm sm:text-base text-slate-600 dark:text-slate-300 leading-relaxed">
            Generate clash-free semester and section timetables across your department with global faculty
            conflict prevention, separate working days for distinct laboratory subjects, one-hour faculty
            relaxation optimization, and verified PDF &amp; Excel exports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={onStartNew}
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            <PlusCircle className="w-4 h-4" />
            Create New Timetable
          </button>
          {canContinue && latestSetup && (
            <button
              type="button"
              onClick={onContinueSetup}
              className="inline-flex items-center gap-2 px-5 py-2.5 bg-slate-900 dark:bg-slate-800 hover:bg-slate-800 dark:hover:bg-slate-700 text-white text-sm font-semibold rounded-lg border border-transparent dark:border-slate-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <History className="w-4 h-4" />
              Continue Previous Setup (Step {latestSetup.current_step} of 10)
            </button>
          )}
        </div>
      </section>

      {/* Summary Metrics Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Saved Departments &amp; Rooms</div>
          <div className="mt-2 font-display text-2xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
            {departmentsCount}{' '}
            <span className="text-sm font-normal text-slate-500 dark:text-slate-400">depts · {roomsCount} rooms</span>
          </div>
        </div>
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Permanent Faculty Records</div>
          <div className="mt-2 font-display text-2xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
            {facultyCount}
          </div>
        </div>
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Permanent Subject Catalog</div>
          <div className="mt-2 font-display text-2xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
            {subjectsCount}
          </div>
        </div>
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Confirmed Final Timetables</div>
          <div className="mt-2 font-display text-2xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
            {finalizedList.length}
          </div>
        </div>
      </section>

      {/* 6 Primary Dashboard Actions */}
      <section className="space-y-4">
        <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">Quick Actions</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <button
            type="button"
            onClick={onStartNew}
            className="text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-600 dark:hover:border-blue-500 rounded-xl p-6 transition-colors group cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <PlusCircle className="w-5 h-5 text-blue-700 dark:text-blue-400" />
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors" />
            </div>
            <h3 className="mt-4 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              1. Create New Timetable
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Start a guided step-by-step setup for a department, semesters, sections, faculty, and subjects.
            </p>
          </button>

          <button
            type="button"
            onClick={onContinueSetup}
            disabled={!canContinue}
            className={`text-left bg-white dark:bg-slate-900 border rounded-xl p-6 transition-colors group ${
              canContinue
                ? 'border-slate-200 dark:border-slate-800 hover:border-blue-600 dark:hover:border-blue-500 cursor-pointer'
                : 'border-slate-200 dark:border-slate-800 opacity-60 cursor-not-allowed'
            }`}
          >
            <div className="flex items-center justify-between">
              <History className="w-5 h-5 text-slate-700 dark:text-slate-300" />
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors" />
            </div>
            <h3 className="mt-4 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              2. Continue Previous Setup
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              {canContinue && latestSetup
                ? `Resume ${latestDeptLabel || 'Draft'} · Step ${latestSetup.current_step} of 10 · Status: ${latestSetup.status.replace('_', ' ')}`
                : 'No active previous setup saved yet. Create a new timetable to begin.'}
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('departments')}
            className="text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-600 dark:hover:border-blue-500 rounded-xl p-6 transition-colors group cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <Building2 className="w-5 h-5 text-slate-700 dark:text-slate-300" />
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors" />
            </div>
            <h3 className="mt-4 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              3. Manage Departments &amp; Rooms
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Configure engineering departments, lecture classrooms, and dedicated laboratory rooms.
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('faculty')}
            className="text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-600 dark:hover:border-blue-500 rounded-xl p-6 transition-colors group cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <Users className="w-5 h-5 text-slate-700 dark:text-slate-300" />
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors" />
            </div>
            <h3 className="mt-4 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              4. Manage Faculty
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Add, edit, search, and permanently store faculty IDs, availability days, and period preferences.
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('subjects')}
            className="text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-600 dark:hover:border-blue-500 rounded-xl p-6 transition-colors group cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <BookOpen className="w-5 h-5 text-slate-700 dark:text-slate-300" />
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors" />
            </div>
            <h3 className="mt-4 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              5. Manage Subjects
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Maintain reusable master subjects (Theory, Lab, Practical, Project) with optional subject codes.
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('saved')}
            className="text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-600 dark:hover:border-blue-500 rounded-xl p-6 transition-colors group cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <FolderCheck className="w-5 h-5 text-slate-700 dark:text-slate-300" />
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors" />
            </div>
            <h3 className="mt-4 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              6. View Saved Timetables
            </h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Inspect confirmed final timetables, export PDF &amp; Excel reports, or print landscape grids.
            </p>
          </button>
        </div>
      </section>

      {/* Fixed Daily Schedule Reference */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
        <div className="flex items-center gap-2 mb-4">
          <CalendarClock className="w-4 h-4 text-blue-700 dark:text-blue-400" />
          <h2 className="font-display text-base font-bold text-slate-900 dark:text-slate-100">
            Fixed College Daily Timings (Automatically Configured)
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse border border-slate-200 dark:border-slate-700">
            <thead>
              <tr className="bg-slate-900 dark:bg-slate-950 text-white">
                <th className="p-2.5 text-left border border-slate-700">Period 1</th>
                <th className="p-2.5 text-left border border-slate-700">Period 2</th>
                <th className="p-2.5 text-center border border-slate-700 bg-slate-800">Morning Break</th>
                <th className="p-2.5 text-left border border-slate-700">Period 3</th>
                <th className="p-2.5 text-left border border-slate-700">Period 4</th>
                <th className="p-2.5 text-center border border-slate-700 bg-slate-800">Lunch</th>
                <th className="p-2.5 text-left border border-slate-700">Period 5</th>
                <th className="p-2.5 text-left border border-slate-700">Period 6</th>
              </tr>
            </thead>
            <tbody>
              <tr className="font-mono-tabular text-slate-800 dark:text-slate-200">
                <td className="p-2.5 border border-slate-200 dark:border-slate-700">9:00–10:00 AM</td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700">10:00–11:00 AM</td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700 text-center bg-slate-100 dark:bg-slate-800 font-semibold text-slate-700 dark:text-slate-300">
                  11:00–11:15 AM
                </td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700">11:15 AM–12:15 PM</td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700">12:15–1:15 PM</td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700 text-center bg-slate-100 dark:bg-slate-800 font-semibold text-slate-700 dark:text-slate-300">
                  1:15–2:00 PM
                </td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700">2:00–3:00 PM</td>
                <td className="p-2.5 border border-slate-200 dark:border-slate-700">3:00–4:00 PM</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
