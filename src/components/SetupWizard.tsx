import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Plus,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { ApiError, api, apiUrl } from '../api';
import {
  DEFAULT_WORKING_DAYS,
  TEACHING_PERIOD_LABELS,
  type Department,
  type Faculty,
  type FinalizedTimetable,
  type Room,
  type Subject,
  type SubjectAssignment,
  type TimetableSetup,
  type ValidationResult,
} from '../types';
import { FacultyFormModal, SubjectFormModal } from './Modals';
import { SamplePreview } from './SamplePreview';
import { VoiceInput } from './VoiceInput';

interface SetupWizardProps {
  setup: TimetableSetup;
  departments: Department[];
  facultyList: Faculty[];
  subjectsList: Subject[];
  roomsList: Room[];
  onSetupUpdated: (setup: TimetableSetup) => void;
  onRefreshCatalog: () => Promise<void>;
  onFinalized: (finalized: FinalizedTimetable) => void;
}

const STEP_TITLES: Record<number, string> = {
  1: 'Step 1 of 10 – Department & College Details',
  2: 'Step 2 of 10 – Semester Group Selection',
  3: 'Step 3 of 10 – Individual Semesters Selection',
  4: 'Step 4 of 10 – Sections Configuration',
  5: 'Step 5 of 10 – Classrooms & Laboratories',
  6: 'Step 6 of 10 – Faculty Selection & Verification',
  7: 'Step 7 of 10 – Subject & Faculty Assignments',
  8: 'Step 8 of 10 – Faculty Availability & Preferences',
  9: 'Step 9 of 10 – Working Days & Fixed Schedule Settings',
  10: 'Step 10 of 10 – Review Inputs & Generate Timetable',
  11: 'Sample Timetable Preview & Validation',
};

