import React, { useMemo, useState } from 'react';
import { AlertTriangle, Edit2, Plus, Search, Trash2 } from 'lucide-react';
import { ApiError, api } from '../api';
import type { Subject } from '../types';
import { SubjectFormModal } from './Modals';
import { VoiceInput } from './VoiceInput';

interface SubjectManagerProps {
  subjectsList: Subject[];
  onRefresh: () => Promise<void>;
  defaultDepartment?: string;
}

export const SubjectManager: React.FC<SubjectManagerProps> = ({
  subjectsList,
  onRefresh,
  defaultDepartment = '',
}) => {
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<string>('ALL');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Subject | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<{ subject: Subject; message: string } | null>(null);
  const [error, setError] = useState('');

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return subjectsList.filter((s) => {
      if (typeFilter !== 'ALL' && s.subject_type !== typeFilter) return false;
      if (!q) return true;
      return (
        s.code.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q) ||
        s.department.toLowerCase().includes(q)
      );
    });
  }, [subjectsList, search, typeFilter]);

  const handleDelete = async (s: Subject, force = false) => {
    setError('');
    try {
      await api.deleteSubject(s.id, force);
      setDeleteConfirm(null);
      await onRefresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.data?.requires_confirmation) {
        setDeleteConfirm({ subject: s, message: err.data.message });
      } else {
        setDeleteConfirm(null);
        setError(err instanceof Error ? err.message : 'Unable to delete subject.');
      }
    }
  };

  return (
    <div className="max-w-[1440px] mx-auto px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900 dark:text-slate-100">Subject Management</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Maintain reusable subject master records in Firebase Firestore; subject codes are optional and section-level faculty and hours are stored independently.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditing(null);
            setModalOpen(true);
          }}
          className="inline-flex items-center gap-2 px-4 py-2.5 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          Add Subject
        </button>
      </div>

      {error && (
        <div className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-xl text-sm text-red-700 dark:text-red-300 font-medium">
          {error}
        </div>
      )}

      {deleteConfirm && (
        <div className="p-4 bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-700 rounded-xl flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-start gap-2.5 text-sm text-amber-900 dark:text-amber-200">
            <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
            <span>{deleteConfirm.message}</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setDeleteConfirm(null)}
              className="px-3 py-1.5 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-semibold rounded-lg cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => handleDelete(deleteConfirm.subject, true)}
              className="px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white text-xs font-semibold rounded-lg cursor-pointer"
            >
              Confirm Delete
            </button>
          </div>
        </div>
      )}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div className="relative w-full md:max-w-sm">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 z-10 pointer-events-none" />
            <VoiceInput
              type="text"
              value={search}
              onChangeValue={setSearch}
              placeholder="Search by subject code, name, or department..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg self-start">
            {['ALL', 'Theory', 'Lab', 'Practical', 'Project'].map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTypeFilter(t)}
                className={`px-3 py-1 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  typeFilter === t
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {t === 'ALL' ? 'All Types' : t}
              </button>
            ))}
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="p-10 text-center space-y-3">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              {subjectsList.length === 0
                ? 'No subjects saved yet. Add your first subject to reuse across semesters and sections.'
                : 'No subjects match your current filter.'}
            </p>
            {subjectsList.length === 0 && (
              <button
                type="button"
                onClick={() => {
                  setEditing(null);
                  setModalOpen(true);
                }}
                className="px-4 py-2 bg-blue-700 dark:bg-blue-600 text-white text-sm font-semibold rounded-lg cursor-pointer"
              >
                Add First Subject
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/70 border-b border-slate-200 dark:border-slate-800 text-left text-xs font-semibold text-slate-600 dark:text-slate-300">
                  <th className="py-3 px-4">Code (Optional)</th>
                  <th className="py-3 px-4">Subject Name</th>
                  <th className="py-3 px-4">Department</th>
                  <th className="py-3 px-4">Sem</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4 text-right">Weekly Hrs</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {filtered.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono-tabular text-xs font-semibold text-slate-800 dark:text-slate-200">
                      {s.code || <span className="text-slate-400 dark:text-slate-500 font-normal">—</span>}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-900 dark:text-slate-100">{s.name}</td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-300">{s.department}</td>
                    <td className="py-3 px-4 tabular-nums text-slate-600 dark:text-slate-300">Sem {s.semester}</td>
                    <td className="py-3 px-4 text-xs font-semibold text-slate-700 dark:text-slate-300">
                      {s.subject_type} · {s.default_lab_duration}p/session
                    </td>
                    <td className="py-3 px-4 text-right font-mono-tabular text-slate-900 dark:text-slate-100">
                      {s.default_weekly_hours}h
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(s);
                            setModalOpen(true);
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-md hover:bg-slate-50 dark:hover:bg-slate-700 cursor-pointer"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(s, false)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold text-red-700 dark:text-red-300 bg-white dark:bg-slate-800 border border-red-200 dark:border-red-800 rounded-md hover:bg-red-50 dark:hover:bg-red-950/60 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {modalOpen && (
        <SubjectFormModal
          initial={editing}
          defaultDepartment={defaultDepartment}
          onClose={() => setModalOpen(false)}
          onSaved={async () => {
            setModalOpen(false);
            await onRefresh();
          }}
        />
      )}
    </div>
  );
};
