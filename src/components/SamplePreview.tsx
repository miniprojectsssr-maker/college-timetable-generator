import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Info,
  Plus,
  Printer,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import { motion } from 'motion/react';
import { ApiError, api } from '../api';
import type {
  Faculty,
  FinalizedTimetable,
  Room,
  Subject,
  TimetableEntry,
  TimetableSetup,
  ValidationIssue,
  ValidationResult,
} from '../types';
import { ConfettiBurst } from './ConfettiBurst';
import {
  FacultyFormModal,
  ManualEditModal,
  RegenerateConfirmModal,
  SubjectFormModal,
} from './Modals';
import { FacultyTimetableGrid, SectionTimetableGrid } from './TimetableGrid';

interface SamplePreviewProps {
  setup: TimetableSetup;
  facultyList: Faculty[];
  subjectsList: Subject[];
  roomsList: Room[];
  onSetupUpdated: (setup: TimetableSetup) => void;
  onJumpToStep: (step: number) => void;
  onRefreshCatalog: () => Promise<void>;
  onFinalized: (finalized: FinalizedTimetable) => void;
}

export const SamplePreview: React.FC<SamplePreviewProps> = ({
  setup,
  facultyList,
  subjectsList,
  roomsList,
  onSetupUpdated,
  onJumpToStep,
  onRefreshCatalog,
  onFinalized,
}) => {
  const [viewMode, setViewMode] = useState<'section' | 'semester' | 'faculty' | 'overall'>('section');
  const [selectedSem, setSelectedSem] = useState<number>(setup.semesters[0] || 1);
  const [deptFilter, setDeptFilter] = useState<string>('ALL');
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [validating, setValidating] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [statusBanner, setStatusBanner] = useState<{
    tone: 'success' | 'info' | 'warning' | 'error';
    text: string;
  } | null>(null);

  const [editingEntry, setEditingEntry] = useState<TimetableEntry | null>(null);
  const [showRegenModal, setShowRegenModal] = useState(false);
  const [showAddFaculty, setShowAddFaculty] = useState(false);
  const [showAddSubject, setShowAddSubject] = useState(false);
  const [highlightSlot, setHighlightSlot] = useState<{ day: string; period_index: number } | null>(null);
  const [regenAnimKey, setRegenAnimKey] = useState(0);
  const [confettiTrigger, setConfettiTrigger] = useState(0);

  const runBackendValidation = async () => {
    setValidating(true);
    try {
      const res = await api.validateTimetable(setup.id);
      setValidation(res);
    } catch (err) {
      setStatusBanner({
        tone: 'error',
        text: err instanceof Error ? err.message : 'Backend validation failed.',
      });
    } finally {
      setValidating(false);
    }
  };

  useEffect(() => {
    if (setup.entries.length > 0) {
      runBackendValidation();
    }
  }, [setup.id, setup.entries.length, setup.sample_outdated]);

  const handleGenerateFresh = async () => {
    setGenerating(true);
    setStatusBanner(null);
    try {
      const res = await api.generateSample(setup.id);
      onSetupUpdated(res.setup);
      setValidation(res.validation);
      setRegenAnimKey((k) => k + 1);
      setConfettiTrigger((c) => c + 1);
      setStatusBanner({ tone: 'success', text: res.message });
    } catch (err) {
      if (err instanceof ApiError && err.data?.validation) {
        setValidation(err.data.validation);
      }
      setStatusBanner({
        tone: 'error',
        text: err instanceof Error ? err.message : 'Failed to generate sample timetable.',
      });
    } finally {
      setGenerating(false);
    }
  };

  const executeRegenerate = async (mode?: 'keep_manual' | 'discard_manual') => {
    setGenerating(true);
    setStatusBanner(null);
    try {
      const res = await api.regenerate(setup.id, mode);
      setShowRegenModal(false);
      onSetupUpdated(res.setup);
      setValidation(res.validation);
      if (res.regenerated) {
        setRegenAnimKey((k) => k + 1);
        setConfettiTrigger((c) => c + 1);
        setStatusBanner({
          tone: 'success',
          text: 'ANOTHER VALID TIMETABLE HAS BEEN GENERATED SUCCESSFULLY.',
        });
      } else {
        setStatusBanner({
          tone: 'info',
          text: 'No different valid timetable arrangement was found. Your current timetable has been retained.',
        });
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.data?.requires_manual_edit_decision) {
        setShowRegenModal(true);
      } else {
        setShowRegenModal(false);
        setStatusBanner({
          tone: 'error',
          text: err instanceof Error ? err.message : 'Regeneration failed.',
        });
      }
    } finally {
      setGenerating(false);
    }
  };

  const handleRegenerateClick = () => {
    if (setup.has_manual_edits) {
      setShowRegenModal(true);
    } else {
      executeRegenerate();
    }
  };

  const handleConfirmFinal = async () => {
    setStatusBanner(null);
    try {
      const res = await api.confirmFinal(setup.id);
      setStatusBanner({ tone: 'success', text: res.message });
      onFinalized(res.finalized);
    } catch (err) {
      if (err instanceof ApiError && err.data?.validation) {
        setValidation(err.data.validation);
      }
      setStatusBanner({
        tone: 'error',
        text: err instanceof Error ? err.message : 'Cannot confirm final timetable.',
      });
    }
  };

  const handleIssueClick = (issue: ValidationIssue) => {
    if (issue.step) {
      onJumpToStep(issue.step);
      return;
    }
    const target = issue.first_assignment;
    if (target?.day && target.period_index !== undefined) {
      setViewMode('section');
      setHighlightSlot({ day: target.day, period_index: target.period_index });
    }
  };

  const setupDepartments: string[] =
    setup.departments && setup.departments.length > 0
      ? setup.departments
      : setup.department
      ? [setup.department]
      : ['General'];

  const allSectionPairs: { department: string; semester: number; section: string }[] = [];
  if (setup.sections_by_dept && Object.keys(setup.sections_by_dept).length > 0) {
    for (const dept of setupDepartments) {
      const deptMap = setup.sections_by_dept[dept] || {};
      for (const sem of setup.semesters) {
        for (const sec of deptMap[String(sem)] || []) {
          allSectionPairs.push({ department: dept, semester: sem, section: sec });
        }
      }
    }
  } else {
    const primaryDept = setupDepartments[0] || setup.department || '';
    for (const sem of setup.semesters) {
      for (const sec of setup.sections[String(sem)] || []) {
        allSectionPairs.push({ department: primaryDept, semester: sem, section: sec });
      }
    }
  }

  const sectionPairs =
    deptFilter === 'ALL'
      ? allSectionPairs
      : allSectionPairs.filter((p) => p.department === deptFilter);

  const visibleEntries =
    deptFilter === 'ALL'
      ? setup.entries
      : setup.entries.filter((e) => !e.department || e.department === deptFilter);

  const facultyInTimetable = Array.from(
    new Map(visibleEntries.map((e) => [e.faculty_id, e.faculty_name])).entries()
  );

  return (
    <div className="space-y-6">
      <ConfettiBurst trigger={confettiTrigger} />
      {/* Sample Banner & Top Actions */}
      <div className="no-print bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-bold">
              <span className={setup.sample_outdated ? 'text-red-700 dark:text-red-400' : 'text-amber-700 dark:text-amber-400'}>
                {setup.sample_outdated
                  ? 'OUTDATED SAMPLE – INPUTS CHANGED (REGENERATION REQUIRED)'
                  : 'SAMPLE TIMETABLE – NOT FINAL'}
              </span>
              {setup.has_manual_edits && (
                <span className="text-blue-700 dark:text-blue-400">· Contains Manual Edits (*)</span>
              )}
            </div>
            <h2 className="mt-1 font-display text-2xl font-bold text-slate-900 dark:text-slate-100">
              {setup.college_name || 'College Timetable'} · {setupDepartments.join(', ')}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
              Branches: {setupDepartments.join(', ')} · Semesters: {setup.semesters.join(', ')} · Working Days: {setup.working_days.join(', ')}
              {setup.saturday_enabled ? ' + Saturday' : ' · Saturday: AICTE ACTIVITY'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={generating}
              onClick={setup.sample_outdated ? handleGenerateFresh : handleRegenerateClick}
              className="inline-flex items-center gap-2 px-4 py-2.5 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-xs font-semibold rounded-lg disabled:opacity-60 whitespace-nowrap shrink-0 cursor-pointer"
            >
              <RefreshCw className={`w-4 h-4 ${generating ? 'animate-spin' : ''}`} />
              {setup.sample_outdated ? 'Generate Fresh Sample' : 'Regenerate Timetable'}
            </button>

            <button
              type="button"
              disabled={validating}
              onClick={runBackendValidation}
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 text-xs font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
            >
              <ShieldCheck className="w-4 h-4 text-blue-700 dark:text-blue-400" />
              {validating ? 'Validating...' : 'Run Backend Validation'}
            </button>

            <button
              type="button"
              disabled={setup.sample_outdated || !validation?.valid}
              onClick={handleConfirmFinal}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 bg-emerald-700 hover:bg-emerald-800 dark:bg-emerald-600 dark:hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap shrink-0 cursor-pointer"
            >
              <CheckCircle2 className="w-4 h-4" />
              CONFIRM AS FINAL TIMETABLE
            </button>
          </div>
        </div>

        {/* Status Message Banner */}
        {statusBanner && (
          <div
            className={`p-4 rounded-xl border text-sm font-semibold flex items-center gap-2.5 ${
              statusBanner.tone === 'success'
                ? 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-300 dark:border-emerald-700 text-emerald-900 dark:text-emerald-200'
                : statusBanner.tone === 'info'
                ? 'bg-blue-50 dark:bg-blue-950/60 border-blue-300 dark:border-blue-700 text-blue-900 dark:text-blue-200'
                : statusBanner.tone === 'warning'
                ? 'bg-amber-50 dark:bg-amber-950/60 border-amber-300 dark:border-amber-700 text-amber-900 dark:text-amber-200'
                : 'bg-red-50 dark:bg-red-950/60 border-red-300 dark:border-red-800 text-red-900 dark:text-red-200'
            }`}
          >
            {statusBanner.tone === 'success' && <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400 shrink-0" />}
            {statusBanner.tone === 'info' && <Info className="w-5 h-5 text-blue-600 dark:text-blue-400 shrink-0" />}
            {statusBanner.tone === 'warning' && <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0" />}
            {statusBanner.tone === 'error' && <AlertCircle className="w-5 h-5 text-red-600 dark:text-red-400 shrink-0" />}
            <span>{statusBanner.text}</span>
          </div>
        )}

        {/* Quick Edit Jump Navigation & Inline Add Controls */}
        <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onJumpToStep(10)}
              className="inline-flex items-center gap-1 px-3 py-1.5 bg-slate-900 dark:bg-slate-800 text-white text-xs font-semibold rounded-md border border-transparent dark:border-slate-700 cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Review
            </button>
            {[
              { label: 'Edit Department', step: 1 },
              { label: 'Edit Semesters', step: 3 },
              { label: 'Edit Sections', step: 4 },
              { label: 'Edit Rooms', step: 5 },
              { label: 'Edit Faculty', step: 6 },
              { label: 'Edit Subjects', step: 7 },
              { label: 'Edit Availability', step: 8 },
              { label: 'Edit Settings', step: 9 },
            ].map((b) => (
              <button
                key={b.step}
                type="button"
                onClick={() => onJumpToStep(b.step)}
                className="px-2.5 py-1.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium rounded-md cursor-pointer"
              >
                {b.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowAddFaculty(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 border border-blue-300 dark:border-blue-700 text-blue-800 dark:text-blue-300 bg-blue-50 dark:bg-blue-950/60 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-xs font-semibold rounded-md cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              ADD NEW FACULTY
            </button>
            <button
              type="button"
              onClick={() => setShowAddSubject(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 border border-blue-300 dark:border-blue-700 text-blue-800 dark:text-blue-300 bg-blue-50 dark:bg-blue-950/60 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-xs font-semibold rounded-md cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              ADD NEW SUBJECT
            </button>
          </div>
        </div>
      </div>

      {/* View Mode Tabs & Sample Exports */}
      <div className="no-print flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1 p-1 bg-slate-200/70 dark:bg-slate-800 rounded-lg self-start">
          {[
            { id: 'section', label: 'Section-wise' },
            { id: 'semester', label: 'Semester-wise' },
            { id: 'faculty', label: 'Faculty-wise' },
            { id: 'overall', label: 'Overall Table' },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setViewMode(t.id as any)}
              className={`px-3.5 py-1.5 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
                viewMode === t.id
                  ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void api.exportSamplePdf(setup, validation)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-200 text-xs font-semibold rounded-lg cursor-pointer"
          >
            <FileText className="w-4 h-4 text-red-600 dark:text-red-400" />
            Export Sample PDF
          </button>
          <button
            type="button"
            onClick={() => void api.exportSampleExcel(setup, validation)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-200 text-xs font-semibold rounded-lg cursor-pointer"
          >
            <FileSpreadsheet className="w-4 h-4 text-emerald-700 dark:text-emerald-400" />
            Export Sample Excel
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-200 text-xs font-semibold rounded-lg cursor-pointer"
          >
            <Printer className="w-4 h-4 text-slate-700 dark:text-slate-300" />
            Print Sample
          </button>
        </div>
      </div>

      {/* Department Filter Bar (only when multiple branches exist) */}
      {setupDepartments.length > 1 && (
        <div className="no-print flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">
            Filter Department:
          </span>
          <button
            type="button"
            onClick={() => setDeptFilter('ALL')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg border cursor-pointer ${
              deptFilter === 'ALL'
                ? 'bg-slate-900 dark:bg-blue-600 text-white border-slate-900 dark:border-blue-600'
                : 'bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700'
            }`}
          >
            All Branches ({allSectionPairs.length})
          </button>
          {setupDepartments.map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setDeptFilter(d)}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg border cursor-pointer ${
                deptFilter === d
                  ? 'bg-blue-700 dark:bg-blue-600 text-white border-blue-700 dark:border-blue-600'
                  : 'bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700'
              }`}
            >
              {d} ({allSectionPairs.filter((p) => p.department === d).length})
            </button>
          ))}
        </div>
      )}

      {/* Timetable Display */}
      <div className="print-container space-y-6">
        {viewMode === 'section' &&
          sectionPairs.map(({ department: pDept, semester, section }, idx) => (
            <SectionTimetableGrid
              key={`${pDept}-${semester}-${section}`}
              department={pDept}
              semester={semester}
              section={section}
              entries={setup.entries}
              saturdayEnabled={setup.saturday_enabled}
              saturdayPeriods={setup.saturday_periods}
              editable={true}
              highlightSlot={highlightSlot}
              animateKey={regenAnimKey}
              animateDelay={idx * 0.07}
              onEditEntry={(entry) => setEditingEntry(entry)}
            />
          ))}

        {viewMode === 'semester' && (
          <div className="space-y-4">
            <div className="no-print flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Select Semester:</span>
              {setup.semesters.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setSelectedSem(s)}
                  className={`px-3 py-1.5 text-xs font-semibold rounded-lg border cursor-pointer ${
                    selectedSem === s
                      ? 'bg-blue-700 dark:bg-blue-600 text-white border-blue-700 dark:border-blue-600'
                      : 'bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700'
                  }`}
                >
                  Semester {s}
                </button>
              ))}
            </div>
            {sectionPairs
              .filter((p) => p.semester === selectedSem)
              .map(({ department: pDept, semester, section }, idx) => (
                <SectionTimetableGrid
                  key={`${pDept}-${semester}-${section}`}
                  department={pDept}
                  semester={semester}
                  section={section}
                  entries={setup.entries}
                  saturdayEnabled={setup.saturday_enabled}
                  saturdayPeriods={setup.saturday_periods}
                  editable={true}
                  highlightSlot={highlightSlot}
                  animateKey={regenAnimKey}
                  animateDelay={idx * 0.07}
                  onEditEntry={(entry) => setEditingEntry(entry)}
                />
              ))}
          </div>
        )}

        {viewMode === 'faculty' &&
          facultyInTimetable.map(([fid, fname], idx) => (
            <FacultyTimetableGrid
              key={fid}
              facultyId={fid}
              facultyName={fname}
              entries={setup.entries}
              saturdayEnabled={setup.saturday_enabled}
              saturdayPeriods={setup.saturday_periods}
              animateKey={regenAnimKey}
              animateDelay={idx * 0.07}
            />
          ))}

        {viewMode === 'overall' && (
          <motion.div
            key={`overall-${regenAnimKey}`}
            initial={regenAnimKey > 0 ? { opacity: 0, y: 20, scale: 0.985 } : false}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.48, ease: [0.22, 1, 0.36, 1] }}
            className={`bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden ${
              regenAnimKey > 0 ? 'ring-2 ring-blue-500/20 dark:ring-blue-400/25 shadow-md' : ''
            }`}
          >
            <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60 font-display text-base font-bold text-slate-900 dark:text-slate-100">
              Overall Schedule ({visibleEntries.length} class-periods)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-900 dark:bg-slate-950 text-white text-left">
                    <th className="p-3">Department</th>
                    <th className="p-3">Sem / Sec</th>
                    <th className="p-3">Day</th>
                    <th className="p-3">Time Slot</th>
                    <th className="p-3">Subject</th>
                    <th className="p-3">Type</th>
                    <th className="p-3">Faculty</th>
                    <th className="p-3">Room / Lab</th>
                    <th className="p-3">Merged</th>
                    <th className="p-3 text-right">Edit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {visibleEntries.map((e, i) => (
                    <tr
                      key={i}
                      className={
                        e.is_merged || e.merge_group_id
                          ? 'bg-violet-50/40 dark:bg-violet-950/20 hover:bg-violet-50 dark:hover:bg-violet-950/35'
                          : 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                      }
                    >
                      <td className="p-3 font-semibold text-slate-800 dark:text-slate-200">
                        {e.department || setupDepartments[0] || '-'}
                      </td>
                      <td className="p-3 font-mono-tabular font-semibold text-slate-900 dark:text-slate-100">
                        Sem {e.semester} · {e.section}
                      </td>
                      <td className="p-3 font-medium text-slate-800 dark:text-slate-200">{e.day}</td>
                      <td className="p-3 font-mono-tabular text-slate-700 dark:text-slate-300">
                        {e.slot_label || `Period ${e.period_index + 1}`}
                      </td>
                      <td className="p-3 font-medium text-slate-900 dark:text-slate-100">
                        {e.subject_code ? `${e.subject_code} · ${e.subject_name}` : e.subject_name}
                      </td>
                      <td className="p-3 text-slate-700 dark:text-slate-300">{e.subject_type}</td>
                      <td className="p-3 text-slate-700 dark:text-slate-300">
                        {e.faculty_name} ({e.faculty_id})
                      </td>
                      <td className="p-3 text-slate-700 dark:text-slate-300">{e.room_name || '-'}</td>
                      <td className="p-3 text-violet-800 dark:text-violet-300 font-semibold">
                        {e.is_merged || e.merge_group_id
                          ? e.merged_with && e.merged_with.length > 0
                            ? `w/ ${e.merged_with.join(', ')}`
                            : 'Merged'
                          : '-'}
                      </td>
                      <td className="p-3 text-right">
                        <button
                          type="button"
                          onClick={() => setEditingEntry(e)}
                          className="text-blue-700 dark:text-blue-400 font-semibold hover:underline cursor-pointer"
                        >
                          Edit
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </motion.div>
        )}
      </div>

      {/* Validation Results Panel */}
      {validation && (
        <section className="no-print bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <h3 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Backend Validation Report
            </h3>
            <div
              className={`text-sm font-bold flex items-center gap-2 ${
                validation.valid ? 'text-emerald-700 dark:text-emerald-400' : 'text-red-700 dark:text-red-400'
              }`}
            >
              {validation.valid ? (
                <CheckCircle2 className="w-5 h-5" />
              ) : (
                <AlertCircle className="w-5 h-5" />
              )}
              <span>{validation.summary_message}</span>
            </div>
          </div>

          {validation.errors.length > 0 && (
            <div className="space-y-3">
              {validation.errors.map((err, idx) => (
                <div
                  key={idx}
                  onClick={() => handleIssueClick(err)}
                  className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-xl space-y-1.5 cursor-pointer hover:border-red-400"
                >
                  <div className="text-sm font-bold text-red-800 dark:text-red-300">
                    {err.message} · {err.category}
                  </div>
                  {err.faculty_name && (
                    <div className="text-xs font-semibold text-red-900 dark:text-red-200">
                      Faculty: {err.faculty_name} ({err.faculty_id})
                    </div>
                  )}
                  {err.first_assignment && (
                    <div className="text-xs text-red-800 dark:text-red-300">
                      First assignment:{' '}
                      {err.first_assignment.department ? `${err.first_assignment.department} · ` : ''}
                      Sem {err.first_assignment.semester} Sec {err.first_assignment.section} ·{' '}
                      {err.first_assignment.subject_code || err.first_assignment.subject_name} ({err.first_assignment.time})
                    </div>
                  )}
                  {err.second_assignment && (
                    <div className="text-xs text-red-800 dark:text-red-300">
                      Second assignment:{' '}
                      {err.second_assignment.department ? `${err.second_assignment.department} · ` : ''}
                      Sem {err.second_assignment.semester} Sec {err.second_assignment.section} ·{' '}
                      {err.second_assignment.subject_code || err.second_assignment.subject_name} ({err.second_assignment.time})
                    </div>
                  )}
                  <div className="text-xs text-slate-800 dark:text-slate-200">Reason: {err.reason}</div>
                  <div className="text-xs font-medium text-blue-900 dark:text-blue-300">
                    Suggestion: {err.suggestion}
                  </div>
                </div>
              ))}
            </div>
          )}

          {validation.warnings.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold text-amber-800 dark:text-amber-300">
                Optional Preferences &amp; Soft Warnings ({validation.warnings.length})
              </div>
              {validation.warnings.map((w, idx) => (
                <div
                  key={idx}
                  className="p-3 bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 rounded-lg text-xs text-amber-900 dark:text-amber-200"
                >
                  <span className="font-bold">{w.message}:</span> {w.reason}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Faculty Workload Report */}
      {validation?.workload_report && validation.workload_report.length > 0 && (
        <section className="no-print bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800">
            <h3 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Faculty Workload &amp; Relaxation Report
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/70 border-b border-slate-200 dark:border-slate-800 text-left text-xs font-semibold text-slate-600 dark:text-slate-300">
                  <th className="py-3 px-4">Faculty Name</th>
                  <th className="py-3 px-4">Classes Per Day</th>
                  <th className="py-3 px-4 text-right">Weekly Hours</th>
                  <th className="py-3 px-4 text-right">Consecutive Periods</th>
                  <th className="py-3 px-4 text-right">1-Hr Relaxations Achieved</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {validation.workload_report.map((w) => (
                  <tr key={w.faculty_id}>
                    <td className="py-3 px-4 font-medium text-slate-900 dark:text-slate-100">
                      {w.faculty_name}{' '}
                      <span className="font-mono-tabular text-xs text-slate-500 dark:text-slate-400">
                        · {w.faculty_id}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-600 dark:text-slate-400">
                      {Object.entries(w.classes_per_day)
                        .map(([d, c]) => `${d.slice(0, 3)}: ${c}`)
                        .join(' · ')}
                    </td>
                    <td className="py-3 px-4 text-right font-mono-tabular font-semibold text-slate-900 dark:text-slate-100">
                      {w.total_weekly_hours}h
                    </td>
                    <td className="py-3 px-4 text-right font-mono-tabular text-slate-800 dark:text-slate-200">
                      {w.consecutive_teaching_periods}
                    </td>
                    <td className="py-3 px-4 text-right font-mono-tabular text-emerald-700 dark:text-emerald-400 font-semibold">
                      {w.relaxation_periods_achieved}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Modals */}
      {editingEntry && (
        <ManualEditModal
          setupId={setup.id}
          entry={editingEntry}
          facultyList={facultyList}
          roomsList={roomsList}
          workingDays={setup.working_days}
          saturdayEnabled={setup.saturday_enabled}
          onClose={() => setEditingEntry(null)}
          onSaved={(updatedSetup, val) => {
            setEditingEntry(null);
            onSetupUpdated(updatedSetup);
            setValidation(val);
            setStatusBanner({ tone: 'success', text: 'Manual timetable edit validated and saved.' });
          }}
        />
      )}

      {showRegenModal && (
        <RegenerateConfirmModal
          loading={generating}
          onKeepManual={() => executeRegenerate('keep_manual')}
          onDiscardManual={() => executeRegenerate('discard_manual')}
          onCancel={() => setShowRegenModal(false)}
        />
      )}

      {showAddFaculty && (
        <FacultyFormModal
          defaultDepartment={setupDepartments[0] || setup.department}
          onClose={() => setShowAddFaculty(false)}
          onSaved={async () => {
            setShowAddFaculty(false);
            await onRefreshCatalog();
          }}
        />
      )}

      {showAddSubject && (
        <SubjectFormModal
          defaultDepartment={setupDepartments[0] || setup.department}
          defaultSemester={setup.semesters[0] || 3}
          onClose={() => setShowAddSubject(false)}
          onSaved={async () => {
            setShowAddSubject(false);
            await onRefreshCatalog();
          }}
        />
      )}
    </div>
  );
};