export const SetupWizard: React.FC<SetupWizardProps> = ({
  setup,
  departments,
  facultyList,
  subjectsList,
  roomsList,
  onSetupUpdated,
  onRefreshCatalog,
  onFinalized,
}) => {
  const [step, setStep] = useState<number>(setup.current_step || 1);
  const [collegeName, setCollegeName] = useState(setup.college_name || '');
  const [department, setDepartment] = useState(setup.department || '');
  const [semesterGroup, setSemesterGroup] = useState<'odd' | 'even' | 'both'>(
    setup.semester_group || 'odd'
  );
  const [semesters, setSemesters] = useState<number[]>(setup.semesters || []);
  const [sections, setSections] = useState<Record<string, string[]>>(setup.sections || {});
  const [assignments, setAssignments] = useState<SubjectAssignment[]>(setup.assignments || []);
  const [workingDays, setWorkingDays] = useState<string[]>(
    setup.working_days?.length ? setup.working_days : [...DEFAULT_WORKING_DAYS]
  );
  const [saturdayEnabled, setSaturdayEnabled] = useState<boolean>(Boolean(setup.saturday_enabled));
  const [saturdayPeriods, setSaturdayPeriods] = useState<number[]>(
    setup.saturday_periods?.length ? setup.saturday_periods : [0, 1, 2, 3]
  );
  const [preferRelaxation, setPreferRelaxation] = useState<boolean>(
    setup.prefer_relaxation ?? true
  );

  const draftKey = `tt_wizard_draft_${setup.id}`;
  const loadDraft = () => {
    try {
      return JSON.parse(localStorage.getItem(draftKey) || '{}');
    } catch {
      return {};
    }
  };
  const initialDraft = loadDraft();

  const [newRoomName, setNewRoomName] = useState<string>(initialDraft.newRoomName || '');
  const [newRoomType, setNewRoomType] = useState<'Classroom' | 'Laboratory'>(
    initialDraft.newRoomType === 'Laboratory' ? 'Laboratory' : 'Classroom'
  );
  const [activeAssignKey, setActiveAssignKey] = useState<string>(initialDraft.activeAssignKey || '');
  const [formSubjId, setFormSubjId] = useState<string>(initialDraft.formSubjId || '');
  const [formFacId, setFormFacId] = useState<string>(initialDraft.formFacId || '');
  const [formRoomId, setFormRoomId] = useState<string>(initialDraft.formRoomId || '');
  const [formHours, setFormHours] = useState<number>(
    typeof initialDraft.formHours === 'number' ? initialDraft.formHours : 3
  );
  const [formType, setFormType] = useState<'Theory' | 'Lab' | 'Practical' | 'Project'>(
    initialDraft.formType || 'Theory'
  );
  const [formLabDur, setFormLabDur] = useState<number>(
    typeof initialDraft.formLabDur === 'number' ? initialDraft.formLabDur : 2
  );

  const [showAddFaculty, setShowAddFaculty] = useState(false);
  const [showAddSubject, setShowAddSubject] = useState(false);
  const [editingAvailFaculty, setEditingAvailFaculty] = useState<Faculty | null>(null);

  const [saving, setSaving] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [inputValidation, setInputValidation] = useState<ValidationResult | null>(null);

  const hydratedSetupIdRef = useRef<string>(setup.id);
  const pendingAutoSaveRef = useRef<boolean>(false);
  const onSetupUpdatedRef = useRef(onSetupUpdated);
  onSetupUpdatedRef.current = onSetupUpdated;
  const latestStateRef = useRef({
    id: setup.id,
    step,
    collegeName,
    department,
    semesterGroup,
    semesters,
    sections,
    workingDays,
    saturdayEnabled,
    saturdayPeriods,
    preferRelaxation,
    assignments,
  });

  latestStateRef.current = {
    id: setup.id,
    step,
    collegeName,
    department,
    semesterGroup,
    semesters,
    sections,
    workingDays,
    saturdayEnabled,
    saturdayPeriods,
    preferRelaxation,
    assignments,
  };

  // Sync local state when switching to a different setup ID
  useEffect(() => {
    hydratedSetupIdRef.current = setup.id;
    pendingAutoSaveRef.current = false;
    setStep(setup.current_step || 1);
    setCollegeName(setup.college_name || '');
    setDepartment(setup.department || '');
    setSemesterGroup(setup.semester_group || 'odd');
    setSemesters(setup.semesters || []);
    setSections(setup.sections || {});
    setAssignments(setup.assignments || []);
    setWorkingDays(setup.working_days?.length ? setup.working_days : [...DEFAULT_WORKING_DAYS]);
    setSaturdayEnabled(Boolean(setup.saturday_enabled));
    setSaturdayPeriods(setup.saturday_periods?.length ? setup.saturday_periods : [0, 1, 2, 3]);
    setPreferRelaxation(setup.prefer_relaxation ?? true);

    const nextDraft = loadDraft();
    setNewRoomName(nextDraft.newRoomName || '');
    setNewRoomType(nextDraft.newRoomType === 'Laboratory' ? 'Laboratory' : 'Classroom');
    setActiveAssignKey(nextDraft.activeAssignKey || '');
    setFormSubjId(nextDraft.formSubjId || '');
    setFormFacId(nextDraft.formFacId || '');
    setFormRoomId(nextDraft.formRoomId || '');
    setFormHours(typeof nextDraft.formHours === 'number' ? nextDraft.formHours : 3);
    setFormType(nextDraft.formType || 'Theory');
    setFormLabDur(typeof nextDraft.formLabDur === 'number' ? nextDraft.formLabDur : 2);
  }, [setup.id]);

  // Persist builder drafts locally so half-entered Room/Assignment selections survive page refreshes
  useEffect(() => {
    try {
      localStorage.setItem(
        draftKey,
        JSON.stringify({
          newRoomName,
          newRoomType,
          activeAssignKey,
          formSubjId,
          formFacId,
          formRoomId,
          formHours,
          formType,
          formLabDur,
        })
      );
    } catch {
      // ignore storage errors
    }
  }, [
    draftKey,
    newRoomName,
    newRoomType,
    activeAssignKey,
    formSubjId,
    formFacId,
    formRoomId,
    formHours,
    formType,
    formLabDur,
  ]);

  // Automatic debounced persistence so every typed/spoken/selected input is saved in SQLite and never lost
  useEffect(() => {
    if (hydratedSetupIdRef.current !== setup.id) return;
    if (step === 11) {
      pendingAutoSaveRef.current = false;
      return;
    }

    const changed =
      collegeName !== (setup.college_name || '') ||
      department.trim() !== (setup.department || '') ||
      semesterGroup !== (setup.semester_group || 'odd') ||
      JSON.stringify(semesters) !== JSON.stringify(setup.semesters || []) ||
      JSON.stringify(sections) !== JSON.stringify(setup.sections || {}) ||
      JSON.stringify(workingDays) !== JSON.stringify(setup.working_days || []) ||
      saturdayEnabled !== Boolean(setup.saturday_enabled) ||
      JSON.stringify(saturdayPeriods) !== JSON.stringify(setup.saturday_periods || [0, 1, 2, 3]) ||
      preferRelaxation !== (setup.prefer_relaxation ?? true);

    pendingAutoSaveRef.current = changed;
    if (!changed) return;

    const timer = window.setTimeout(async () => {
      try {
        const s = latestStateRef.current;
        const saved = await api.saveProgress({
          id: s.id,
          college_name: s.collegeName,
          department: s.department.trim(),
          semester_group: s.semesterGroup,
          semesters: s.semesters,
          sections: s.sections,
          working_days: s.workingDays,
          saturday_enabled: s.saturdayEnabled,
          saturday_periods: s.saturdayPeriods,
          prefer_relaxation: s.preferRelaxation,
          current_step: s.step,
          assignments: s.assignments,
        });
        pendingAutoSaveRef.current = false;
        localStorage.setItem('tt_active_setup_id', saved.id);
        localStorage.setItem('tt_active_step', String(saved.current_step));
        onSetupUpdatedRef.current(saved);
      } catch {
        // Silent background save retry on next change/navigation
      }
    }, 200);

    return () => window.clearTimeout(timer);
  }, [
    setup.id,
    step,
    collegeName,
    department,
    semesterGroup,
    semesters,
    sections,
    workingDays,
    saturdayEnabled,
    saturdayPeriods,
    preferRelaxation,
  ]);

  // Flush any pending unsaved edits immediately on unmount OR page refresh/close (keepalive)
  useEffect(() => {
    const flushNow = (useKeepAlive: boolean) => {
      if (!pendingAutoSaveRef.current) return;
      const s = latestStateRef.current;
      if (s.step === 11) return;
      pendingAutoSaveRef.current = false;
      const payload = {
        id: s.id,
        college_name: s.collegeName,
        department: s.department.trim(),
        semester_group: s.semesterGroup,
        semesters: s.semesters,
        sections: s.sections,
        working_days: s.workingDays,
        saturday_enabled: s.saturdayEnabled,
        saturday_periods: s.saturdayPeriods,
        prefer_relaxation: s.preferRelaxation,
        current_step: s.step,
        assignments: s.assignments,
      };
      if (useKeepAlive) {
        void fetch(apiUrl('/api/setups/progress'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
          keepalive: true,
        }).catch(() => {});
        return;
      }
      void api
        .saveProgress(payload)
        .then((saved) => {
          localStorage.setItem('tt_active_setup_id', saved.id);
          localStorage.setItem('tt_active_step', String(saved.current_step));
          onSetupUpdatedRef.current(saved);
        })
        .catch(() => {});
    };

    const handlePageHide = () => flushNow(true);
    window.addEventListener('pagehide', handlePageHide);
    return () => {
      window.removeEventListener('pagehide', handlePageHide);
      flushNow(false);
    };
  }, []);

  // Persist to SQLite + localStorage mirror
  const persistStep = async (targetStep: number, overrideAssignments?: SubjectAssignment[]) => {
    setSaving(true);
    setError('');
    try {
      const saved = await api.saveProgress({
        id: setup.id,
        college_name: collegeName,
        department: department.trim(),
        semester_group: semesterGroup,
        semesters,
        sections,
        working_days: workingDays,
        saturday_enabled: saturdayEnabled,
        saturday_periods: saturdayPeriods,
        prefer_relaxation: preferRelaxation,
        current_step: targetStep,
        assignments: overrideAssignments ?? assignments,
      });
      localStorage.setItem('tt_active_setup_id', saved.id);
      localStorage.setItem('tt_active_step', String(saved.current_step));
      onSetupUpdated(saved);
      setStep(targetStep);
      return saved;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save progress.');
      return null;
    } finally {
      setSaving(false);
    }
  };

  const handleNext = async () => {
    setError('');
    if (step === 1 && !department.trim()) {
      setError('Please select or enter a department name.');
      return;
    }
    if (step === 3 && semesters.length === 0) {
      setError('Please select at least one semester.');
      return;
    }
    if (step === 4) {
      for (const sem of semesters) {
        if (!sections[String(sem)] || sections[String(sem)].length === 0) {
          setError(`Please configure at least one section for Semester ${sem}.`);
          return;
        }
      }
    }
    if (step === 7 && assignments.length === 0) {
      setError('Please add at least one subject assignment before continuing.');
      return;
    }
    if (step === 9 && workingDays.length === 0 && !saturdayEnabled) {
      setError('At least one working day must be selected.');
      return;
    }
    await persistStep(Math.min(10, step + 1));
  };

  const handleBack = async () => {
    setError('');
    const prev = step === 11 ? 10 : Math.max(1, step - 1);
    await persistStep(prev);
  };

  const groupSemesters =
    semesterGroup === 'odd'
      ? [1, 3, 5, 7]
      : semesterGroup === 'even'
      ? [2, 4, 6, 8]
      : [1, 2, 3, 4, 5, 6, 7, 8];

  const toggleSemester = (sem: number) => {
    setSemesters((prev) => {
      const next = prev.includes(sem) ? prev.filter((x) => x !== sem) : [...prev, sem].sort((a, b) => a - b);
      if (!prev.includes(sem) && !sections[String(sem)]) {
        setSections((secPrev) => ({ ...secPrev, [String(sem)]: ['A'] }));
      }
      return next;
    });
  };

  const updateSectionCount = (sem: number, count: number) => {
    const safeCount = Math.max(1, Math.min(10, count));
    const letters = 'ABCDEFGHIJ'.split('');
    const cur = sections[String(sem)] || [];
    const next: string[] = [];
    for (let i = 0; i < safeCount; i++) {
      next.push(cur[i] || letters[i]);
    }
    setSections((prev) => ({ ...prev, [String(sem)]: next }));
  };

  const updateSectionName = (sem: number, idx: number, val: string) => {
    setSections((prev) => {
      const arr = [...(prev[String(sem)] || [])];
      arr[idx] = val.toUpperCase();
      return { ...prev, [String(sem)]: arr };
    });
  };

  const sectionCombos: { semester: number; section: string; key: string }[] = [];
  for (const sem of semesters) {
    for (const sec of sections[String(sem)] || []) {
      sectionCombos.push({ semester: sem, section: sec, key: `${sem}-${sec}` });
    }
  }

  useEffect(() => {
    if (sectionCombos.length > 0 && !sectionCombos.some((c) => c.key === activeAssignKey)) {
      setActiveAssignKey(sectionCombos[0].key);
    }
  }, [semesters, sections]);

  const handleSelectSubjectForAssign = (subjIdStr: string) => {
    setFormSubjId(subjIdStr);
    const subj = subjectsList.find((s) => s.id === Number(subjIdStr));
    if (subj) {
      setFormType(subj.subject_type);
      setFormHours(subj.default_weekly_hours);
      setFormLabDur(subj.default_lab_duration);
      const matchingRoom = roomsList.find((r) => r.room_type === subj.default_room_type);
      if (matchingRoom) setFormRoomId(String(matchingRoom.id));
    }
  };

  const handleAddAssignment = async () => {
    setError('');
    if (!activeAssignKey || !formSubjId || !formFacId) {
      setError('Select a semester/section, subject, and faculty member.');
      return;
    }
    const [semStr, sec] = activeAssignKey.split('-');
    const sem = Number(semStr);
    const subj = subjectsList.find((s) => s.id === Number(formSubjId));
    const fac = facultyList.find((f) => f.faculty_id === formFacId);
    const room = roomsList.find((r) => r.id === Number(formRoomId)) || null;
    if (!subj || !fac) return;

    const dup = assignments.some(
      (a) => a.semester === sem && a.section === sec && a.subject_id === subj.id
    );
    if (dup) {
      setError(`Subject ${subj.code || subj.name} is already assigned to Semester ${sem} Section ${sec}.`);
      return;
    }

    const newItem: SubjectAssignment = {
      semester: sem,
      section: sec,
      subject_id: subj.id,
      subject_code: subj.code || '',
      subject_name: subj.name,
      subject_type: formType,
      weekly_hours: Number(formHours),
      faculty_id: fac.faculty_id,
      faculty_name: fac.name,
      room_id: room ? room.id : null,
      room_name: room ? room.name : '',
      lab_duration: formType === 'Lab' || formType === 'Practical' ? Number(formLabDur) : 1,
      preferences: '',
    };
    const next = [...assignments, newItem];
    setAssignments(next);
    await persistStep(step, next);
  };

  const handleRemoveAssignment = async (idx: number) => {
    const next = assignments.filter((_, i) => i !== idx);
    setAssignments(next);
    await persistStep(step, next);
  };

  const handleGenerateTimetable = async () => {
    setError('');
    setInputValidation(null);
    setGenerating(true);
    try {
      const saved = await persistStep(10);
      if (!saved) return;
      const val = await api.validateInputs(saved.id);
      setInputValidation(val);
      if (!val.valid) {
        setError(val.errors[0]?.reason || 'Input validation failed.');
        return;
      }
      const res = await api.generateSample(saved.id);
      const updatedWithStep = await api.saveProgress({ id: res.setup.id, current_step: 11 });
      onSetupUpdated({ ...res.setup, current_step: updatedWithStep.current_step });
      setStep(11);
    } catch (err) {
      if (err instanceof ApiError && err.data?.validation) {
        setInputValidation(err.data.validation);
      }
      setError(err instanceof Error ? err.message : 'Unable to generate timetable.');
    } finally {
      setGenerating(false);
    }
  };

  if (step === 11 && setup.entries.length > 0) {
    return (
      <div className="max-w-[1440px] mx-auto px-6 py-8">
        <SamplePreview
          setup={setup}
          facultyList={facultyList}
          subjectsList={subjectsList}
          roomsList={roomsList}
          onSetupUpdated={onSetupUpdated}
          onJumpToStep={(target) => {
            setStep(target);
            persistStep(target);
          }}
          onRefreshCatalog={onRefreshCatalog}
          onFinalized={onFinalized}
        />
      </div>
    );
  }

  return (
    <div className="max-w-[1120px] mx-auto px-6 py-8 space-y-6">
      {/* Progress Header */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <div className="text-xs font-semibold text-blue-700 dark:text-blue-400">
              {department ? `${department} · ` : ''}Timetable Setup Wizard
            </div>
            <h1 className="font-display text-xl font-bold text-slate-900 dark:text-slate-100">
              {STEP_TITLES[step] || 'Setup Step'}
            </h1>
          </div>
          <div className="font-mono-tabular text-xs font-semibold text-slate-600 dark:text-slate-400">
            Step {Math.min(step, 10)} / 10
          </div>
        </div>

        <div className="grid grid-cols-10 gap-1.5">
          {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => persistStep(n)}
              title={STEP_TITLES[n]}
              className={`h-2 rounded-full transition-colors cursor-pointer ${
                n === step
                  ? 'bg-blue-700 dark:bg-blue-500'
                  : n < step
                  ? 'bg-emerald-600 dark:bg-emerald-500'
                  : 'bg-slate-200 dark:bg-slate-700'
              }`}
            />
          ))}
        </div>
      </div>

      {error && (
        <div className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-xl text-sm text-red-800 dark:text-red-300 font-medium flex items-start gap-2.5">
          <AlertCircle className="w-5 h-5 text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Active Step Card */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 sm:p-8 space-y-6">
        {step === 1 && (
          <div className="space-y-5 max-w-xl">
            <div>
              <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
                Which department are you creating a timetable for?
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
                Select a saved department or type any custom engineering department name. All inputs are saved automatically.
              </p>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                College / Institution Name (optional, shown on PDF &amp; Excel headers)
              </label>
              <VoiceInput
                type="text"
                value={collegeName}
                onChangeValue={setCollegeName}
                placeholder="e.g. National Institute of Engineering"
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                Department Name *
              </label>
              <VoiceInput
                type="text"
                value={department}
                onChangeValue={setDepartment}
                placeholder="e.g. CSE, ECE, AI/ML, Civil, Mechanical"
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
              />
              {departments.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {departments.map((d) => (
                    <button
                      key={d.id}
                      type="button"
                      onClick={() => setDepartment(d.name)}
                      className={`px-3 py-1.5 text-xs font-semibold rounded-lg border cursor-pointer ${
                        department.toLowerCase() === d.name.toLowerCase()
                          ? 'bg-blue-700 dark:bg-blue-600 text-white border-blue-700 dark:border-blue-600'
                          : 'bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                      }`}
                    >
                      {d.name}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Which semester group would you like to schedule?
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {[
                { id: 'odd', title: 'Odd Semesters', desc: 'Semesters 1, 3, 5, 7' },
                { id: 'even', title: 'Even Semesters', desc: 'Semesters 2, 4, 6, 8' },
                { id: 'both', title: 'Both (All 8)', desc: 'Semesters 1 through 8' },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setSemesterGroup(opt.id as any)}
                  className={`text-left p-5 rounded-xl border transition-colors cursor-pointer ${
                    semesterGroup === opt.id
                      ? 'bg-blue-50 dark:bg-blue-950/50 border-blue-700 dark:border-blue-500'
                      : 'bg-white dark:bg-slate-950 border-slate-200 dark:border-slate-800 hover:border-slate-400 dark:hover:border-slate-600'
                  }`}
                >
                  <div className="font-display text-base font-bold text-slate-900 dark:text-slate-100">
                    {opt.title}
                  </div>
                  <div className="mt-1 text-sm text-slate-600 dark:text-slate-400">{opt.desc}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4">
            <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Select the individual semesters to generate together
            </h2>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {groupSemesters.map((sem) => {
                const selected = semesters.includes(sem);
                return (
                  <button
                    key={sem}
                    type="button"
                    onClick={() => toggleSemester(sem)}
                    className={`p-4 rounded-xl border text-left transition-colors cursor-pointer ${
                      selected
                        ? 'bg-blue-700 dark:bg-blue-600 text-white border-blue-700 dark:border-blue-600'
                        : 'bg-white dark:bg-slate-950 text-slate-800 dark:text-slate-200 border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800'
                    }`}
                  >
                    <div className="font-display text-base font-bold">Semester {sem}</div>
                    <div
                      className={`text-xs mt-0.5 ${
                        selected ? 'text-blue-100' : 'text-slate-500 dark:text-slate-400'
                      }`}
                    >
                      {selected ? 'Selected' : 'Click to include'}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-5">
            <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Configure sections for each selected semester
            </h2>
            <div className="space-y-4">
              {semesters.map((sem) => {
                const secList = sections[String(sem)] || ['A'];
                return (
                  <div key={sem} className="p-4 border border-slate-200 dark:border-slate-800 rounded-xl space-y-3">
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                      <div className="font-display font-bold text-slate-900 dark:text-slate-100">
                        Semester {sem}
                      </div>
                      <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400">
                          Number of sections:
                        </label>
                        <VoiceInput
                          type="number"
                          min={1}
                          max={10}
                          voiceMode="number"
                          value={secList.length}
                          onChangeValue={(v) => updateSectionCount(sem, v === '' ? 1 : Number(v))}
                          wrapperClassName="w-28"
                          className="w-full px-2.5 py-1.5 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg font-mono-tabular"
                        />
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {secList.map((secName, idx) => (
                        <div key={idx} className="flex items-center gap-1.5">
                          <span className="text-xs text-slate-500 dark:text-slate-400">Sec {idx + 1}:</span>
                          <VoiceInput
                            type="text"
                            voiceMode="code"
                            value={secName}
                            onChangeValue={(v) => updateSectionName(sem, idx, v)}
                            wrapperClassName="w-24"
                            className="w-full px-2.5 py-1.5 text-sm font-semibold border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg uppercase"
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {step === 5 && (
          <div className="space-y-5">
            <div>
              <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
                Add or review Classrooms and Laboratories
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
                Rooms and laboratories are checked globally to prevent two classes from using the same space simultaneously.
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-2">
              <VoiceInput
                type="text"
                value={newRoomName}
                onChangeValue={setNewRoomName}
                placeholder="Room or Lab name (e.g. LH-201, CS-Lab-1)"
                wrapperClassName="flex-1"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
              />
              <select
                value={newRoomType}
                onChange={(e) => setNewRoomType(e.target.value as 'Classroom' | 'Laboratory')}
                className="px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
              >
                <option value="Classroom">Classroom</option>
                <option value="Laboratory">Laboratory</option>
              </select>
              <button
                type="button"
                onClick={async () => {
                  if (!newRoomName.trim()) return;
                  try {
                    await api.createRoom({
                      name: newRoomName.trim(),
                      room_type: newRoomType,
                      department: department || 'General',
                    });
                    setNewRoomName('');
                    await onRefreshCatalog();
                  } catch (err) {
                    setError(err instanceof Error ? err.message : 'Unable to add room.');
                  }
                }}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                Add Room
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5">
              {roomsList.map((r) => (
                <div key={r.id} className="p-3 border border-slate-200 dark:border-slate-800 rounded-lg flex items-center justify-between">
                  <div>
                    <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">{r.name}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">{r.room_type}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {step === 6 && (
          <div className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
                  Verify Saved Faculty Members
                </h2>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Saved faculty members remain permanently in SQLite and can be reused across any semester or section.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAddFaculty(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-xs font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                ADD NEW FACULTY
              </button>
            </div>

            {facultyList.length === 0 ? (
              <div className="p-8 border border-dashed border-slate-300 dark:border-slate-700 rounded-xl text-center text-sm text-slate-600 dark:text-slate-400">
                No faculty saved yet. Click <strong>+ ADD NEW FACULTY</strong> to add faculty members.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {facultyList.map((f) => (
                  <div key={f.faculty_id} className="p-3.5 border border-slate-200 dark:border-slate-800 rounded-lg">
                    <div className="font-mono-tabular text-xs font-semibold text-blue-700 dark:text-blue-400">
                      {f.faculty_id}
                    </div>
                    <div className="font-semibold text-slate-900 dark:text-slate-100">{f.name}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{f.department}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {step === 7 && (
          <div className="space-y-6">
            <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
                  Assign Subjects, Faculty, Weekly Hours &amp; Rooms
                </h2>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Different lab subjects in the same section are automatically scheduled on different working days.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddFaculty(true)}
                  className="inline-flex items-center gap-1 px-3 py-2 bg-white dark:bg-slate-800 border border-blue-600 dark:border-blue-500 text-blue-700 dark:text-blue-300 hover:bg-blue-50 dark:hover:bg-blue-950/60 text-xs font-semibold rounded-lg cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  ADD NEW FACULTY
                </button>
                <button
                  type="button"
                  onClick={() => setShowAddSubject(true)}
                  className="inline-flex items-center gap-1 px-3 py-2 bg-white dark:bg-slate-800 border border-blue-600 dark:border-blue-500 text-blue-700 dark:text-blue-300 hover:bg-blue-50 dark:hover:bg-blue-950/60 text-xs font-semibold rounded-lg cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  ADD NEW SUBJECT
                </button>
              </div>
            </div>

            {/* Section Selector Tabs */}
            <div className="flex flex-wrap gap-2">
              {sectionCombos.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  onClick={() => setActiveAssignKey(c.key)}
                  className={`px-3.5 py-2 text-xs font-semibold rounded-lg border cursor-pointer ${
                    activeAssignKey === c.key
                      ? 'bg-slate-900 dark:bg-blue-600 text-white border-slate-900 dark:border-blue-600'
                      : 'bg-white dark:bg-slate-950 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800'
                  }`}
                >
                  Sem {c.semester} · Sec {c.section} (
                  {assignments.filter((a) => `${a.semester}-${a.section}` === c.key).length})
                </button>
              ))}
            </div>

            {/* Assignment Builder Row */}
            <div className="p-4 bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-800 rounded-xl grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Subject *
                </label>
                <select
                  value={formSubjId}
                  onChange={(e) => handleSelectSubjectForAssign(e.target.value)}
                  className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
                >
                  <option value="">-- Select Subject --</option>
                  {subjectsList.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.code ? `${s.code} · ${s.name}` : s.name} ({s.subject_type})
                    </option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Assigned Faculty *
                </label>
                <select
                  value={formFacId}
                  onChange={(e) => setFormFacId(e.target.value)}
                  className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
                >
                  <option value="">-- Select Faculty --</option>
                  {facultyList.map((f) => (
                    <option key={f.faculty_id} value={f.faculty_id}>
                      {f.name} ({f.faculty_id})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">Type</label>
                <select
                  value={formType}
                  onChange={(e) => {
                    const t = e.target.value as any;
                    setFormType(t);
                    setFormLabDur(t === 'Lab' || t === 'Practical' ? 2 : 1);
                  }}
                  className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
                >
                  <option value="Theory">Theory</option>
                  <option value="Lab">Lab</option>
                  <option value="Practical">Practical</option>
                  <option value="Project">Project</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Weekly Hrs
                </label>
                <VoiceInput
                  type="number"
                  min={1}
                  max={20}
                  voiceMode="number"
                  value={formHours}
                  onChangeValue={(v) => setFormHours(v === '' ? 1 : Number(v))}
                  className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-mono-tabular"
                />
              </div>

              <div className="md:col-span-3">
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Classroom / Laboratory
                </label>
                <select
                  value={formRoomId}
                  onChange={(e) => setFormRoomId(e.target.value)}
                  className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
                >
                  <option value="">-- Optional / Any --</option>
                  {roomsList.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} ({r.room_type})
                    </option>
                  ))}
                </select>
              </div>

              {(formType === 'Lab' || formType === 'Practical') && (
                <div className="md:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Periods per Session
                  </label>
                  <select
                    value={formLabDur}
                    onChange={(e) => setFormLabDur(Number(e.target.value))}
                    className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
                  >
                    <option value={2}>2 Consecutive Periods (Standard Lab)</option>
                    <option value={1}>1 Period</option>
                  </select>
                </div>
              )}

              <div className={formType === 'Lab' || formType === 'Practical' ? 'md:col-span-1' : 'md:col-span-3'}>
                <button
                  type="button"
                  onClick={handleAddAssignment}
                  className="w-full px-4 py-2 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg cursor-pointer"
                >
                  Assign
                </button>
              </div>
            </div>

            {/* Assigned List */}
            <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="bg-slate-50 dark:bg-slate-800/70 border-b border-slate-200 dark:border-slate-800 text-left text-xs font-semibold text-slate-600 dark:text-slate-300">
                    <th className="py-2.5 px-3">Class</th>
                    <th className="py-2.5 px-3">Subject</th>
                    <th className="py-2.5 px-3">Type</th>
                    <th className="py-2.5 px-3">Faculty</th>
                    <th className="py-2.5 px-3">Room / Lab</th>
                    <th className="py-2.5 px-3 text-right">Hrs/Wk</th>
                    <th className="py-2.5 px-3 text-right">Remove</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {assignments.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="p-6 text-center text-slate-500 dark:text-slate-400 text-xs">
                        No assignments added yet.
                      </td>
                    </tr>
                  ) : (
                    assignments.map((a, idx) => (
                      <tr key={idx}>
                        <td className="py-2.5 px-3 font-mono-tabular text-xs font-semibold text-slate-900 dark:text-slate-100">
                          Sem {a.semester} · {a.section}
                        </td>
                        <td className="py-2.5 px-3 font-medium text-slate-900 dark:text-slate-100">
                          {a.subject_code ? `${a.subject_code} · ${a.subject_name}` : a.subject_name}
                        </td>
                        <td className="py-2.5 px-3 text-xs text-slate-700 dark:text-slate-300">{a.subject_type}</td>
                        <td className="py-2.5 px-3 text-xs text-slate-700 dark:text-slate-300">
                          {a.faculty_name} ({a.faculty_id})
                        </td>
                        <td className="py-2.5 px-3 text-xs text-slate-700 dark:text-slate-300">
                          {a.room_name || '-'}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono-tabular font-semibold text-slate-900 dark:text-slate-100">
                          {a.weekly_hours}h
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          <button
                            type="button"
                            onClick={() => handleRemoveAssignment(idx)}
                            className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/60 rounded cursor-pointer"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {step === 8 && (
          <div className="space-y-4">
            <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Review &amp; Edit Faculty Availability
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Click Edit Availability on any assigned faculty member to adjust their available days, periods, or blocked slots.
            </p>
            <div className="divide-y divide-slate-200 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-xl">
              {facultyList
                .filter((f) => assignments.some((a) => a.faculty_id === f.faculty_id))
                .map((f) => (
                  <div key={f.faculty_id} className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div>
                      <div className="font-semibold text-slate-900 dark:text-slate-100">
                        {f.name}{' '}
                        <span className="font-mono-tabular text-xs text-slate-500 dark:text-slate-400">
                          · {f.faculty_id}
                        </span>
                      </div>
                      <div className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                        Available: {f.available_days.join(', ')} · Blocked slots: {f.unavailable_slots.length}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setEditingAvailFaculty(f)}
                      className="px-3.5 py-1.5 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 text-xs font-semibold rounded-lg self-start sm:self-auto cursor-pointer"
                    >
                      Edit Availability
                    </button>
                  </div>
                ))}
            </div>
          </div>
        )}

        {step === 9 && (
          <div className="space-y-6">
            <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Working Days, Saturday Configuration &amp; Faculty Relaxation
            </h2>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">
                Regular Working Days
              </label>
              <div className="flex flex-wrap gap-2">
                {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'].map((d) => {
                  const active = workingDays.includes(d);
                  return (
                    <button
                      key={d}
                      type="button"
                      onClick={() =>
                        setWorkingDays((prev) =>
                          prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d]
                        )
                      }
                      className={`px-4 py-2 text-xs font-semibold rounded-lg border cursor-pointer ${
                        active
                          ? 'bg-blue-700 dark:bg-blue-600 text-white border-blue-700 dark:border-blue-600'
                          : 'bg-white dark:bg-slate-950 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700'
                      }`}
                    >
                      {d}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="p-4 border border-slate-200 dark:border-slate-800 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                    Saturday Classes Configuration
                  </div>
                  <div className="text-xs text-slate-600 dark:text-slate-400">
                    Saturday remains visible in every timetable. By default it displays AICTE ACTIVITY.
                  </div>
                </div>
                <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-800 dark:text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={saturdayEnabled}
                    onChange={(e) => setSaturdayEnabled(e.target.checked)}
                    className="w-4 h-4 accent-blue-700"
                  />
                  Enable Regular Saturday Classes
                </label>
              </div>
              {saturdayEnabled && (
                <div className="pt-2 flex flex-wrap gap-2">
                  {TEACHING_PERIOD_LABELS.map((p) => {
                    const active = saturdayPeriods.includes(p.index);
                    return (
                      <button
                        key={p.index}
                        type="button"
                        onClick={() =>
                          setSaturdayPeriods((prev) =>
                            prev.includes(p.index)
                              ? prev.filter((x) => x !== p.index)
                              : [...prev, p.index].sort()
                          )
                        }
                        className={`px-3 py-1.5 text-xs font-medium rounded-lg border cursor-pointer ${
                          active
                            ? 'bg-blue-50 dark:bg-blue-950/60 border-blue-600 text-blue-800 dark:text-blue-300'
                            : 'bg-white dark:bg-slate-950 border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                        }`}
                      >
                        {p.title} ({p.label})
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="p-4 bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800 rounded-xl space-y-2">
              <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                Fixed College Non-Teaching Breaks (Locked)
              </div>
              <div className="text-xs text-slate-700 dark:text-slate-300">
                Morning Break: <strong>11:00–11:15 AM</strong> · Lunch Break: <strong>1:15–2:00 PM</strong> · Sunday:{' '}
                <strong>Closed (No Regular Classes)</strong>
              </div>
            </div>

            <label className="p-4 border border-slate-200 dark:border-slate-800 rounded-xl flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={preferRelaxation}
                onChange={(e) => setPreferRelaxation(e.target.checked)}
                className="w-4 h-4 mt-0.5 accent-blue-700"
              />
              <div>
                <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                  Prefer 1-Hour Faculty Relaxation Between Classes (Soft Optimization)
                </div>
                <div className="text-xs text-slate-600 dark:text-slate-400">
                  Attempts to provide one full 60-minute free teaching period between consecutive classes for every faculty member whenever possible without violating mandatory constraints.
                </div>
              </div>
            </label>
          </div>
        )}

        {step === 10 && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
                  Review All Inputs Before Generating Timetable
                </h2>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Verify every category below or click Edit to modify any step without losing saved progress.
                </p>
              </div>
              <button
                type="button"
                disabled={generating}
                onClick={handleGenerateTimetable}
                className="inline-flex items-center gap-2 px-5 py-2.5 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg disabled:opacity-60 whitespace-nowrap shrink-0 cursor-pointer"
              >
                <Sparkles className="w-4 h-4" />
                {generating ? 'Generating Timetable...' : 'Generate Sample Timetable'}
              </button>
            </div>

            {inputValidation && !inputValidation.valid && (
              <div className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-xl space-y-2">
                {inputValidation.errors.map((er, i) => (
                  <div key={i} className="text-xs text-red-800 dark:text-red-300">
                    <strong>{er.message}:</strong> {er.reason} ({er.suggestion})
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
              {[
                {
                  title: 'Department & College',
                  stepTarget: 1,
                  body: `${collegeName || 'College Timetable'} · Department: ${department}`,
                },
                {
                  title: 'Semesters & Sections',
                  stepTarget: 4,
                  body: semesters
                    .map((s) => `Sem ${s}: ${(sections[String(s)] || []).join(', ')}`)
                    .join(' | '),
                },
                {
                  title: 'Subject Assignments',
                  stepTarget: 7,
                  body: `${assignments.length} total assignments (${assignments.reduce((sum, a) => sum + a.weekly_hours, 0)} weekly teaching hours)`,
                },
                {
                  title: 'Working Days & Breaks',
                  stepTarget: 9,
                  body: `${workingDays.join(', ')}${saturdayEnabled ? ' + Saturday' : ' (Saturday: AICTE ACTIVITY)'} · Break 11:00–11:15 AM · Lunch 1:15–2:00 PM`,
                },
              ].map((card) => (
                <div
                  key={card.title}
                  className="p-4 border border-slate-200 dark:border-slate-800 rounded-xl flex items-start justify-between gap-3"
                >
                  <div>
                    <div className="font-display font-bold text-slate-900 dark:text-slate-100">{card.title}</div>
                    <div className="text-xs text-slate-600 dark:text-slate-400 mt-1">{card.body}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => persistStep(card.stepTarget)}
                    className="px-3 py-1 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 text-xs font-semibold rounded-md shrink-0 cursor-pointer"
                  >
                    Edit
                  </button>
                </div>
              ))}
            </div>

            {setup.entries.length > 0 && !setup.sample_outdated && (
              <div className="p-4 bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 rounded-xl flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-emerald-900 dark:text-emerald-200">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
                  <span>A sample timetable is already generated for this setup.</span>
                </div>
                <button
                  type="button"
                  onClick={() => persistStep(11)}
                  className="px-4 py-2 bg-emerald-700 hover:bg-emerald-800 dark:bg-emerald-600 dark:hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg cursor-pointer"
                >
                  Open Sample Preview
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Bottom Wizard Navigation */}
      <div className="flex items-center justify-between">
        <button
          type="button"
          disabled={step <= 1 || saving}
          onClick={handleBack}
          className="inline-flex items-center gap-2 px-5 py-2.5 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-200 text-sm font-semibold rounded-lg disabled:opacity-50 cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          Back
        </button>

        {step < 10 ? (
          <button
            type="button"
            disabled={saving}
            onClick={handleNext}
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg disabled:opacity-60 cursor-pointer"
          >
            {saving ? 'Saving...' : 'Next'}
            <ArrowRight className="w-4 h-4" />
          </button>
        ) : (
          <button
            type="button"
            disabled={generating}
            onClick={handleGenerateTimetable}
            className="inline-flex items-center gap-2 px-6 py-2.5 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg disabled:opacity-60 cursor-pointer"
          >
            <Sparkles className="w-4 h-4" />
            {generating ? 'Generating...' : 'Generate Sample Timetable'}
          </button>
        )}
      </div>

      {showAddFaculty && (
        <FacultyFormModal
          defaultDepartment={department}
          onClose={() => setShowAddFaculty(false)}
          onSaved={async (fac) => {
            setShowAddFaculty(false);
            await onRefreshCatalog();
            setFormFacId(fac.faculty_id);
          }}
        />
      )}

      {showAddSubject && (
        <SubjectFormModal
          defaultDepartment={department}
          defaultSemester={semesters[0] || 3}
          onClose={() => setShowAddSubject(false)}
          onSaved={async (subj) => {
            setShowAddSubject(false);
            await onRefreshCatalog();
            setFormSubjId(String(subj.id));
            setFormType(subj.subject_type);
            setFormHours(subj.default_weekly_hours);
            setFormLabDur(subj.default_lab_duration);
          }}
        />
      )}

      {editingAvailFaculty && (
        <FacultyFormModal
          initial={editingAvailFaculty}
          defaultDepartment={department}
          onClose={() => setEditingAvailFaculty(null)}
          onSaved={async () => {
            setEditingAvailFaculty(null);
            await onRefreshCatalog();
          }}
        />
      )}
    </div>
  );
};
