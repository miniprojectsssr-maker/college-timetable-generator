/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState } from 'react';
import { api } from './api';
import { Dashboard } from './components/Dashboard';
import { DepartmentManager } from './components/DepartmentManager';
import { FacultyManager } from './components/FacultyManager';
import { Header } from './components/Header';
import { SavedTimetables } from './components/SavedTimetables';
import { SetupWizard } from './components/SetupWizard';
import { SubjectManager } from './components/SubjectManager';
import type {
  Department,
  Faculty,
  FinalizedTimetable,
  Room,
  Subject,
  TimetableSetup,
  ViewRoute,
} from './types';

export default function App() {
  const [view, setView] = useState<ViewRoute>('dashboard');
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      return localStorage.getItem('tt_theme') === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [departments, setDepartments] = useState<Department[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [facultyList, setFacultyList] = useState<Faculty[]>([]);
  const [subjectsList, setSubjectsList] = useState<Subject[]>([]);
  const [setupsList, setSetupsList] = useState<TimetableSetup[]>([]);
  const [finalizedList, setFinalizedList] = useState<FinalizedTimetable[]>([]);
  const [activeSetup, setActiveSetup] = useState<TimetableSetup | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem('tt_theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const loadAll = async (preserveActiveId?: string) => {
    try {
      const [depts, rms, facs, subjs, setups, finals] = await Promise.all([
        api.listDepartments(),
        api.listRooms(),
        api.listFaculty(),
        api.listSubjects(),
        api.listSetups(),
        api.listFinalized(),
      ]);
      setDepartments(depts);
      setRooms(rms);
      setFacultyList(facs);
      setSubjectsList(subjs);
      setSetupsList(setups);
      setFinalizedList(finals);

      const savedId = preserveActiveId || localStorage.getItem('tt_active_setup_id');
      if (savedId) {
        const match = setups.find((s) => s.id === savedId);
        if (match) {
          setActiveSetup(match);
          return;
        }
      }
      if (setups.length > 0) {
        setActiveSetup(setups[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load application data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll().then(() => {
      const savedView = localStorage.getItem('tt_active_view') as ViewRoute | null;
      const savedSetupId = localStorage.getItem('tt_active_setup_id');
      if (savedView && ['dashboard', 'wizard', 'departments', 'faculty', 'subjects', 'saved'].includes(savedView)) {
        if (savedView === 'wizard' && !savedSetupId) {
          setView('dashboard');
        } else {
          setView(savedView);
        }
      }
    });
  }, []);

  const navigate = (next: ViewRoute) => {
    setView(next);
    localStorage.setItem('tt_active_view', next);
  };

  const handleStartNew = async () => {
    setError('');
    try {
      // If current active setup is completely blank and has no entries/assignments, reuse it without discarding anything
      if (
        activeSetup &&
        !activeSetup.department &&
        !activeSetup.college_name &&
        activeSetup.assignments.length === 0 &&
        activeSetup.entries.length === 0 &&
        activeSetup.semesters.length === 0 &&
        activeSetup.current_step === 1
      ) {
        localStorage.setItem('tt_active_setup_id', activeSetup.id);
        navigate('wizard');
        return;
      }

      const fresh = await api.saveProgress({
        college_name: '',
        department: '',
        semester_group: 'odd',
        semesters: [],
        sections: {},
        working_days: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
        saturday_enabled: false,
        saturday_periods: [0, 1, 2, 3],
        prefer_relaxation: true,
        current_step: 1,
        assignments: [],
      });
      localStorage.setItem('tt_active_setup_id', fresh.id);
      setActiveSetup(fresh);
      await loadAll(fresh.id);
      navigate('wizard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start a new timetable setup.');
    }
  };

  const handleContinueSetup = async () => {
    if (activeSetup) {
      navigate('wizard');
      return;
    }
    if (setupsList.length > 0) {
      setActiveSetup(setupsList[0]);
      localStorage.setItem('tt_active_setup_id', setupsList[0].id);
      navigate('wizard');
      return;
    }
    await handleStartNew();
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-950 flex items-center justify-center text-sm font-medium text-slate-600 dark:text-slate-300">
        Loading College Automatic Timetable Generator...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors">
      <Header
        currentView={view}
        theme={theme}
        onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
        onNavigate={navigate}
        onStartNew={handleStartNew}
      />

      {error && (
        <div className="max-w-[1440px] mx-auto px-6 pt-4">
          <div className="p-4 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-xl text-sm text-red-700 dark:text-red-300 font-medium">
            {error}
          </div>
        </div>
      )}

      <main className="pb-16">
        {view === 'dashboard' && (
          <Dashboard
            latestSetup={activeSetup || setupsList[0] || null}
            departmentsCount={departments.length}
            facultyCount={facultyList.length}
            subjectsCount={subjectsList.length}
            roomsCount={rooms.length}
            finalizedList={finalizedList}
            onStartNew={handleStartNew}
            onContinueSetup={handleContinueSetup}
            onNavigate={navigate}
          />
        )}

        {view === 'wizard' && activeSetup && (
          <SetupWizard
            setup={activeSetup}
            departments={departments}
            facultyList={facultyList}
            subjectsList={subjectsList}
            roomsList={rooms}
            onSetupUpdated={(updated) => {
              setActiveSetup(updated);
              setSetupsList((prev) => {
                const exists = prev.some((s) => s.id === updated.id);
                return exists
                  ? prev.map((s) => (s.id === updated.id ? updated : s))
                  : [updated, ...prev];
              });
            }}
            onRefreshCatalog={async () => {
              await loadAll(activeSetup.id);
            }}
            onFinalized={async () => {
              await loadAll(activeSetup.id);
              navigate('saved');
            }}
          />
        )}

        {view === 'departments' && (
          <DepartmentManager
            departments={departments}
            rooms={rooms}
            onRefresh={() => loadAll(activeSetup?.id)}
          />
        )}

        {view === 'faculty' && (
          <FacultyManager
            facultyList={facultyList}
            defaultDepartment={activeSetup?.department || ''}
            onRefresh={() => loadAll(activeSetup?.id)}
          />
        )}

        {view === 'subjects' && (
          <SubjectManager
            subjectsList={subjectsList}
            defaultDepartment={activeSetup?.department || ''}
            onRefresh={() => loadAll(activeSetup?.id)}
          />
        )}

        {view === 'saved' && (
          <SavedTimetables
            finalizedList={finalizedList}
            setupsList={setupsList}
            onResumeSetup={(s) => {
              setActiveSetup(s);
              localStorage.setItem('tt_active_setup_id', s.id);
              navigate('wizard');
            }}
          />
        )}
      </main>
    </div>
  );
}
