import React, { useMemo, useState } from 'react';
import { AlertTriangle, Edit2, Plus, Search, Trash2 } from 'lucide-react';
import { ApiError, api } from '../api';
import type { Faculty } from '../types';
import { FacultyFormModal } from './Modals';
import { VoiceInput } from './VoiceInput';

interface FacultyManagerProps {
  facultyList: Faculty[];
  onRefresh: () => Promise<void>;
  defaultDepartment?: string;
}

export const FacultyManager: React.FC<FacultyManagerProps> = ({
  facultyList,
  onRefresh,
  defaultDepartment = '',
}) => {
  const [search, setSearch] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Faculty | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<{ faculty: Faculty; message: string } | null>(null);
  const [error, setError] = useState('');

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return facultyList;
    return facultyList.filter(
      (f) =>
        f.name.toLowerCase().includes(q) ||
        f.faculty_id.toLowerCase().includes(q) ||
        f.department.toLowerCase().includes(q)
    );
  }, [facultyList, search]);

  const handleDelete = async (f: Faculty, force = false) => {
    setError('');
    try {
      await api.deleteFaculty(f.faculty_id, force);
      setDeleteConfirm(null);
      await onRefresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.data?.requires_confirmation) {
        setDeleteConfirm({ faculty: f, message: err.data.message });
      } else {
        setDeleteConfirm(null);
        setError(err instanceof Error ? err.message : 'Unable to delete faculty.');
      }
    }
  };

  return (
    <div className="max-w-[1440px] mx-auto px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900 dark:text-slate-100">Faculty Management</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Permanently manage faculty profiles, unique IDs, available days, and period slots in Firebase Firestore.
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
          Add Faculty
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
              onClick={() => handleDelete(deleteConfirm.faculty, true)}
              className="px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white text-xs font-semibold rounded-lg cursor-pointer"
            >
              Confirm Delete
            </button>
          </div>
        </div>
      )}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="relative w-full sm:max-w-sm">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 z-10 pointer-events-none" />
            <VoiceInput
              type="text"
              value={search}
              onChangeValue={setSearch}
              placeholder="Search by faculty name, ID, or department..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400 tabular-nums">
            Showing {filtered.length} of {facultyList.length} faculty records
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="p-10 text-center space-y-3">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              {facultyList.length === 0
                ? 'No faculty members saved yet. Add your first faculty member to reuse across timetables.'
                : 'No faculty records match your search filter.'}
            </p>
            {facultyList.length === 0 && (
              <button
                type="button"
                onClick={() => {
                  setEditing(null);
                  setModalOpen(true);
                }}
                className="px-4 py-2 bg-blue-700 dark:bg-blue-600 text-white text-sm font-semibold rounded-lg cursor-pointer"
              >
                Add First Faculty
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/70 border-b border-slate-200 dark:border-slate-800 text-left text-xs font-semibold text-slate-600 dark:text-slate-300">
                  <th className="py-3 px-4">Faculty ID</th>
                  <th className="py-3 px-4">Name</th>
                  <th className="py-3 px-4">Department</th>
                  <th className="py-3 px-4">Subjects</th>
                  <th className="py-3 px-4">Available Days</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {filtered.map((f) => (
                  <tr key={f.faculty_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono-tabular text-xs font-semibold text-slate-800 dark:text-slate-200">
                      {f.faculty_id}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-900 dark:text-slate-100">{f.name}</td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-300">{f.department}</td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-400 text-xs">
                      {f.subjects_can_teach.length > 0 ? f.subjects_can_teach.join(', ') : 'Any assigned'}
                    </td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-400 text-xs">
                      {f.available_days.map((d) => d.slice(0, 3)).join(' · ')}
                      {f.unavailable_slots.length > 0 && (
                        <span className="text-amber-700 dark:text-amber-400">
                          {' '}
                          · {f.unavailable_slots.length} blocked slot(s)
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(f);
                            setModalOpen(true);
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-md hover:bg-slate-50 dark:hover:bg-slate-700 cursor-pointer"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(f, false)}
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
        <FacultyFormModal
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
