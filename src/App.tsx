/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState } from 'react';
import { onAuthStateChanged, signInWithPopup, signOut, type User } from 'firebase/auth';
import { Calendar, Cloud, LogIn, Moon, ShieldCheck, Sun } from 'lucide-react';
import { api, clearApiCache } from './api';
import { Dashboard } from './components/Dashboard';
import { DepartmentManager } from './components/DepartmentManager';
import { FacultyManager } from './components/FacultyManager';
import { Header } from './components/Header';
import { SavedTimetables } from './components/SavedTimetables';
import { SetupWizard } from './components/SetupWizard';
import { SubjectManager } from './components/SubjectManager';
import { auth, ensureUserProfileDoc, googleProvider } from './firebase';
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
  const [authReady, setAuthReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [signingIn, setSigningIn] = useState(false);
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
      } else {
        setActiveSetup(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load application data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, async (nextUser) => {
      setUser(nextUser);
      setAuthReady(true);
      setError('');

      if (!nextUser) {
        clearApiCache();
        setDepartments([]);
        setRooms([]);
        setFacultyList([]);
        setSubjectsList([]);
        setSetupsList([]);
        setFinalizedList([]);
        setActiveSetup(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      try {
        await ensureUserProfileDoc(nextUser);
        await loadAll();
        const savedView = localStorage.getItem('tt_active_view') as ViewRoute | null;
        const savedSetupId = localStorage.getItem('tt_active_setup_id');
        if (savedView && ['dashboard', 'wizard', 'departments', 'faculty', 'subjects', 'saved'].includes(savedView)) {
          if (savedView === 'wizard' && !savedSetupId) {
            setView('dashboard');
          } else {
            setView(savedView);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to initialize Firebase workspace.');
        setLoading(false);
      }
    });

    return () => unsubscribe();
  }, []);

  const handleSignIn = async () => {
    setSigningIn(true);
    setError('');
    try {
      await signInWithPopup(auth, googleProvider);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Google Sign-In failed. Please allow popups and try again.');
    } finally {
      setSigningIn(false);
    }
  };

  const handleSignOut = async () => {
    clearApiCache();
    await signOut(auth);
  };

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
        !(activeSetup.departments && activeSetup.departments.length > 0) &&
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
        departments: [],
        semester_group: 'odd',
        semesters: [],
        sections: {},
        sections_by_dept: {},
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

  if (!authReady || (user && loading)) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-950 flex items-center justify-center text-sm font-medium text-slate-600 dark:text-slate-300">
        Loading College Automatic Timetable Generator...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex flex-col justify-between transition-colors">
        <div className="max-w-[1440px] w-full mx-auto px-6 h-16 flex items-center justify-between">
          <span className="font-display text-lg font-bold tracking-tight">
            College Automatic Timetable Generator
          </span>
          <button
            type="button"
            onClick={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg cursor-pointer"
          >
            {theme === 'dark' ? <Sun className="w-3.5 h-3.5 text-amber-400" /> : <Moon className="w-3.5 h-3.5 text-slate-700" />}
            <span>{theme === 'dark' ? 'Light Mode' : 'Night Mode'}</span>
          </button>
        </div>

        <div className="flex-1 flex items-center justify-center px-6 py-12">
          <div className="max-w-md w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-8 shadow-sm space-y-6">
            <div className="w-12 h-12 rounded-xl bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-800 flex items-center justify-center">
              <Calendar className="w-6 h-6 text-blue-700 dark:text-blue-400" />
            </div>

            <div className="space-y-2">
              <h1 className="font-display text-2xl font-bold text-slate-900 dark:text-slate-100">
                Sign in to Your Timetable Workspace
              </h1>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Your departments, faculty, subjects, draft setups, and finalized timetables are stored securely in Firebase Firestore for online access anywhere.
              </p>
            </div>

            <div className="space-y-2.5 text-xs text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
              <div className="flex items-center gap-2">
                <Cloud className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0" />
                <span>Automatic cloud saving in Firebase Firestore across devices</span>
              </div>
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                <span>Private per-account security rules &amp; PDF/Excel timetable export</span>
              </div>
            </div>

            {error && (
              <div className="p-3 bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 rounded-lg text-xs text-red-700 dark:text-red-300 font-medium">
                {error}
              </div>
            )}

            <button
              type="button"
              disabled={signingIn}
              onClick={handleSignIn}
              className="w-full inline-flex items-center justify-center gap-2.5 px-5 py-3 bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-sm font-semibold rounded-xl transition-colors disabled:opacity-60 cursor-pointer"
            >
              <LogIn className="w-4 h-4" />
              {signingIn ? 'Connecting to Google...' : 'Continue with Google'}
            </button>
          </div>
        </div>

        <div className="py-4 text-center text-xs text-slate-500 dark:text-slate-500">
          College Automatic Timetable Generator
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors">
      <Header
        currentView={view}
        theme={theme}
        userEmail={user.email}
        onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
        onSignOut={handleSignOut}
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
            defaultDepartment={activeSetup?.departments?.[0] || activeSetup?.department || ''}
            onRefresh={() => loadAll(activeSetup?.id)}
          />
        )}

        {view === 'subjects' && (
          <SubjectManager
            subjectsList={subjectsList}
            defaultDepartment={activeSetup?.departments?.[0] || activeSetup?.department || ''}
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
