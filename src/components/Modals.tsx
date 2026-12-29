import React, { useState } from 'react';
import { AlertTriangle, RefreshCw, X } from 'lucide-react';
import { ApiError, api } from '../api';
import {
  ALL_WEEK_DAYS,
  DEFAULT_WORKING_DAYS,
  TEACHING_PERIOD_LABELS,
  type Faculty,
  type Room,
  type Subject,
  type TimetableEntry,
  type ValidationIssue,
} from '../types';
import { VoiceInput } from './VoiceInput';

interface FacultyModalProps {
  initial?: Faculty | null;
  defaultDepartment?: string;
  onClose: () => void;
  onSaved: (faculty: Faculty) => void;
}

export const FacultyFormModal: React.FC<FacultyModalProps> = ({
  initial,
  defaultDepartment = '',
  onClose,
  onSaved,
}) => {
  const isEdit = Boolean(initial);
  const [facultyId, setFacultyId] = useState(initial?.faculty_id || '');
  const [name, setName] = useState(initial?.name || '');
  const [department, setDepartment] = useState(initial?.department || defaultDepartment);
  const [subjectsText, setSubjectsText] = useState((initial?.subjects_can_teach || []).join(', '));
  const [availableDays, setAvailableDays] = useState<string[]>(
    initial?.available_days || [...DEFAULT_WORKING_DAYS]
  );
  const [availablePeriods, setAvailablePeriods] = useState<number[]>(
    initial?.available_periods || [0, 1, 2, 3, 4, 5]
  );
  const [unavailableSlots, setUnavailableSlots] = useState<string[]>(initial?.unavailable_slots || []);
  const [preferences, setPreferences] = useState(initial?.preferences || '');
  const [error, setError] = useState('');
  const [dupWarning, setDupWarning] = useState('');
  const [saving, setSaving] = useState(false);

  const toggleDay = (d: string) => {
    setAvailableDays((prev) => (prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d]));
  };

  const togglePeriod = (p: number) => {
    setAvailablePeriods((prev) => (prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p].sort()));
  };

  const toggleUnavailable = (slotKey: string) => {
    setUnavailableSlots((prev) =>
      prev.includes(slotKey) ? prev.filter((x) => x !== slotKey) : [...prev, slotKey]
    );
  };

  const handleSubmit = async (confirmDuplicate = false) => {
    setError('');
    setSaving(true);
    try {
      const payload = {
        faculty_id: facultyId.trim(),
        name: name.trim(),
        department: department.trim(),
        subjects_can_teach: subjectsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        available_days: availableDays,
        available_periods: availablePeriods,
        unavailable_slots: unavailableSlots,
        preferences: preferences.trim(),
        confirm_duplicate: confirmDuplicate,
      };
      const saved =
        isEdit && initial
          ? await api.updateFaculty(initial.faculty_id, payload)
          : await api.createFaculty(payload);
      onSaved(saved);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.data?.duplicate_warning) {
        setDupWarning(err.data.message);
      } else {
        setError(err instanceof Error ? err.message : 'Failed to save faculty.');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 dark:bg-slate-950/80 flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl w-full max-w-2xl max-h-[90vh] overflow-y-auto shadow-xl">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <h3 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
            {isEdit ? `Edit Faculty · ${initial?.faculty_id}` : 'Add New Faculty'}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-4">
          {error && (
            <div className="p-3 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-lg text-sm text-red-700 dark:text-red-300 font-medium">
              {error}
            </div>
          )}

          {dupWarning && (
            <div className="p-4 bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-700 rounded-lg space-y-3">
              <div className="flex items-start gap-2 text-sm text-amber-900 dark:text-amber-200 font-medium">
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
                <span>{dupWarning}</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleSubmit(true)}
                  className="px-3 py-1.5 bg-amber-700 hover:bg-amber-800 text-white text-xs font-semibold rounded-md cursor-pointer"
                >
                  Confirm Different Person &amp; Save
                </button>
                <button
                  type="button"
                  onClick={() => setDupWarning('')}
                  className="px-3 py-1.5 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-semibold rounded-md cursor-pointer"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Faculty ID (Unique)
              </label>
              <VoiceInput
                type="text"
                value={facultyId}
                disabled={isEdit}
                voiceMode="code"
                onChangeValue={setFacultyId}
                placeholder="e.g. FAC-101 (auto-generated if empty)"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:bg-slate-100 dark:disabled:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Faculty Name *
              </label>
              <VoiceInput
                type="text"
                value={name}
                onChangeValue={setName}
                placeholder="e.g. Dr. Ananya Rao"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Department *
              </label>
              <VoiceInput
                type="text"
                value={department}
                onChangeValue={setDepartment}
                placeholder="e.g. CSE"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Subjects Can Teach (comma-separated)
              </label>
              <VoiceInput
                type="text"
                value={subjectsText}
                voiceMode="append"
                onChangeValue={setSubjectsText}
                placeholder="e.g. DSA, CN, Web Lab"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
              Available Days
            </label>
            <div className="flex flex-wrap gap-2">
              {ALL_WEEK_DAYS.map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => toggleDay(d)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-lg border cursor-pointer ${
                    availableDays.includes(d)
                      ? 'bg-blue-700 dark:bg-blue-600 text-white border-blue-700 dark:border-blue-600'
                      : 'bg-white dark:bg-slate-950 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800'
                  }`}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
              Available Teaching Periods
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {TEACHING_PERIOD_LABELS.map((p) => (
                <button
                  key={p.index}
                  type="button"
                  onClick={() => togglePeriod(p.index)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-lg border text-left cursor-pointer ${
                    availablePeriods.includes(p.index)
                      ? 'bg-blue-50 dark:bg-blue-950/60 text-blue-800 dark:text-blue-300 border-blue-600'
                      : 'bg-white dark:bg-slate-950 text-slate-500 dark:text-slate-400 border-slate-200 dark:border-slate-800'
                  }`}
                >
                  {p.title} · {p.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
              Specific Unavailable Day-Period Slots (optional click to block)
            </label>
            <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
              <table className="w-full text-[11px] border-collapse">
                <thead>
                  <tr className="bg-slate-100 dark:bg-slate-800">
                    <th className="p-1.5 text-left border-b border-slate-200 dark:border-slate-700">Day</th>
                    {TEACHING_PERIOD_LABELS.map((p) => (
                      <th
                        key={p.index}
                        className="p-1.5 text-center border-b border-slate-200 dark:border-slate-700 font-mono-tabular"
                      >
                        P{p.index + 1}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ALL_WEEK_DAYS.map((d) => (
                    <tr key={d} className="border-b border-slate-100 dark:border-slate-800 last:border-0">
                      <td className="p-1.5 font-medium text-slate-700 dark:text-slate-300">{d.slice(0, 3)}</td>
                      {TEACHING_PERIOD_LABELS.map((p) => {
                        const key = `${d}:${p.index}`;
                        const blocked = unavailableSlots.includes(key);
                        return (
                          <td key={p.index} className="p-1 text-center">
                            <button
                              type="button"
                              onClick={() => toggleUnavailable(key)}
                              className={`w-full py-1 rounded text-[10px] font-semibold cursor-pointer ${
                                blocked
                                  ? 'bg-red-100 dark:bg-red-950/70 text-red-700 dark:text-red-300 border border-red-300 dark:border-red-800'
                                  : 'bg-slate-50 dark:bg-slate-800/70 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700'
                              }`}
                            >
                              {blocked ? 'Blocked' : 'Avail'}
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Optional Preferences
            </label>
            <VoiceInput
              type="text"
              value={preferences}
              voiceMode="append"
              onChangeValue={setPreferences}
              placeholder="e.g. Prefers morning slots for labs"
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>
        </div>

        <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 flex items-center justify-end gap-3 bg-slate-50 dark:bg-slate-900/80 rounded-b-xl">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSubmit(false)}
            className="px-5 py-2 text-sm font-semibold text-white bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 rounded-lg disabled:opacity-60 cursor-pointer"
          >
            {saving ? 'Saving...' : isEdit ? 'Update Faculty' : 'Save Faculty Permanently'}
          </button>
        </div>
      </div>
    </div>
  );
};

interface SubjectModalProps {
  initial?: Subject | null;
  defaultDepartment?: string;
  defaultSemester?: number;
  onClose: () => void;
  onSaved: (subject: Subject) => void;
}

export const SubjectFormModal: React.FC<SubjectModalProps> = ({
  initial,
  defaultDepartment = '',
  defaultSemester = 3,
  onClose,
  onSaved,
}) => {
  const isEdit = Boolean(initial);
  const [code, setCode] = useState(initial?.code || '');
  const [name, setName] = useState(initial?.name || '');
  const [department, setDepartment] = useState(initial?.department || defaultDepartment);
  const [semester, setSemester] = useState<number>(initial?.semester || defaultSemester);
  const [subjectType, setSubjectType] = useState<Subject['subject_type']>(
    initial?.subject_type || 'Theory'
  );
  const [weeklyHours, setWeeklyHours] = useState<number>(initial?.default_weekly_hours || 3);
  const [labDuration, setLabDuration] = useState<number>(initial?.default_lab_duration || 2);
  const [preferences, setPreferences] = useState(initial?.preferences || '');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const handleTypeChange = (t: Subject['subject_type']) => {
    setSubjectType(t);
    if (!isEdit) {
      if (t === 'Lab' || t === 'Practical') {
        setWeeklyHours(2);
        setLabDuration(2);
      } else {
        setWeeklyHours(3);
        setLabDuration(1);
      }
    }
  };

  const handleSubmit = async () => {
    setError('');
    setSaving(true);
    try {
      const payload = {
        code: code.trim().toUpperCase(),
        name: name.trim(),
        department: department.trim(),
        semester: Number(semester),
        subject_type: subjectType,
        default_weekly_hours: Number(weeklyHours),
        default_lab_duration:
          subjectType === 'Lab' || subjectType === 'Practical' ? Number(labDuration) : 1,
        default_room_type:
          subjectType === 'Lab' || subjectType === 'Practical'
            ? ('Laboratory' as const)
            : ('Classroom' as const),
        preferences: preferences.trim(),
      };
      const saved =
        isEdit && initial
          ? await api.updateSubject(initial.id, payload)
          : await api.createSubject(payload);
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save subject.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 dark:bg-slate-950/80 flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl w-full max-w-lg shadow-xl">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <h3 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
            {isEdit ? `Edit Subject · ${initial?.code || initial?.name}` : 'Add New Subject'}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-4">
          {error && (
            <div className="p-3 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-lg text-sm text-red-700 dark:text-red-300 font-medium">
              {error}
            </div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Subject Code (Optional)
              </label>
              <VoiceInput
                type="text"
                value={code}
                voiceMode="code"
                onChangeValue={setCode}
                placeholder="e.g. CS301 (optional)"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg uppercase focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Subject Name *
              </label>
              <VoiceInput
                type="text"
                value={name}
                onChangeValue={setName}
                placeholder="e.g. Data Structures"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Department *
              </label>
              <VoiceInput
                type="text"
                value={department}
                onChangeValue={setDepartment}
                placeholder="e.g. CSE"
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Default Semester
              </label>
              <select
                value={semester}
                onChange={(e) => setSemester(Number(e.target.value))}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-600"
              >
                {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
                  <option key={s} value={s}>
                    Semester {s}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Subject Type
              </label>
              <select
                value={subjectType}
                onChange={(e) => handleTypeChange(e.target.value as Subject['subject_type'])}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-600"
              >
                <option value="Theory">Theory</option>
                <option value="Lab">Lab</option>
                <option value="Practical">Practical</option>
                <option value="Project">Project</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Weekly Hours
              </label>
              <VoiceInput
                type="number"
                min={1}
                max={20}
                voiceMode="number"
                value={weeklyHours}
                onChangeValue={(v) => setWeeklyHours(v === '' ? 1 : Number(v))}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Session Periods
              </label>
              <select
                value={labDuration}
                disabled={subjectType === 'Theory'}
                onChange={(e) => setLabDuration(Number(e.target.value))}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 disabled:bg-slate-100 dark:disabled:bg-slate-800"
              >
                <option value={1}>1 Period (1 hr)</option>
                <option value={2}>2 Consecutive (2 hrs)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Optional Preferences
            </label>
            <VoiceInput
              type="text"
              value={preferences}
              voiceMode="append"
              onChangeValue={setPreferences}
              placeholder="e.g. Separate lab day required"
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>
        </div>

        <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 flex items-center justify-end gap-3 bg-slate-50 dark:bg-slate-900/80 rounded-b-xl">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleSubmit}
            className="px-5 py-2 text-sm font-semibold text-white bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 rounded-lg disabled:opacity-60 cursor-pointer"
          >
            {saving ? 'Saving...' : isEdit ? 'Update Subject' : 'Save Subject Permanently'}
          </button>
        </div>
      </div>
    </div>
  );
};

interface ManualEditModalProps {
  setupId: string;
  entry: TimetableEntry;
  facultyList: Faculty[];
  roomsList: Room[];
  workingDays: string[];
  saturdayEnabled: boolean;
  onClose: () => void;
  onSaved: (setup: any, validation: any) => void;
}

export const ManualEditModal: React.FC<ManualEditModalProps> = ({
  setupId,
  entry,
  facultyList,
  roomsList,
  workingDays,
  saturdayEnabled,
  onClose,
  onSaved,
}) => {
  const [newDay, setNewDay] = useState(entry.day);
  const [newPeriod, setNewPeriod] = useState(entry.period_index);
  const [newFacultyId, setNewFacultyId] = useState(entry.faculty_id);
  const [newRoomId, setNewRoomId] = useState<string>(entry.room_id ? String(entry.room_id) : '');
  const [saving, setSaving] = useState(false);
  const [conflictErrors, setConflictErrors] = useState<ValidationIssue[]>([]);
  const [suggestions, setSuggestions] = useState<{ day: string; period_index: number; label: string }[]>([]);
  const [errMsg, setErrMsg] = useState('');

  const availableDays = saturdayEnabled
    ? [...new Set([...workingDays, 'Saturday'])]
    : workingDays;

  const isLabBlock = entry.is_lab && entry.duration === 2;
  const periodOptions = isLabBlock
    ? [
        { index: 0, label: 'Periods 1–2 (9:00–11:00 AM)' },
        { index: 2, label: 'Periods 3–4 (11:15 AM–1:15 PM)' },
        { index: 4, label: 'Periods 5–6 (2:00–4:00 PM)' },
      ]
    : TEACHING_PERIOD_LABELS.map((p) => ({ index: p.index, label: `${p.title} (${p.label})` }));

  const handleSave = async () => {
    setSaving(true);
    setErrMsg('');
    setConflictErrors([]);
    setSuggestions([]);
    try {
      const res = await api.editEntry(setupId, {
        department: entry.department,
        semester: entry.semester,
        section: entry.section,
        old_day: entry.day,
        old_period_index: entry.period_index,
        new_day: newDay,
        new_period_index: newPeriod,
        new_faculty_id: newFacultyId,
        new_room_id: newRoomId ? Number(newRoomId) : null,
      });
      onSaved(res.setup, res.validation);
    } catch (err) {
      if (err instanceof ApiError && err.data) {
        setErrMsg(err.message);
        setConflictErrors(err.data.validation?.errors || []);
        setSuggestions(err.data.suggestions || []);
      } else {
        setErrMsg(err instanceof Error ? err.message : 'Failed to validate manual edit.');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 dark:bg-slate-950/80 flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl w-full max-w-xl max-h-[90vh] overflow-y-auto shadow-xl">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
              Edit Timetable Slot · {entry.subject_code || entry.subject_name}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {entry.department ? `${entry.department} · ` : ''}Semester {entry.semester} · Section {entry.section} ·{' '}
              {entry.subject_name} {isLabBlock ? '(2-Period Lab Session)' : ''}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-4">
          {(entry.is_merged || entry.merge_group_id) && (
            <div className="p-3 bg-violet-50 dark:bg-violet-950/40 border border-violet-200 dark:border-violet-800 rounded-lg text-xs text-violet-900 dark:text-violet-200 font-medium">
              Merged class: Moving or updating this slot updates all linked classes together
              {entry.merged_with && entry.merged_with.length > 0
                ? ` (${entry.merged_with.join(', ')})`
                : ''}
              .
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">Day</label>
              <select
                value={newDay}
                onChange={(e) => setNewDay(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
              >
                {availableDays.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                {isLabBlock ? 'Consecutive 2-Period Lab Slot' : 'Teaching Period'}
              </label>
              <select
                value={newPeriod}
                onChange={(e) => setNewPeriod(Number(e.target.value))}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
              >
                {periodOptions.map((opt) => (
                  <option key={opt.index} value={opt.index}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Assigned Faculty
              </label>
              <select
                value={newFacultyId}
                onChange={(e) => setNewFacultyId(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
              >
                {facultyList.map((f) => (
                  <option key={f.faculty_id} value={f.faculty_id}>
                    {f.name} ({f.faculty_id})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Classroom / Laboratory
              </label>
              <select
                value={newRoomId}
                onChange={(e) => setNewRoomId(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
              >
                <option value="">-- Unassigned --</option>
                {roomsList.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} ({r.room_type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {(errMsg || conflictErrors.length > 0) && (
            <div className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-lg space-y-3">
              <div className="text-sm font-bold text-red-800 dark:text-red-300">{errMsg || 'Conflict Detected'}</div>
              {conflictErrors.map((ce, idx) => (
                <div
                  key={idx}
                  className="text-xs text-red-700 dark:text-red-300 space-y-1 border-t border-red-200 dark:border-red-800 pt-2 first:border-0 first:pt-0"
                >
                  <div className="font-semibold">{ce.message}</div>
                  <div>{ce.reason}</div>
                  {ce.second_assignment && (
                    <div className="text-red-800 dark:text-red-200">
                      Conflicting class:{' '}
                      {ce.second_assignment.department ? `${ce.second_assignment.department} · ` : ''}
                      Sem {ce.second_assignment.semester} Sec {ce.second_assignment.section} ·{' '}
                      {ce.second_assignment.subject_code || ce.second_assignment.subject_name} (
                      {ce.second_assignment.time})
                    </div>
                  )}
                  <div className="font-medium text-slate-800 dark:text-slate-200">Suggestion: {ce.suggestion}</div>
                </div>
              ))}
              {suggestions.length > 0 && (
                <div className="pt-2 border-t border-red-200 dark:border-red-800">
                  <div className="text-xs font-semibold text-slate-800 dark:text-slate-200 mb-1.5">
                    Valid Available Alternatives (click to apply):
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {suggestions.map((sg, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => {
                          setNewDay(sg.day);
                          setNewPeriod(sg.period_index);
                        }}
                        className="px-2.5 py-1 bg-white dark:bg-slate-800 border border-blue-300 dark:border-blue-700 text-blue-800 dark:text-blue-300 text-xs font-medium rounded hover:bg-blue-50 dark:hover:bg-blue-950/60 cursor-pointer"
                      >
                        {sg.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 flex items-center justify-end gap-3 bg-slate-50 dark:bg-slate-900/80 rounded-b-xl">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="px-5 py-2 text-sm font-semibold text-white bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 rounded-lg disabled:opacity-60 cursor-pointer"
          >
            {saving ? 'Validating...' : 'Validate & Apply Change'}
          </button>
        </div>
      </div>
    </div>
  );
};

interface RegenerateConfirmModalProps {
  onKeepManual: () => void;
  onDiscardManual: () => void;
  onCancel: () => void;
  loading: boolean;
}

export const RegenerateConfirmModal: React.FC<RegenerateConfirmModalProps> = ({
  onKeepManual,
  onDiscardManual,
  onCancel,
  loading,
}) => {
  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 dark:bg-slate-950/80 flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl w-full max-w-lg shadow-xl">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2.5">
          <RefreshCw className="w-5 h-5 text-amber-600 dark:text-amber-400" />
          <h3 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
            Manual Timetable Edits Detected
          </h3>
        </div>

        <div className="p-6 space-y-4">
          <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
            You have manually edited classes in the current sample timetable. How would you like to
            generate an alternative valid arrangement?
          </p>

          <div className="space-y-3">
            <button
              type="button"
              disabled={loading}
              onClick={onKeepManual}
              className="w-full text-left p-4 border border-blue-300 dark:border-blue-700 bg-blue-50/60 dark:bg-blue-950/40 hover:bg-blue-50 dark:hover:bg-blue-950/70 rounded-xl transition-colors cursor-pointer disabled:opacity-60"
            >
              <div className="text-sm font-bold text-blue-900 dark:text-blue-200">
                Keep current manual changes as fixed assignments while generating an alternative
              </div>
              <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Your manually edited periods stay locked in place, and the remaining classes are rearranged into another valid timetable.
              </div>
            </button>

            <button
              type="button"
              disabled={loading}
              onClick={onDiscardManual}
              className="w-full text-left p-4 border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 hover:bg-slate-50 dark:hover:bg-slate-800 rounded-xl transition-colors cursor-pointer disabled:opacity-60"
            >
              <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                Generate a completely new arrangement using the original saved inputs
              </div>
              <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Discards manual slot edits and searches for a fresh valid timetable arrangement across all subjects.
              </div>
            </button>
          </div>
        </div>

        <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 flex justify-end bg-slate-50 dark:bg-slate-900/80 rounded-b-xl">
          <button
            type="button"
            disabled={loading}
            onClick={onCancel}
            className="px-4 py-2 text-sm font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 cursor-pointer"
          >
            Cancel &amp; Keep Current Timetable
          </button>
        </div>
      </div>
    </div>
  );
};
