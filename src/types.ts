export type ViewRoute =
  | 'dashboard'
  | 'wizard'
  | 'departments'
  | 'faculty'
  | 'subjects'
  | 'saved';

export interface Department {
  id: number;
  name: string;
  code: string;
  created_at: string;
}

export interface Room {
  id: number;
  name: string;
  room_type: 'Classroom' | 'Laboratory';
  department: string;
  capacity: number;
  created_at: string;
}

export interface Faculty {
  faculty_id: string;
  name: string;
  department: string;
  subjects_can_teach: string[];
  available_days: string[];
  available_periods: number[];
  unavailable_slots: string[];
  preferences: string;
  created_at: string;
  updated_at: string;
}

export interface Subject {
  id: number;
  code: string;
  name: string;
  department: string;
  semester: number;
  subject_type: 'Theory' | 'Lab' | 'Practical' | 'Project';
  default_weekly_hours: number;
  default_lab_duration: number;
  default_room_type: 'Classroom' | 'Laboratory';
  preferences: string;
  created_at: string;
  updated_at: string;
}

export interface SubjectAssignment {
  id?: number;
  setup_id?: string;
  department?: string;
  semester: number;
  section: string;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  subject_type: 'Theory' | 'Lab' | 'Practical' | 'Project';
  weekly_hours: number;
  faculty_id: string;
  faculty_name: string;
  room_id: number | null;
  room_name: string;
  lab_duration: number;
  preferences: string;
  merge_group_id?: string;
  merge_group_label?: string;
}

export interface TimetableEntry {
  id?: number;
  department?: string;
  semester: number;
  section: string;
  day: string;
  period_index: number;
  slot_label?: string;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  subject_type: string;
  faculty_id: string;
  faculty_name: string;
  room_id: number | null;
  room_name: string;
  is_lab: boolean;
  lab_session_id: string;
  duration: number;
  is_manual_edit: boolean;
  merge_group_id?: string;
  merge_group_label?: string;
  is_merged?: boolean;
  merged_with?: string[];
}

export interface TimetableSetup {
  id: string;
  college_name: string;
  department: string;
  departments?: string[];
  semester_group: 'odd' | 'even' | 'both';
  semesters: number[];
  sections: Record<string, string[]>;
  sections_by_dept?: Record<string, Record<string, string[]>>;
  working_days: string[];
  saturday_enabled: boolean;
  saturday_periods: number[];
  prefer_relaxation: boolean;
  current_step: number;
  status: 'draft' | 'sample_generated' | 'outdated' | 'finalized';
  sample_outdated: boolean;
  has_manual_edits: boolean;
  assignments: SubjectAssignment[];
  entries: TimetableEntry[];
  created_at: string;
  updated_at: string;
}

export interface AssignmentRefInfo {
  department?: string;
  semester?: number;
  section?: string;
  subject_id?: number;
  subject_code?: string;
  subject_name?: string;
  subject_type?: string;
  faculty_id?: string;
  faculty_name?: string;
  room_id?: number | null;
  room_name?: string;
  day?: string;
  period_index?: number;
  time?: string;
}

export interface ValidationIssue {
  error_code: string;
  category: string;
  message: string;
  faculty_id?: string;
  faculty_name?: string;
  day?: string;
  time?: string;
  first_assignment?: AssignmentRefInfo;
  second_assignment?: AssignmentRefInfo;
  reason: string;
  suggestion: string;
  step?: number;
}

export interface WorkloadItem {
  faculty_id: string;
  faculty_name: string;
  classes_per_day: Record<string, number>;
  total_weekly_hours: number;
  consecutive_teaching_periods: number;
  relaxation_periods_achieved: number;
}

export interface ValidationResult {
  valid: boolean;
  total_errors: number;
  total_warnings: number;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  workload_report?: WorkloadItem[];
  summary_message?: string;
}

export interface FinalizedTimetable {
  id: string;
  setup_id: string;
  college_name: string;
  department: string;
  setup_snapshot: TimetableSetup;
  entries: TimetableEntry[];
  validation: ValidationResult;
  workload: WorkloadItem[];
  confirmed_at: string;
}

export interface ScheduleColumn {
  key: string;
  type: 'teaching' | 'break' | 'lunch';
  period_index: number | null;
  label: string;
  title: string;
}

export const TIMETABLE_COLUMNS: ScheduleColumn[] = [
  { key: 'p0', type: 'teaching', period_index: 0, label: '9:00–10:00 AM', title: 'Period 1' },
  { key: 'p1', type: 'teaching', period_index: 1, label: '10:00–11:00 AM', title: 'Period 2' },
  { key: 'break', type: 'break', period_index: null, label: '11:00–11:15 AM', title: 'BREAK' },
  { key: 'p2', type: 'teaching', period_index: 2, label: '11:15 AM–12:15 PM', title: 'Period 3' },
  { key: 'p3', type: 'teaching', period_index: 3, label: '12:15–1:15 PM', title: 'Period 4' },
  { key: 'lunch', type: 'lunch', period_index: null, label: '1:15–2:00 PM', title: 'LUNCH' },
  { key: 'p4', type: 'teaching', period_index: 4, label: '2:00–3:00 PM', title: 'Period 5' },
  { key: 'p5', type: 'teaching', period_index: 5, label: '3:00–4:00 PM', title: 'Period 6' },
];

export const ALL_WEEK_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'] as const;
export const DEFAULT_WORKING_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'] as const;
export const TEACHING_PERIOD_LABELS = [
  { index: 0, label: '9:00–10:00 AM', title: 'Period 1' },
  { index: 1, label: '10:00–11:00 AM', title: 'Period 2' },
  { index: 2, label: '11:15 AM–12:15 PM', title: 'Period 3' },
  { index: 3, label: '12:15–1:15 PM', title: 'Period 4' },
  { index: 4, label: '2:00–3:00 PM', title: 'Period 5' },
  { index: 5, label: '3:00–4:00 PM', title: 'Period 6' },
];
