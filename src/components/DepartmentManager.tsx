import React, { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { ApiError, api } from '../api';
import type { Department, Room } from '../types';
import { VoiceInput } from './VoiceInput';

interface DepartmentManagerProps {
  departments: Department[];
  rooms: Room[];
  onRefresh: () => Promise<void>;
}

const DEPT_DRAFT_KEY = 'tt_dept_mgr_draft';

export const DepartmentManager: React.FC<DepartmentManagerProps> = ({
  departments,
  rooms,
  onRefresh,
}) => {
  const [deptName, setDeptName] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(DEPT_DRAFT_KEY) || '{}').deptName || '';
    } catch {
      return '';
    }
  });
  const [deptCode, setDeptCode] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(DEPT_DRAFT_KEY) || '{}').deptCode || '';
    } catch {
      return '';
    }
  });
  const [roomName, setRoomName] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(DEPT_DRAFT_KEY) || '{}').roomName || '';
    } catch {
      return '';
    }
  });
  const [roomType, setRoomType] = useState<'Classroom' | 'Laboratory'>(() => {
    try {
      return JSON.parse(localStorage.getItem(DEPT_DRAFT_KEY) || '{}').roomType === 'Laboratory'
        ? 'Laboratory'
        : 'Classroom';
    } catch {
      return 'Classroom';
    }
  });
  const [roomDept, setRoomDept] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(DEPT_DRAFT_KEY) || '{}').roomDept || '';
    } catch {
      return '';
    }
  });
  const [error, setError] = useState('');

  useEffect(() => {
    try {
      localStorage.setItem(
        DEPT_DRAFT_KEY,
        JSON.stringify({ deptName, deptCode, roomName, roomType, roomDept })
      );
    } catch {
      // ignore storage errors
    }
  }, [deptName, deptCode, roomName, roomType, roomDept]);

  const addDepartment = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await api.createDepartment(deptName, deptCode);
      setDeptName('');
      setDeptCode('');
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save department.');
    }
  };

  const addRoom = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await api.createRoom({
        name: roomName,
        room_type: roomType,
        department: roomDept || 'General',
      });
      setRoomName('');
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add room.');
    }
  };

  const removeRoom = async (id: number) => {
    setError('');
    try {
      await api.deleteRoom(id, false);
      await onRefresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.data?.requires_confirmation) {
        await api.deleteRoom(id, true);
        await onRefresh();
      } else {
        setError(err instanceof Error ? err.message : 'Failed to delete room.');
      }
    }
  };

  return (
    <div className="max-w-[1440px] mx-auto px-6 py-8 space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-slate-900 dark:text-slate-100">
          Departments, Classrooms &amp; Laboratories
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Manage academic departments, lecture halls, and laboratories stored permanently in Firebase Firestore.
        </p>
      </div>

      {error && (
        <div className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-xl text-sm text-red-700 dark:text-red-300 font-medium">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Departments */}
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
          <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">Departments</h2>
          <form onSubmit={addDepartment} className="flex flex-col sm:flex-row gap-2">
            <VoiceInput
              type="text"
              value={deptName}
              onChangeValue={setDeptName}
              placeholder="Department name (e.g. CSE, AI/ML)"
              wrapperClassName="flex-1"
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
            />
            <VoiceInput
              type="text"
              value={deptCode}
              voiceMode="code"
              onChangeValue={setDeptCode}
              placeholder="Code (optional)"
              wrapperClassName="w-full sm:w-32"
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              Add
            </button>
          </form>

          {departments.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">No departments added yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg">
              {departments.map((d) => (
                <div key={d.id} className="px-4 py-3 flex items-center justify-between">
                  <div>
                    <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">{d.name}</span>
                    {d.code && (
                      <span className="ml-2 font-mono-tabular text-xs text-slate-500 dark:text-slate-400">
                        · {d.code}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteDepartment(d.id);
                      await onRefresh();
                    }}
                    className="p-1.5 text-slate-500 dark:text-slate-400 hover:text-red-700 dark:hover:text-red-400 cursor-pointer"
                    title="Delete department"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Classrooms & Labs */}
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
          <h2 className="font-display text-lg font-bold text-slate-900 dark:text-slate-100">
            Classrooms &amp; Laboratories
          </h2>
          <form onSubmit={addRoom} className="grid grid-cols-1 sm:grid-cols-4 gap-2">
            <VoiceInput
              type="text"
              value={roomName}
              onChangeValue={setRoomName}
              placeholder="Room / Lab (e.g. Lab-1)"
              wrapperClassName="sm:col-span-2"
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
            />
            <select
              value={roomType}
              onChange={(e) => setRoomType(e.target.value as 'Classroom' | 'Laboratory')}
              className="px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
            >
              <option value="Classroom">Classroom</option>
              <option value="Laboratory">Laboratory</option>
            </select>
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              Add
            </button>
            <VoiceInput
              type="text"
              value={roomDept}
              onChangeValue={setRoomDept}
              placeholder="Department (optional, default General)"
              wrapperClassName="sm:col-span-4"
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg"
            />
          </form>

          {rooms.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">No classrooms or laboratories saved yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg max-h-96 overflow-y-auto">
              {rooms.map((r) => (
                <div key={r.id} className="px-4 py-3 flex items-center justify-between">
                  <div>
                    <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">{r.name}</span>
                    <span className="ml-2 text-xs text-slate-500 dark:text-slate-400">
                      · {r.room_type} · {r.department}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeRoom(r.id)}
                    className="p-1.5 text-slate-500 dark:text-slate-400 hover:text-red-700 dark:hover:text-red-400 cursor-pointer"
                    title="Delete room"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
