import React, { useState } from 'react';
import { CheckCircle2, FileSpreadsheet, FileText, Printer } from 'lucide-react';
import { api } from '../api';
import type { FinalizedTimetable, TimetableSetup } from '../types';
import { FacultyTimetableGrid, SectionTimetableGrid } from './TimetableGrid';

interface SavedTimetablesProps {
  finalizedList: FinalizedTimetable[];
  setupsList: TimetableSetup[];
  onResumeSetup: (setup: TimetableSetup) => void;
}

export const SavedTimetables: React.FC<SavedTimetablesProps> = ({
  finalizedList,
  setupsList,
  onResumeSetup,
}) => {
  const [selectedFinal, setSelectedFinal] = useState<FinalizedTimetable | null>(
    finalizedList[0] || null
  );
  const [viewMode, setViewMode] = useState<'section' | 'faculty'>('section');

  const activeFinal = selectedFinal
    ? finalizedList.find((f) => f.id === selectedFinal.id) || finalizedList[0] || null
    : finalizedList[0] || null;

  const activeDrafts = setupsList.filter((s) => s.status !== 'finalized');

  return (
    <div className="max-w-[1440px] mx-auto px-6 py-8 space-y-8">
      <div className="no-print">
        <h1 className="font-display text-2xl font-bold text-slate-900 dark:text-slate-100">
          Saved &amp; Confirmed Timetables
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          View confirmed final timetables, export verified PDF or Excel workbooks, or resume draft setups.
        </p>
      </div>

      {/* Confirmed Final Timetables */}
      <section className="space-y-4">
        <h2 className="no-print font-display text-lg font-bold text-slate-900 dark:text-slate-100">
          Confirmed Final Timetables ({finalizedList.length})
        </h2>

        {finalizedList.length === 0 ? (
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-8 text-center text-sm text-slate-600 dark:text-slate-400">
            No confirmed final timetables yet. Complete the setup wizard and confirm a validated sample timetable.
          </div>
        ) : (
          <div className="space-y-6">
            <div className="no-print grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {finalizedList.map((f) => {
                const isSelected = activeFinal?.id === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setSelectedFinal(f)}
                    className={`text-left p-5 rounded-xl border transition-colors cursor-pointer ${
                      isSelected
                        ? 'bg-blue-50/50 dark:bg-blue-950/40 border-blue-600 dark:border-blue-500'
                        : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-slate-400 dark:hover:border-slate-600'
                    }`}
                  >
                    <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                      <CheckCircle2 className="w-4 h-4" />
                      FINAL CONFIRMED
                    </div>
                    <div className="mt-2 font-display text-base font-bold text-slate-900 dark:text-slate-100">
                      {f.department} {f.college_name ? `· ${f.college_name}` : ''}
                    </div>
                    <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      Semesters: {f.setup_snapshot.semesters.join(', ')} · Confirmed{' '}
                      {new Date(f.confirmed_at).toLocaleDateString()}
                    </div>
                  </button>
                );
              })}
            </div>

            {activeFinal && (
              <div className="space-y-5 print-container">
                <div className="no-print bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
                  <div>
                    <div className="text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                      CONFIRMED FINAL TIMETABLE · VALIDATED
                    </div>
                    <h3 className="font-display text-xl font-bold text-slate-900 dark:text-slate-100">
                      {activeFinal.college_name || 'College Timetable'} · {activeFinal.department}
                    </h3>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg mr-2">
                      <button
                        type="button"
                        onClick={() => setViewMode('section')}
                        className={`px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer ${
                          viewMode === 'section'
                            ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                            : 'text-slate-600 dark:text-slate-300'
                        }`}
                      >
                        Section-wise
                      </button>
                      <button
                        type="button"
                        onClick={() => setViewMode('faculty')}
                        className={`px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer ${
                          viewMode === 'faculty'
                            ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                            : 'text-slate-600 dark:text-slate-300'
                        }`}
                      >
                        Faculty-wise
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={() => void api.exportFinalizedPdf(activeFinal)}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-xs font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <FileText className="w-4 h-4" />
                      Download PDF
                    </button>
                    <button
                      type="button"
                      onClick={() => void api.exportFinalizedExcel(activeFinal)}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 dark:bg-emerald-600 dark:hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <FileSpreadsheet className="w-4 h-4" />
                      Download Excel
                    </button>
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 dark:bg-slate-800 hover:bg-slate-800 dark:hover:bg-slate-700 text-white text-xs font-semibold rounded-lg border border-transparent dark:border-slate-700 whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <Printer className="w-4 h-4" />
                      Print
                    </button>
                  </div>
                </div>

                {viewMode === 'section' ? (
                  <div className="space-y-6">
                    {activeFinal.setup_snapshot.semesters.flatMap((sem) =>
                      (activeFinal.setup_snapshot.sections[String(sem)] || []).map((sec) => (
                        <SectionTimetableGrid
                          key={`${sem}-${sec}`}
                          semester={sem}
                          section={sec}
                          entries={activeFinal.entries}
                          saturdayEnabled={activeFinal.setup_snapshot.saturday_enabled}
                          saturdayPeriods={activeFinal.setup_snapshot.saturday_periods}
                        />
                      ))
                    )}
                  </div>
                ) : (
                  <div className="space-y-6">
                    {Array.from(
                      new Map(activeFinal.entries.map((e) => [e.faculty_id, e.faculty_name])).entries()
                    ).map(([fid, fname]) => (
                      <FacultyTimetableGrid
                        key={fid}
                        facultyId={fid}
                        facultyName={fname}
                        entries={activeFinal.entries}
                        saturdayEnabled={activeFinal.setup_snapshot.saturday_enabled}
                        saturdayPeriods={activeFinal.setup_snapshot.saturday_periods}
                      />
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Draft Setups */}
      {activeDrafts.length > 0 && (
        <section className="no-print space-y-3">
          <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
            Saved In-Progress Setups ({activeDrafts.length})
          </h2>
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl divide-y divide-slate-100 dark:divide-slate-800">
            {activeDrafts.map((s) => (
              <div key={s.id} className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                    {s.department || 'Untitled Setup'} · Step {s.current_step} of 10
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">
                    Status: {s.status.replace('_', ' ')} · Updated {new Date(s.updated_at).toLocaleString()}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onResumeSetup(s)}
                  className="px-4 py-2 bg-slate-900 dark:bg-slate-800 hover:bg-slate-800 dark:hover:bg-slate-700 text-white text-xs font-semibold rounded-lg border border-transparent dark:border-slate-700 self-start sm:self-auto cursor-pointer"
                >
                  Resume Setup
                </button>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
};
