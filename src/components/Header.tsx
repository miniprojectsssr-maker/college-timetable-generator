import React from 'react';
import { LogOut, Moon, Sun } from 'lucide-react';
import type { ViewRoute } from '../types';

interface HeaderProps {
  currentView: ViewRoute;
  theme: 'light' | 'dark';
  userEmail?: string | null;
  onToggleTheme: () => void;
  onSignOut?: () => void;
  onNavigate: (view: ViewRoute) => void;
  onStartNew: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  currentView,
  theme,
  userEmail,
  onToggleTheme,
  onSignOut,
  onNavigate,
  onStartNew,
}) => {
  const navItems: { id: ViewRoute; label: string }[] = [
    { id: 'dashboard', label: 'Dashboard' },
    { id: 'wizard', label: 'Setup Wizard' },
    { id: 'departments', label: 'Departments' },
    { id: 'faculty', label: 'Faculty' },
    { id: 'subjects', label: 'Subjects' },
    { id: 'saved', label: 'Saved Timetables' },
  ];

  return (
    <header className="no-print sticky top-0 z-30 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 transition-colors">
      <div className="max-w-[1440px] mx-auto px-6 h-16 flex items-center justify-between gap-6">
        <button
          type="button"
          onClick={() => onNavigate('dashboard')}
          className="text-left font-display text-lg font-bold tracking-tight text-slate-900 dark:text-slate-100 whitespace-nowrap shrink-0 hover:text-blue-700 dark:hover:text-blue-400 transition-colors cursor-pointer"
        >
          College Automatic Timetable Generator
        </button>

        <nav className="hidden lg:flex items-center gap-5 text-sm font-medium">
          {navItems.map((item) => {
            const active = currentView === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                className={`whitespace-nowrap shrink-0 py-1 border-b-2 transition-colors cursor-pointer ${
                  active
                    ? 'border-blue-700 dark:border-blue-400 text-blue-700 dark:text-blue-400 font-semibold'
                    : 'border-transparent text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:border-slate-300 dark:hover:border-slate-600'
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Night Mode'}
            title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Night Mode'}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 border border-slate-200 dark:border-slate-700 rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            {theme === 'dark' ? <Sun className="w-3.5 h-3.5 text-amber-400" /> : <Moon className="w-3.5 h-3.5 text-slate-700" />}
            <span className="hidden sm:inline">{theme === 'dark' ? 'Light Mode' : 'Night Mode'}</span>
          </button>

          {userEmail && onSignOut && (
            <button
              type="button"
              onClick={onSignOut}
              title={`Signed in as ${userEmail} · Sign out`}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 border border-slate-200 dark:border-slate-700 rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden xl:inline max-w-[140px] truncate">{userEmail}</span>
              <span className="xl:hidden">Sign Out</span>
            </button>
          )}

          <button
            type="button"
            onClick={onStartNew}
            className="px-4 py-2 text-xs font-semibold text-white bg-blue-700 hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500 rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            Create New Timetable
          </button>
        </div>
      </div>

      {/* Mobile navigation strip */}
      <div className="lg:hidden border-t border-slate-100 dark:border-slate-800 px-4 py-2 flex items-center gap-4 overflow-x-auto text-xs font-medium">
        {navItems.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onNavigate(item.id)}
            className={`whitespace-nowrap shrink-0 px-2 py-1 rounded ${
              currentView === item.id
                ? 'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 font-semibold'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
    </header>
  );
};
