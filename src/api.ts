import type {
  Department,
  Faculty,
  FinalizedTimetable,
  Room,
  Subject,
  TimetableSetup,
  ValidationResult,
} from './types';

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  const cleanPath = path.startsWith('/') ? path.slice(1) : path;
  const configuredApiBase = (import.meta.env.VITE_API_BASE_URL || '').trim();
  if (configuredApiBase) {
    const normalized = configuredApiBase.endsWith('/') ? configuredApiBase : `${configuredApiBase}/`;
    return `${normalized}${cleanPath}`;
  }
  const base = import.meta.env.BASE_URL || '/';
  if (base === './' || base === '.') {
    return `./${cleanPath}`;
  }
  const normalizedBase = base.endsWith('/') ? base : `${base}/`;
  return `${normalizedBase}${cleanPath}`;
}

export class ApiError extends Error {
  status: number;
  data: any;
  constructor(message: string, status: number, data: any) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(url), {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers || {}),
    },
  });
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { error: text };
  }
  if (!res.ok) {
    const msg = data?.message || data?.error || `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, data);
  }
  return data as T;
}

export const api = {
  // Departments
  listDepartments: () => request<Department[]>('/api/departments'),
  createDepartment: (name: string, code = '') =>
    request<Department>('/api/departments', {
      method: 'POST',
      body: JSON.stringify({ name, code }),
    }),
  deleteDepartment: (id: number) =>
    request<{ deleted: boolean }>(`/api/departments/${id}`, { method: 'DELETE' }),

  // Rooms & Labs
  listRooms: () => request<Room[]>('/api/rooms'),
  createRoom: (payload: Partial<Room>) =>
    request<Room>('/api/rooms', { method: 'POST', body: JSON.stringify(payload) }),
  updateRoom: (id: number, payload: Partial<Room>) =>
    request<Room>(`/api/rooms/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteRoom: (id: number, force = false) =>
    request<any>(`/api/rooms/${id}?force=${force}`, { method: 'DELETE' }),

  // Faculty
  listFaculty: (search = '') =>
    request<Faculty[]>(`/api/faculty?search=${encodeURIComponent(search)}`),
  createFaculty: (payload: Partial<Faculty> & { confirm_duplicate?: boolean }) =>
    request<Faculty>('/api/faculty', { method: 'POST', body: JSON.stringify(payload) }),
  updateFaculty: (facultyId: string, payload: Partial<Faculty>) =>
    request<Faculty>(`/api/faculty/${encodeURIComponent(facultyId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteFaculty: (facultyId: string, force = false) =>
    request<any>(`/api/faculty/${encodeURIComponent(facultyId)}?force=${force}`, {
      method: 'DELETE',
    }),

  // Subjects
  listSubjects: (search = '', department = '') =>
    request<Subject[]>(
      `/api/subjects?search=${encodeURIComponent(search)}&department=${encodeURIComponent(department)}`
    ),
  createSubject: (payload: Partial<Subject>) =>
    request<Subject>('/api/subjects', { method: 'POST', body: JSON.stringify(payload) }),
  updateSubject: (id: number, payload: Partial<Subject>) =>
    request<Subject>(`/api/subjects/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteSubject: (id: number, force = false) =>
    request<any>(`/api/subjects/${id}?force=${force}`, { method: 'DELETE' }),

  // Setups & Progress
  listSetups: () => request<TimetableSetup[]>('/api/setups'),
  getLatestSetup: () => request<TimetableSetup | null>('/api/setups/latest'),
  getSetup: (id: string) => request<TimetableSetup>(`/api/setups/${encodeURIComponent(id)}`),
  saveProgress: (payload: Partial<TimetableSetup> & { mark_outdated?: boolean }) =>
    request<TimetableSetup>('/api/setups/progress', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  validateInputs: (setupId: string) =>
    request<ValidationResult>(`/api/setups/${encodeURIComponent(setupId)}/validate-inputs`, {
      method: 'POST',
    }),
  generateSample: (setupId: string) =>
    request<{ success: boolean; message: string; setup: TimetableSetup; validation: ValidationResult }>(
      `/api/setups/${encodeURIComponent(setupId)}/generate`,
      { method: 'POST' }
    ),
  validateTimetable: (setupId: string) =>
    request<ValidationResult>(`/api/setups/${encodeURIComponent(setupId)}/validate`, {
      method: 'POST',
    }),
  editEntry: (
    setupId: string,
    payload: {
      semester: number;
      section: string;
      old_day: string;
      old_period_index: number;
      new_day: string;
      new_period_index: number;
      new_faculty_id?: string;
      new_room_id?: number | null;
    }
  ) =>
    request<{ saved: boolean; valid: boolean; setup: TimetableSetup; validation: ValidationResult; message: string }>(
      `/api/setups/${encodeURIComponent(setupId)}/edit-entry`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  regenerate: (setupId: string, mode?: 'keep_manual' | 'discard_manual') =>
    request<{
      regenerated: boolean;
      same_as_current: boolean;
      message: string;
      setup: TimetableSetup;
      validation: ValidationResult;
    }>(`/api/setups/${encodeURIComponent(setupId)}/regenerate`, {
      method: 'POST',
      body: JSON.stringify(mode ? { mode } : {}),
    }),
  confirmFinal: (setupId: string) =>
    request<{ confirmed: boolean; message: string; finalized: FinalizedTimetable }>(
      `/api/setups/${encodeURIComponent(setupId)}/confirm`,
      { method: 'POST' }
    ),

  // Finalized
  listFinalized: () => request<FinalizedTimetable[]>('/api/finalized'),
  getFinalized: (id: string) =>
    request<FinalizedTimetable>(`/api/finalized/${encodeURIComponent(id)}`),
};
