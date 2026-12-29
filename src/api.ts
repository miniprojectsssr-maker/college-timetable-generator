import {
  collection,
  deleteDoc,
  doc,
  getDoc,
  getDocs,
  limit,
  query,
  serverTimestamp,
  setDoc,
  Timestamp,
  updateDoc,
  where,
} from 'firebase/firestore';
import { auth, db, handleFirestoreError, OperationType } from './firebase';
import {
  DEFAULT_WORKING_DAYS,
  type Department,
  type Faculty,
  type FinalizedTimetable,
  type Room,
  type Subject,
  type SubjectAssignment,
  type TimetableEntry,
  type TimetableSetup,
  type ValidationResult,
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

async function computeRequest<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(apiUrl(url), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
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

async function downloadExport(url: string, body: unknown, fallbackFilename: string): Promise<void> {
  const res = await fetch(apiUrl(url), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(data?.error || `Export failed (${res.status})`, res.status, data);
  }
  const blob = await res.blob();
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match?.[1] || fallbackFilename;
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
}

// -------- Workspace Memory Cache (kept in sync with Firestore) --------
interface WorkspaceCache {
  uid: string | null;
  departments: Department[] | null;
  rooms: Room[] | null;
  faculty: Faculty[] | null;
  subjects: Subject[] | null;
  setups: TimetableSetup[] | null;
  finalized: FinalizedTimetable[] | null;
  seenSignatures: Record<string, any[]>;
}

const cache: WorkspaceCache = {
  uid: null,
  departments: null,
  rooms: null,
  faculty: null,
  subjects: null,
  setups: null,
  finalized: null,
  seenSignatures: {},
};

export function clearApiCache(): void {
  cache.uid = null;
  cache.departments = null;
  cache.rooms = null;
  cache.faculty = null;
  cache.subjects = null;
  cache.setups = null;
  cache.finalized = null;
  cache.seenSignatures = {};
}

function requireUid(): string {
  const uid = auth.currentUser?.uid;
  if (!uid) {
    throw new ApiError('Please sign in with Google to access your timetables.', 401, {});
  }
  if (cache.uid && cache.uid !== uid) {
    clearApiCache();
  }
  cache.uid = uid;
  return uid;
}

function tsToIso(val: unknown): string {
  if (val instanceof Timestamp) return val.toDate().toISOString();
  if (val && typeof (val as any).toDate === 'function') {
    return (val as any).toDate().toISOString();
  }
  if (typeof val === 'string' && val) return val;
  return new Date().toISOString();
}

function sanitizeValue(val: unknown): any {
  if (val === undefined) return null;
  if (val === null || typeof val === 'string' || typeof val === 'number' || typeof val === 'boolean') {
    return val;
  }
  if (Array.isArray(val)) {
    return val.map((item) => sanitizeValue(item));
  }
  if (typeof val === 'object') {
    const out: Record<string, any> = {};
    for (const [k, v] of Object.entries(val as Record<string, unknown>)) {
      if (v !== undefined) {
        out[k] = sanitizeValue(v);
      }
    }
    return out;
  }
  return String(val);
}

function randomHexId(len = 24): string {
  const bytes = new Uint8Array(Math.ceil(len / 2));
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('').slice(0, len);
}

function toSafeDocId(prefix: string, raw: string): string {
  const clean = raw.trim();
  if (/^[a-zA-Z0-9_-]+$/.test(clean) && clean.length <= 100) {
    return `${prefix}_${clean}`;
  }
  let hex = '';
  for (let i = 0; i < clean.length && hex.length < 100; i++) {
    hex += clean.charCodeAt(i).toString(16).padStart(2, '0');
  }
  return `${prefix}_${hex || randomHexId(12)}`;
}

function nextNumericId(existingIds: number[]): number {
  const maxId = existingIds.reduce((m, n) => (Number.isFinite(n) && n > m ? n : m), 0);
  return maxId + 1;
}

function normalizeAssignment(a: Partial<SubjectAssignment>, setupId: string): SubjectAssignment {
  const subjType = (a.subject_type || 'Theory') as SubjectAssignment['subject_type'];
  const labDur = Number(a.lab_duration || (subjType === 'Lab' || subjType === 'Practical' ? 2 : 1));
  return {
    setup_id: setupId,
    department: String(a.department || '').trim().slice(0, 120),
    semester: Number(a.semester || 1),
    section: String(a.section || '').trim(),
    subject_id: Number(a.subject_id || 0),
    subject_code: String(a.subject_code || '').slice(0, 32),
    subject_name: String(a.subject_name || '').slice(0, 160),
    subject_type: subjType,
    weekly_hours: Number(a.weekly_hours || 1),
    faculty_id: String(a.faculty_id || '').slice(0, 64),
    faculty_name: String(a.faculty_name || '').slice(0, 120),
    room_id: a.room_id ? Number(a.room_id) : null,
    room_name: String(a.room_name || '').slice(0, 120),
    lab_duration: labDur,
    preferences: String(a.preferences || '').trim().slice(0, 500),
    merge_group_id: String(a.merge_group_id || '').trim().slice(0, 80),
    merge_group_label: String(a.merge_group_label || '').trim().slice(0, 200),
  };
}

function normalizeEntry(e: Partial<TimetableEntry>): TimetableEntry {
  return {
    department: String(e.department || '').trim().slice(0, 120),
    semester: Number(e.semester || 1),
    section: String(e.section || ''),
    day: String(e.day || ''),
    period_index: Number(e.period_index ?? 0),
    slot_label: String(e.slot_label || ''),
    subject_id: Number(e.subject_id || 0),
    subject_code: String(e.subject_code || ''),
    subject_name: String(e.subject_name || ''),
    subject_type: String(e.subject_type || 'Theory'),
    faculty_id: String(e.faculty_id || ''),
    faculty_name: String(e.faculty_name || ''),
    room_id: e.room_id ? Number(e.room_id) : null,
    room_name: String(e.room_name || ''),
    is_lab: Boolean(e.is_lab),
    lab_session_id: String(e.lab_session_id || ''),
    duration: Number(e.duration || 1),
    is_manual_edit: Boolean(e.is_manual_edit),
    is_merged: Boolean(e.is_merged),
    merge_group_id: String(e.merge_group_id || '').trim().slice(0, 80),
    merge_group_label: String(e.merge_group_label || '').trim().slice(0, 200),
    merged_with: Array.isArray(e.merged_with) ? e.merged_with.map(String) : [],
  };
}

function docToDepartment(data: Record<string, any>): Department {
  return {
    id: Number(data.numericId),
    name: String(data.name || ''),
    code: String(data.code || ''),
    created_at: tsToIso(data.createdAt),
  };
}

function docToRoom(data: Record<string, any>): Room {
  return {
    id: Number(data.numericId),
    name: String(data.name || ''),
    room_type: (data.roomType === 'Laboratory' ? 'Laboratory' : 'Classroom') as Room['room_type'],
    department: String(data.department || 'General'),
    capacity: Number(data.capacity || 60),
    created_at: tsToIso(data.createdAt),
  };
}

function docToFaculty(data: Record<string, any>): Faculty {
  return {
    faculty_id: String(data.facultyId || ''),
    name: String(data.name || ''),
    department: String(data.department || ''),
    subjects_can_teach: Array.isArray(data.subjectsCanTeach) ? data.subjectsCanTeach.map(String) : [],
    available_days: Array.isArray(data.availableDays) ? data.availableDays.map(String) : [...DEFAULT_WORKING_DAYS],
    available_periods: Array.isArray(data.availablePeriods) ? data.availablePeriods.map(Number) : [0, 1, 2, 3, 4, 5],
    unavailable_slots: Array.isArray(data.unavailableSlots) ? data.unavailableSlots.map(String) : [],
    preferences: String(data.preferences || ''),
    created_at: tsToIso(data.createdAt),
    updated_at: tsToIso(data.updatedAt),
  };
}

function docToSubject(data: Record<string, any>): Subject {
  return {
    id: Number(data.numericId),
    code: String(data.code || ''),
    name: String(data.name || ''),
    department: String(data.department || ''),
    semester: Number(data.semester || 1),
    subject_type: (data.subjectType || 'Theory') as Subject['subject_type'],
    default_weekly_hours: Number(data.defaultWeeklyHours || 3),
    default_lab_duration: Number(data.defaultLabDuration || 2),
    default_room_type: (data.defaultRoomType === 'Laboratory' ? 'Laboratory' : 'Classroom') as Subject['default_room_type'],
    preferences: String(data.preferences || ''),
    created_at: tsToIso(data.createdAt),
    updated_at: tsToIso(data.updatedAt),
  };
}

function docToSetup(id: string, data: Record<string, any>): TimetableSetup {
  const legacyDept = String(data.department || '');
  const departments = Array.isArray(data.departments) && data.departments.length > 0
    ? data.departments.map((d: any) => String(d || '').trim()).filter(Boolean)
    : legacyDept
      ? [legacyDept]
      : [];
  const rawSections = (data.sections && typeof data.sections === 'object' ? data.sections : {}) as Record<string, string[]>;
  const rawSectionsByDept = (
    data.sectionsByDept && typeof data.sectionsByDept === 'object'
      ? data.sectionsByDept
      : {}
  ) as Record<string, Record<string, string[]>>;
  const sectionsByDept: Record<string, Record<string, string[]>> =
    Object.keys(rawSectionsByDept).length > 0
      ? rawSectionsByDept
      : departments.length === 1 && Object.keys(rawSections).length > 0
        ? { [departments[0]]: rawSections }
        : {};
  return {
    id,
    college_name: String(data.collegeName || ''),
    department: legacyDept || departments.join(', ').slice(0, 120),
    departments,
    semester_group: (data.semesterGroup || 'odd') as TimetableSetup['semester_group'],
    semesters: Array.isArray(data.semesters) ? data.semesters.map(Number) : [],
    sections: rawSections,
    sections_by_dept: sectionsByDept,
    working_days: Array.isArray(data.workingDays) ? data.workingDays.map(String) : [...DEFAULT_WORKING_DAYS],
    saturday_enabled: Boolean(data.saturdayEnabled),
    saturday_periods: Array.isArray(data.saturdayPeriods) ? data.saturdayPeriods.map(Number) : [0, 1, 2, 3],
    prefer_relaxation: data.preferRelaxation !== undefined ? Boolean(data.preferRelaxation) : true,
    current_step: Number(data.currentStep || 1),
    status: (data.status || 'draft') as TimetableSetup['status'],
    sample_outdated: Boolean(data.sampleOutdated),
    has_manual_edits: Boolean(data.hasManualEdits),
    assignments: Array.isArray(data.assignments)
      ? data.assignments.map((a: any) => normalizeAssignment({ ...a, department: a?.department || departments[0] || legacyDept }, id))
      : [],
    entries: Array.isArray(data.entries)
      ? data.entries.map((e: any) => normalizeEntry({ ...e, department: e?.department || departments[0] || legacyDept }))
      : [],
    created_at: tsToIso(data.createdAt),
    updated_at: tsToIso(data.updatedAt),
  };
}

function docToFinalized(id: string, data: Record<string, any>): FinalizedTimetable {
  return {
    id,
    setup_id: String(data.setupId || ''),
    college_name: String(data.collegeName || ''),
    department: String(data.department || ''),
    setup_snapshot: (data.setupSnapshot || {}) as TimetableSetup,
    entries: Array.isArray(data.entries) ? data.entries.map((e: any) => normalizeEntry(e)) : [],
    validation: (data.validation || {}) as ValidationResult,
    workload: Array.isArray(data.workload) ? data.workload : [],
    confirmed_at: tsToIso(data.confirmedAt),
  };
}

async function listUserCollection(uid: string, subcol: string): Promise<Array<{ id: string; data: Record<string, any> }>> {
  const path = `users/${uid}/${subcol}`;
  try {
    const q = query(collection(db, 'users', uid, subcol), where('ownerId', '==', uid), limit(300));
    const snap = await getDocs(q);
    return snap.docs.map((d) => ({ id: d.id, data: d.data() as Record<string, any> }));
  } catch (err) {
    handleFirestoreError(err, OperationType.LIST, path);
  }
}

async function getDepartmentsFresh(): Promise<Department[]> {
  const uid = requireUid();
  const rows = await listUserCollection(uid, 'departments');
  const list = rows.map((r) => docToDepartment(r.data)).sort((a, b) => a.name.localeCompare(b.name));
  cache.departments = list;
  return list;
}

async function getRoomsFresh(): Promise<Room[]> {
  const uid = requireUid();
  const rows = await listUserCollection(uid, 'rooms');
  const list = rows
    .map((r) => docToRoom(r.data))
    .sort((a, b) => a.room_type.localeCompare(b.room_type) || a.name.localeCompare(b.name));
  cache.rooms = list;
  return list;
}

async function getFacultyFresh(): Promise<Faculty[]> {
  const uid = requireUid();
  const rows = await listUserCollection(uid, 'faculty');
  const list = rows.map((r) => docToFaculty(r.data)).sort((a, b) => a.name.localeCompare(b.name));
  cache.faculty = list;
  return list;
}

async function getSubjectsFresh(): Promise<Subject[]> {
  const uid = requireUid();
  const rows = await listUserCollection(uid, 'subjects');
  const list = rows
    .map((r) => docToSubject(r.data))
    .sort((a, b) => a.semester - b.semester || a.code.localeCompare(b.code));
  cache.subjects = list;
  return list;
}

async function getSetupsFresh(): Promise<TimetableSetup[]> {
  const uid = requireUid();
  const rows = await listUserCollection(uid, 'setups');
  const list = rows
    .map((r) => docToSetup(r.id, r.data))
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  cache.setups = list;
  return list;
}

async function getFinalizedFresh(): Promise<FinalizedTimetable[]> {
  const uid = requireUid();
  const rows = await listUserCollection(uid, 'finalized');
  const list = rows
    .map((r) => docToFinalized(r.id, r.data))
    .sort((a, b) => b.confirmed_at.localeCompare(a.confirmed_at));
  cache.finalized = list;
  return list;
}

async function ensureCatalogLoaded() {
  const [faculty, subjects, rooms, setups, finalized] = await Promise.all([
    cache.faculty ? Promise.resolve(cache.faculty) : getFacultyFresh(),
    cache.subjects ? Promise.resolve(cache.subjects) : getSubjectsFresh(),
    cache.rooms ? Promise.resolve(cache.rooms) : getRoomsFresh(),
    cache.setups ? Promise.resolve(cache.setups) : getSetupsFresh(),
    cache.finalized ? Promise.resolve(cache.finalized) : getFinalizedFresh(),
  ]);
  return { faculty, subjects, rooms, setups, finalized };
}

async function upsertDepartmentInternal(name: string, code = ''): Promise<Department> {
  const uid = requireUid();
  const cleanName = name.trim().slice(0, 120);
  const cleanCode = code.trim().slice(0, 32);
  if (!cleanName) {
    throw new ApiError('Department name is required.', 400, {});
  }
  const existingList = cache.departments || (await getDepartmentsFresh());
  const existing = existingList.find((d) => d.name.toLowerCase() === cleanName.toLowerCase());
  if (existing) {
    if (cleanCode && cleanCode !== existing.code) {
      const path = `users/${uid}/departments/${existing.id}`;
      try {
        await updateDoc(doc(db, 'users', uid, 'departments', String(existing.id)), {
          name: existing.name,
          code: cleanCode,
          updatedAt: serverTimestamp(),
        });
      } catch (err) {
        handleFirestoreError(err, OperationType.UPDATE, path);
      }
      const updated = { ...existing, code: cleanCode };
      cache.departments = existingList.map((d) => (d.id === existing.id ? updated : d));
      return updated;
    }
    return existing;
  }

  const numericId = nextNumericId(existingList.map((d) => d.id));
  const path = `users/${uid}/departments/${numericId}`;
  try {
    await setDoc(doc(db, 'users', uid, 'departments', String(numericId)), {
      ownerId: uid,
      numericId,
      name: cleanName,
      code: cleanCode,
      createdAt: serverTimestamp(),
      updatedAt: serverTimestamp(),
    });
  } catch (err) {
    handleFirestoreError(err, OperationType.CREATE, path);
  }
  const created: Department = {
    id: numericId,
    name: cleanName,
    code: cleanCode,
    created_at: new Date().toISOString(),
  };
  cache.departments = [...existingList, created].sort((a, b) => a.name.localeCompare(b.name));
  return created;
}

async function findFacultyDocId(uid: string, facultyId: string): Promise<string> {
  const candidateId = toSafeDocId('fac', facultyId);
  const directRef = doc(db, 'users', uid, 'faculty', candidateId);
  try {
    const snap = await getDoc(directRef);
    if (snap.exists() && snap.data()?.facultyId === facultyId) {
      return candidateId;
    }
    const rows = await listUserCollection(uid, 'faculty');
    const found = rows.find((r) => String(r.data.facultyId).toLowerCase() === facultyId.toLowerCase());
    if (!found) {
      throw new ApiError(`Faculty '${facultyId}' not found.`, 404, {});
    }
    return found.id;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    handleFirestoreError(err, OperationType.GET, `users/${uid}/faculty/${candidateId}`);
  }
}

export const api = {
  // Departments
  listDepartments: () => getDepartmentsFresh(),

  createDepartment: (name: string, code = '') => upsertDepartmentInternal(name, code),

  deleteDepartment: async (id: number) => {
    const uid = requireUid();
    const path = `users/${uid}/departments/${id}`;
    try {
      await deleteDoc(doc(db, 'users', uid, 'departments', String(id)));
    } catch (err) {
      handleFirestoreError(err, OperationType.DELETE, path);
    }
    if (cache.departments) {
      cache.departments = cache.departments.filter((d) => d.id !== id);
    }
    return { deleted: true };
  },

  // Rooms & Labs
  listRooms: () => getRoomsFresh(),

  createRoom: async (payload: Partial<Room>) => {
    const uid = requireUid();
    const name = (payload.name || '').trim().slice(0, 120);
    if (!name) throw new ApiError('Room or laboratory name is required.', 400, {});
    const roomType = (payload.room_type || 'Classroom') as Room['room_type'];
    if (roomType !== 'Classroom' && roomType !== 'Laboratory') {
      throw new ApiError('Room type must be Classroom or Laboratory.', 400, {});
    }
    const department = (payload.department || 'General').trim().slice(0, 120) || 'General';
    const capacity = Math.min(2000, Math.max(1, Number(payload.capacity || 60)));

    const existingList = await getRoomsFresh();
    if (existingList.some((r) => r.name.toLowerCase() === name.toLowerCase())) {
      throw new ApiError(`Room or laboratory '${name}' already exists.`, 400, {});
    }

    const numericId = nextNumericId(existingList.map((r) => r.id));
    const path = `users/${uid}/rooms/${numericId}`;
    try {
      await setDoc(doc(db, 'users', uid, 'rooms', String(numericId)), {
        ownerId: uid,
        numericId,
        name,
        roomType,
        department,
        capacity,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.CREATE, path);
    }
    const created: Room = {
      id: numericId,
      name,
      room_type: roomType,
      department,
      capacity,
      created_at: new Date().toISOString(),
    };
    cache.rooms = [...existingList, created].sort(
      (a, b) => a.room_type.localeCompare(b.room_type) || a.name.localeCompare(b.name)
    );
    return created;
  },

  updateRoom: async (id: number, payload: Partial<Room>) => {
    const uid = requireUid();
    const { rooms, setups } = await ensureCatalogLoaded();
    const existing = rooms.find((r) => r.id === id);
    if (!existing) throw new ApiError('Room not found.', 404, {});

    const name = (payload.name ?? existing.name).trim().slice(0, 120);
    const roomType = (payload.room_type || existing.room_type) as Room['room_type'];
    const department = (payload.department ?? existing.department).trim().slice(0, 120) || 'General';
    const capacity = Math.min(2000, Math.max(1, Number(payload.capacity || existing.capacity)));

    if (rooms.some((r) => r.id !== id && r.name.toLowerCase() === name.toLowerCase())) {
      throw new ApiError(`Another room named '${name}' already exists.`, 400, {});
    }

    const path = `users/${uid}/rooms/${id}`;
    try {
      await updateDoc(doc(db, 'users', uid, 'rooms', String(id)), {
        name,
        roomType,
        department,
        capacity,
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.UPDATE, path);
    }

    // Keep room_name synced in active setups
    for (const s of setups) {
      const hasRoom = s.assignments.some((a) => a.room_id === id) || s.entries.some((e) => e.room_id === id);
      if (hasRoom) {
        const nextAssignments = s.assignments.map((a) =>
          a.room_id === id ? { ...a, room_name: name } : a
        );
        const nextEntries = s.entries.map((e) => (e.room_id === id ? { ...e, room_name: name } : e));
        await updateDoc(doc(db, 'users', uid, 'setups', s.id), {
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(nextEntries),
          updatedAt: serverTimestamp(),
        }).catch((err) => handleFirestoreError(err, OperationType.UPDATE, `users/${uid}/setups/${s.id}`));
        s.assignments = nextAssignments;
        s.entries = nextEntries;
      }
    }

    const updated: Room = { ...existing, name, room_type: roomType, department, capacity };
    cache.rooms = rooms.map((r) => (r.id === id ? updated : r));
    return updated;
  },

  deleteRoom: async (id: number, force = false) => {
    const uid = requireUid();
    const { rooms, setups, finalized } = await ensureCatalogLoaded();
    const existing = rooms.find((r) => r.id === id);
    if (!existing) throw new ApiError('Room not found.', 404, {});

    const inFinal = finalized
      .filter((f) => f.entries.some((e) => e.room_id === id))
      .map((f) => `${f.department} (${f.id.slice(0, 8)})`);
    if (inFinal.length > 0) {
      throw new ApiError(
        `Cannot delete '${existing.name}': it is referenced in finalized timetable(s) (${inFinal.join(', ')}).`,
        400,
        {}
      );
    }

    const refs = setups.reduce(
      (sum, s) => sum + s.assignments.filter((a) => a.room_id === id).length,
      0
    );
    if (refs > 0 && !force) {
      throw new ApiError(
        `'${existing.name}' is used in ${refs} timetable assignment(s). Confirm deletion to clear room references in draft setups.`,
        409,
        { requires_confirmation: true, usage_count: refs }
      );
    }

    for (const s of setups) {
      const touched = s.assignments.some((a) => a.room_id === id) || s.entries.some((e) => e.room_id === id);
      if (touched) {
        const nextAssignments = s.assignments.map((a) =>
          a.room_id === id ? { ...a, room_id: null, room_name: '' } : a
        );
        const nextEntries = s.entries.map((e) =>
          e.room_id === id ? { ...e, room_id: null, room_name: '' } : e
        );
        await updateDoc(doc(db, 'users', uid, 'setups', s.id), {
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(nextEntries),
          updatedAt: serverTimestamp(),
        }).catch((err) => handleFirestoreError(err, OperationType.UPDATE, `users/${uid}/setups/${s.id}`));
        s.assignments = nextAssignments;
        s.entries = nextEntries;
      }
    }

    try {
      await deleteDoc(doc(db, 'users', uid, 'rooms', String(id)));
    } catch (err) {
      handleFirestoreError(err, OperationType.DELETE, `users/${uid}/rooms/${id}`);
    }
    cache.rooms = rooms.filter((r) => r.id !== id);
    return { deleted: true, id };
  },

  // Faculty
  listFaculty: async (search = '') => {
    const list = await getFacultyFresh();
    const q = search.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (f) =>
        f.faculty_id.toLowerCase().includes(q) ||
        f.name.toLowerCase().includes(q) ||
        f.department.toLowerCase().includes(q)
    );
  },

  createFaculty: async (payload: Partial<Faculty> & { confirm_duplicate?: boolean }) => {
    const uid = requireUid();
    const name = (payload.name || '').trim().slice(0, 120);
    const department = (payload.department || '').trim().slice(0, 120);
    let facultyId = (payload.faculty_id || '').trim().slice(0, 64);
    const confirmDuplicate = Boolean(payload.confirm_duplicate);

    if (!name) throw new ApiError('Faculty name is required.', 400, {});
    if (!department) throw new ApiError('Faculty department is required.', 400, {});
    if (!facultyId) {
      facultyId = `FAC-${randomHexId(6).toUpperCase()}`;
    }

    const existingList = await getFacultyFresh();
    if (existingList.some((f) => f.faculty_id.toLowerCase() === facultyId.toLowerCase())) {
      throw new ApiError(`Duplicate Faculty ID '${facultyId}'. Faculty IDs must be unique.`, 400, {});
    }

    if (!confirmDuplicate) {
      const sameName = existingList.filter(
        (f) => f.name.toLowerCase() === name.toLowerCase() && f.department.toLowerCase() === department.toLowerCase()
      );
      if (sameName.length > 0) {
        const ids = sameName.map((s) => s.faculty_id).join(', ');
        const msg = `A faculty member named '${name}' already exists in '${department}' (ID: ${ids}). Confirm if this is a different person.`;
        throw new ApiError(msg, 409, {
          duplicate_warning: true,
          message: msg,
          existing: sameName,
        });
      }
    }

    const availableDays = (payload.available_days ?? [...DEFAULT_WORKING_DAYS]).slice(0, 7);
    const availablePeriods = (payload.available_periods ?? [0, 1, 2, 3, 4, 5]).map(Number).slice(0, 6);
    const unavailableSlots = (payload.unavailable_slots || []).slice(0, 42);
    const subjectsCanTeach = (payload.subjects_can_teach || []).map(String).slice(0, 100);
    const preferences = (payload.preferences || '').trim().slice(0, 500);

    const docId = toSafeDocId('fac', facultyId);
    const path = `users/${uid}/faculty/${docId}`;
    try {
      await setDoc(doc(db, 'users', uid, 'faculty', docId), {
        ownerId: uid,
        facultyId,
        name,
        department,
        subjectsCanTeach,
        availableDays,
        availablePeriods,
        unavailableSlots,
        preferences,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.CREATE, path);
    }

    await upsertDepartmentInternal(department);
    const now = new Date().toISOString();
    const created: Faculty = {
      faculty_id: facultyId,
      name,
      department,
      subjects_can_teach: subjectsCanTeach,
      available_days: availableDays,
      available_periods: availablePeriods,
      unavailable_slots: unavailableSlots,
      preferences,
      created_at: now,
      updated_at: now,
    };
    cache.faculty = [...existingList, created].sort((a, b) => a.name.localeCompare(b.name));
    return created;
  },

  updateFaculty: async (facultyId: string, payload: Partial<Faculty>) => {
    const uid = requireUid();
    const { faculty, setups } = await ensureCatalogLoaded();
    const cur = faculty.find((f) => f.faculty_id === facultyId);
    if (!cur) throw new ApiError(`Faculty '${facultyId}' not found.`, 404, {});

    const name = (payload.name !== undefined ? payload.name : cur.name).trim().slice(0, 120);
    const department = (payload.department !== undefined ? payload.department : cur.department).trim().slice(0, 120);
    if (!name || !department) {
      throw new ApiError('Faculty name and department are required.', 400, {});
    }

    const subjectsCanTeach = (payload.subjects_can_teach ?? cur.subjects_can_teach).map(String).slice(0, 100);
    const availableDays = (payload.available_days ?? cur.available_days).slice(0, 7);
    const availablePeriods = (payload.available_periods ?? cur.available_periods).map(Number).slice(0, 6);
    const unavailableSlots = (payload.unavailable_slots ?? cur.unavailable_slots).slice(0, 42);
    const preferences = (payload.preferences !== undefined ? payload.preferences : cur.preferences).trim().slice(0, 500);

    const docId = await findFacultyDocId(uid, facultyId);
    const path = `users/${uid}/faculty/${docId}`;
    try {
      await updateDoc(doc(db, 'users', uid, 'faculty', docId), {
        name,
        department,
        subjectsCanTeach,
        availableDays,
        availablePeriods,
        unavailableSlots,
        preferences,
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.UPDATE, path);
    }

    for (const s of setups) {
      const touched =
        s.assignments.some((a) => a.faculty_id === facultyId) ||
        s.entries.some((e) => e.faculty_id === facultyId);
      if (touched) {
        const nextAssignments = s.assignments.map((a) =>
          a.faculty_id === facultyId ? { ...a, faculty_name: name } : a
        );
        const nextEntries = s.entries.map((e) =>
          e.faculty_id === facultyId ? { ...e, faculty_name: name } : e
        );
        await updateDoc(doc(db, 'users', uid, 'setups', s.id), {
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(nextEntries),
          updatedAt: serverTimestamp(),
        }).catch((err) => handleFirestoreError(err, OperationType.UPDATE, `users/${uid}/setups/${s.id}`));
        s.assignments = nextAssignments;
        s.entries = nextEntries;
      }
    }

    await upsertDepartmentInternal(department);
    const updated: Faculty = {
      ...cur,
      name,
      department,
      subjects_can_teach: subjectsCanTeach,
      available_days: availableDays,
      available_periods: availablePeriods,
      unavailable_slots: unavailableSlots,
      preferences,
      updated_at: new Date().toISOString(),
    };
    cache.faculty = faculty.map((f) => (f.faculty_id === facultyId ? updated : f));
    return updated;
  },

  deleteFaculty: async (facultyId: string, force = false) => {
    const uid = requireUid();
    const { faculty, setups, finalized } = await ensureCatalogLoaded();
    const existing = faculty.find((f) => f.faculty_id === facultyId);
    if (!existing) throw new ApiError(`Faculty '${facultyId}' not found.`, 404, {});

    const usedInFinal = finalized
      .filter((r) => r.entries.some((e) => e.faculty_id === facultyId))
      .map((r) => `${r.department} (${r.id.slice(0, 8)})`);
    if (usedInFinal.length > 0) {
      throw new ApiError(
        `Cannot delete faculty '${existing.name}' (${facultyId}): assigned in confirmed final timetable(s): ${usedInFinal.join(', ')}.`,
        400,
        {}
      );
    }

    const draftRefs = setups.reduce(
      (sum, s) => sum + s.assignments.filter((a) => a.faculty_id === facultyId).length,
      0
    );
    const entryRefs = setups.reduce(
      (sum, s) => sum + s.entries.filter((e) => e.faculty_id === facultyId).length,
      0
    );
    if ((draftRefs > 0 || entryRefs > 0) && !force) {
      const msg =
        `Faculty '${existing.name}' (${facultyId}) is currently assigned in ${draftRefs} active setup assignment(s). ` +
        'Deleting this faculty will also remove those active assignments and mark affected sample timetables outdated.';
      throw new ApiError(msg, 409, { requires_confirmation: true, usage_count: draftRefs, message: msg });
    }

    for (const s of setups) {
      const hadRef =
        s.assignments.some((a) => a.faculty_id === facultyId) ||
        s.entries.some((e) => e.faculty_id === facultyId);
      if (hadRef) {
        const nextAssignments = s.assignments.filter((a) => a.faculty_id !== facultyId);
        const nextEntries = s.entries.filter((e) => e.faculty_id !== facultyId);
        await updateDoc(doc(db, 'users', uid, 'setups', s.id), {
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(nextEntries),
          sampleOutdated: true,
          status: 'outdated',
          updatedAt: serverTimestamp(),
        }).catch((err) => handleFirestoreError(err, OperationType.UPDATE, `users/${uid}/setups/${s.id}`));
        s.assignments = nextAssignments;
        s.entries = nextEntries;
        s.sample_outdated = true;
        s.status = 'outdated';
      }
    }

    const docId = await findFacultyDocId(uid, facultyId);
    try {
      await deleteDoc(doc(db, 'users', uid, 'faculty', docId));
    } catch (err) {
      handleFirestoreError(err, OperationType.DELETE, `users/${uid}/faculty/${docId}`);
    }
    cache.faculty = faculty.filter((f) => f.faculty_id !== facultyId);
    return { deleted: true, faculty_id: facultyId };
  },

  // Subjects
  listSubjects: async (search = '', department = '') => {
    const list = await getSubjectsFresh();
    const q = search.trim().toLowerCase();
    const dept = department.trim().toLowerCase();
    return list.filter((s) => {
      if (dept && s.department.toLowerCase() !== dept) return false;
      if (!q) return true;
      return (
        s.code.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q) ||
        s.department.toLowerCase().includes(q)
      );
    });
  },

  createSubject: async (payload: Partial<Subject>) => {
    const uid = requireUid();
    const code = (payload.code || '').trim().toUpperCase().slice(0, 32);
    const name = (payload.name || '').trim().slice(0, 160);
    const department = (payload.department || '').trim().slice(0, 120);
    const semester = Math.min(16, Math.max(1, Number(payload.semester || 1)));
    const subjectType = (payload.subject_type || 'Theory') as Subject['subject_type'];
    const weeklyHours = Number(payload.default_weekly_hours || (subjectType === 'Lab' ? 2 : 3));
    const labDuration = Math.min(
      6,
      Math.max(1, Number(payload.default_lab_duration || (subjectType === 'Lab' || subjectType === 'Practical' ? 2 : 1)))
    );
    const defaultRoomType = (payload.default_room_type ||
      (subjectType === 'Lab' || subjectType === 'Practical' ? 'Laboratory' : 'Classroom')) as Subject['default_room_type'];
    const preferences = (payload.preferences || '').trim().slice(0, 500);

    if (!name || !department) throw new ApiError('Subject name and department are required.', 400, {});
    if (weeklyHours < 1 || weeklyHours > 20) {
      throw new ApiError('Weekly hours must be between 1 and 20.', 400, {});
    }

    const existingList = await getSubjectsFresh();
    if (
      code &&
      existingList.some(
        (s) => s.code.toLowerCase() === code.toLowerCase() && s.department.toLowerCase() === department.toLowerCase()
      )
    ) {
      throw new ApiError(`Subject code '${code}' already exists in department '${department}'.`, 400, {});
    }

    const numericId = nextNumericId(existingList.map((s) => s.id));
    const path = `users/${uid}/subjects/${numericId}`;
    try {
      await setDoc(doc(db, 'users', uid, 'subjects', String(numericId)), {
        ownerId: uid,
        numericId,
        code,
        name,
        department,
        semester,
        subjectType,
        defaultWeeklyHours: weeklyHours,
        defaultLabDuration: labDuration,
        defaultRoomType,
        preferences,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.CREATE, path);
    }

    await upsertDepartmentInternal(department);
    const now = new Date().toISOString();
    const created: Subject = {
      id: numericId,
      code,
      name,
      department,
      semester,
      subject_type: subjectType,
      default_weekly_hours: weeklyHours,
      default_lab_duration: labDuration,
      default_room_type: defaultRoomType,
      preferences,
      created_at: now,
      updated_at: now,
    };
    cache.subjects = [...existingList, created].sort(
      (a, b) => a.semester - b.semester || a.code.localeCompare(b.code)
    );
    return created;
  },

  updateSubject: async (id: number, payload: Partial<Subject>) => {
    const uid = requireUid();
    const { subjects, setups } = await ensureCatalogLoaded();
    const existing = subjects.find((s) => s.id === id);
    if (!existing) throw new ApiError('Subject not found.', 404, {});

    const code = (payload.code !== undefined ? payload.code : existing.code).trim().toUpperCase().slice(0, 32);
    const name = (payload.name !== undefined ? payload.name : existing.name).trim().slice(0, 160);
    const department = (payload.department !== undefined ? payload.department : existing.department).trim().slice(0, 120);
    const semester = Math.min(16, Math.max(1, Number(payload.semester ?? existing.semester)));
    const subjectType = (payload.subject_type || existing.subject_type) as Subject['subject_type'];
    const weeklyHours = Math.min(20, Math.max(1, Number(payload.default_weekly_hours || existing.default_weekly_hours)));
    const labDuration = Math.min(6, Math.max(1, Number(payload.default_lab_duration || existing.default_lab_duration)));
    const defaultRoomType = (payload.default_room_type || existing.default_room_type) as Subject['default_room_type'];
    const preferences = (payload.preferences !== undefined ? payload.preferences : existing.preferences).trim().slice(0, 500);

    if (!name || !department) throw new ApiError('Subject name and department are required.', 400, {});
    if (
      code &&
      subjects.some(
        (s) =>
          s.id !== id &&
          s.code.toLowerCase() === code.toLowerCase() &&
          s.department.toLowerCase() === department.toLowerCase()
      )
    ) {
      throw new ApiError(`Another subject with code '${code}' already exists in '${department}'.`, 400, {});
    }

    const path = `users/${uid}/subjects/${id}`;
    try {
      await updateDoc(doc(db, 'users', uid, 'subjects', String(id)), {
        code,
        name,
        department,
        semester,
        subjectType,
        defaultWeeklyHours: weeklyHours,
        defaultLabDuration: labDuration,
        defaultRoomType,
        preferences,
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.UPDATE, path);
    }

    for (const s of setups) {
      const touched =
        s.assignments.some((a) => a.subject_id === id) || s.entries.some((e) => e.subject_id === id);
      if (touched) {
        const nextAssignments = s.assignments.map((a) =>
          a.subject_id === id ? { ...a, subject_code: code, subject_name: name, subject_type: subjectType } : a
        );
        const nextEntries = s.entries.map((e) =>
          e.subject_id === id ? { ...e, subject_code: code, subject_name: name, subject_type: subjectType } : e
        );
        await updateDoc(doc(db, 'users', uid, 'setups', s.id), {
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(nextEntries),
          updatedAt: serverTimestamp(),
        }).catch((err) => handleFirestoreError(err, OperationType.UPDATE, `users/${uid}/setups/${s.id}`));
        s.assignments = nextAssignments;
        s.entries = nextEntries;
      }
    }

    await upsertDepartmentInternal(department);
    const updated: Subject = {
      ...existing,
      code,
      name,
      department,
      semester,
      subject_type: subjectType,
      default_weekly_hours: weeklyHours,
      default_lab_duration: labDuration,
      default_room_type: defaultRoomType,
      preferences,
      updated_at: new Date().toISOString(),
    };
    cache.subjects = subjects.map((s) => (s.id === id ? updated : s));
    return updated;
  },

  deleteSubject: async (id: number, force = false) => {
    const uid = requireUid();
    const { subjects, setups, finalized } = await ensureCatalogLoaded();
    const existing = subjects.find((s) => s.id === id);
    if (!existing) throw new ApiError('Subject not found.', 404, {});

    const usedInFinal = finalized
      .filter((r) => r.entries.some((e) => e.subject_id === id))
      .map((r) => `${r.department} (${r.id.slice(0, 8)})`);
    if (usedInFinal.length > 0) {
      const subjDisp = existing.code ? `${existing.code} - ${existing.name}` : existing.name;
      throw new ApiError(
        `Cannot delete subject '${subjDisp}': used in confirmed final timetable(s): ${usedInFinal.join(', ')}.`,
        400,
        {}
      );
    }

    const draftRefs = setups.reduce(
      (sum, s) => sum + s.assignments.filter((a) => a.subject_id === id).length,
      0
    );
    if (draftRefs > 0 && !force) {
      const msg =
        `Subject '${existing.code} - ${existing.name}' is used in ${draftRefs} active timetable assignment(s). ` +
        'Confirm deletion to remove it from active setups.';
      throw new ApiError(msg, 409, { requires_confirmation: true, usage_count: draftRefs, message: msg });
    }

    for (const s of setups) {
      const hadRef = s.assignments.some((a) => a.subject_id === id) || s.entries.some((e) => e.subject_id === id);
      if (hadRef) {
        const nextAssignments = s.assignments.filter((a) => a.subject_id !== id);
        const nextEntries = s.entries.filter((e) => e.subject_id !== id);
        await updateDoc(doc(db, 'users', uid, 'setups', s.id), {
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(nextEntries),
          sampleOutdated: true,
          status: 'outdated',
          updatedAt: serverTimestamp(),
        }).catch((err) => handleFirestoreError(err, OperationType.UPDATE, `users/${uid}/setups/${s.id}`));
        s.assignments = nextAssignments;
        s.entries = nextEntries;
        s.sample_outdated = true;
        s.status = 'outdated';
      }
    }

    try {
      await deleteDoc(doc(db, 'users', uid, 'subjects', String(id)));
    } catch (err) {
      handleFirestoreError(err, OperationType.DELETE, `users/${uid}/subjects/${id}`);
    }
    cache.subjects = subjects.filter((s) => s.id !== id);
    return { deleted: true, id };
  },

  // Setups & Progress
  listSetups: () => getSetupsFresh(),

  getLatestSetup: async () => {
    const setups = await getSetupsFresh();
    return setups[0] || null;
  },

  getSetup: async (id: string) => {
    const uid = requireUid();
    const path = `users/${uid}/setups/${id}`;
    try {
      const snap = await getDoc(doc(db, 'users', uid, 'setups', id));
      if (!snap.exists()) throw new ApiError('Setup not found.', 404, {});
      return docToSetup(snap.id, snap.data() as Record<string, any>);
    } catch (err) {
      if (err instanceof ApiError) throw err;
      handleFirestoreError(err, OperationType.GET, path);
    }
  },

  saveProgress: async (payload: Partial<TimetableSetup> & { mark_outdated?: boolean }) => {
    const uid = requireUid();
    const { faculty, subjects, rooms, setups } = await ensureCatalogLoaded();
    const setupId = payload.id || randomHexId(24);
    const existing = setups.find((s) => s.id === setupId) || null;

    const collegeName = (payload.college_name !== undefined ? payload.college_name : existing?.college_name || '')
      .trim()
      .slice(0, 180);
    const incomingDepts = payload.departments !== undefined
      ? payload.departments
      : existing?.departments;
    const rawDeptList = Array.isArray(incomingDepts) && incomingDepts.length > 0
      ? incomingDepts
      : ((payload.department !== undefined ? payload.department : existing?.department || '')
          .split(',')
          .map((d) => d.trim())
          .filter(Boolean));
    const departments = Array.from(new Set(rawDeptList.map((d) => String(d).trim().slice(0, 120)).filter(Boolean))).slice(0, 30);
    const department = (
      departments.length > 0
        ? departments.join(', ')
        : (payload.department !== undefined ? payload.department : existing?.department || '')
    )
      .trim()
      .slice(0, 120);
    const semesterGroup = (payload.semester_group || existing?.semester_group || 'odd') as TimetableSetup['semester_group'];
    const semesters = (payload.semesters !== undefined ? payload.semesters : existing?.semesters || [])
      .map(Number)
      .slice(0, 16);
    const sectionsRaw = (payload.sections !== undefined ? payload.sections : existing?.sections || {}) as Record<string, string[]>;
    const sections: Record<string, string[]> = {};
    for (const [k, v] of Object.entries(sectionsRaw).slice(0, 16)) {
      sections[String(k)] = Array.isArray(v) ? v.map(String).filter(Boolean) : [];
    }
    const sectionsByDeptRaw = (
      payload.sections_by_dept !== undefined
        ? payload.sections_by_dept
        : (existing?.sections_by_dept || {})
    ) as Record<string, Record<string, string[]>>;
    const sectionsByDept: Record<string, Record<string, string[]>> = {};
    for (const [dKey, semMap] of Object.entries(sectionsByDeptRaw).slice(0, 30)) {
      if (semMap && typeof semMap === 'object') {
        const cleanSemMap: Record<string, string[]> = {};
        for (const [sKey, list] of Object.entries(semMap).slice(0, 16)) {
          cleanSemMap[String(sKey)] = Array.isArray(list) ? list.map(String).filter(Boolean) : [];
        }
        sectionsByDept[String(dKey)] = cleanSemMap;
      }
    }
    const workingDays = (payload.working_days !== undefined ? payload.working_days : existing?.working_days || [...DEFAULT_WORKING_DAYS])
      .map(String)
      .slice(0, 7);
    const saturdayEnabled = payload.saturday_enabled !== undefined ? Boolean(payload.saturday_enabled) : Boolean(existing?.saturday_enabled);
    const saturdayPeriods = (payload.saturday_periods !== undefined ? payload.saturday_periods : existing?.saturday_periods || [0, 1, 2, 3])
      .map(Number)
      .slice(0, 6);
    const preferRelaxation = payload.prefer_relaxation !== undefined ? Boolean(payload.prefer_relaxation) : (existing?.prefer_relaxation ?? true);
    const currentStep = Math.min(15, Math.max(1, Number(payload.current_step ?? existing?.current_step ?? 1)));

    for (const dName of departments) {
      await upsertDepartmentInternal(dName);
    }

    const subjMap = new Map(subjects.map((s) => [s.id, s]));
    const facMap = new Map(faculty.map((f) => [f.faculty_id, f]));
    const roomMap = new Map(rooms.map((r) => [r.id, r]));

    const nextAssignments: SubjectAssignment[] =
      payload.assignments !== undefined
        ? payload.assignments.slice(0, 500).map((a) => {
            const norm = normalizeAssignment(a, setupId);
            const subj = subjMap.get(norm.subject_id);
            const fac = facMap.get(norm.faculty_id);
            const room = norm.room_id ? roomMap.get(norm.room_id) : undefined;
            return {
              ...norm,
              department: norm.department || departments[0] || department,
              subject_code: subj ? subj.code : norm.subject_code,
              subject_name: subj ? subj.name : norm.subject_name,
              subject_type: (a.subject_type || (subj ? subj.subject_type : norm.subject_type)) as SubjectAssignment['subject_type'],
              faculty_name: fac ? fac.name : norm.faculty_name,
              room_name: room ? room.name : norm.room_name,
            };
          })
        : existing?.assignments || [];

    let markOutdated = Boolean(payload.mark_outdated);
    let status = (payload.status || existing?.status || 'draft') as TimetableSetup['status'];
    let sampleOutdated = Boolean(existing?.sample_outdated);
    const hasManualEdits = Boolean(existing?.has_manual_edits);

    if (existing && !markOutdated && existing.entries.length > 0) {
      const normKey = (list: SubjectAssignment[]) =>
        JSON.stringify(
          [...list]
            .map((a) => [
              a.department || '',
              a.semester,
              a.section,
              a.subject_id,
              a.weekly_hours,
              a.faculty_id,
              a.room_id ?? null,
              a.lab_duration,
              a.merge_group_id || '',
            ])
            .sort(
              (x, y) =>
                String(x[0]).localeCompare(String(y[0])) ||
                Number(x[1]) - Number(y[1]) ||
                String(x[2]).localeCompare(String(y[2])) ||
                Number(x[3]) - Number(y[3])
            )
        );
      const assignmentsChanged =
        payload.assignments !== undefined && normKey(existing.assignments) !== normKey(nextAssignments);
      const inputsChanged =
        department !== existing.department ||
        JSON.stringify(departments) !== JSON.stringify(existing.departments || (existing.department ? [existing.department] : [])) ||
        JSON.stringify([...semesters].sort((a, b) => a - b)) !== JSON.stringify([...existing.semesters].sort((a, b) => a - b)) ||
        JSON.stringify(sections) !== JSON.stringify(existing.sections) ||
        JSON.stringify(sectionsByDept) !== JSON.stringify(existing.sections_by_dept || {}) ||
        JSON.stringify(workingDays) !== JSON.stringify(existing.working_days) ||
        saturdayEnabled !== existing.saturday_enabled ||
        JSON.stringify([...saturdayPeriods].sort((a, b) => a - b)) !== JSON.stringify([...existing.saturday_periods].sort((a, b) => a - b)) ||
        assignmentsChanged;
      if (inputsChanged) markOutdated = true;
    }

    if (markOutdated) {
      sampleOutdated = true;
      if (status === 'sample_generated' || status === 'finalized') {
        status = 'outdated';
      }
    }

    const docRef = doc(db, 'users', uid, 'setups', setupId);
    const path = `users/${uid}/setups/${setupId}`;
    const existingEntries = existing?.entries || [];

    try {
      if (existing) {
        await updateDoc(docRef, {
          collegeName,
          department,
          departments,
          semesterGroup,
          semesters,
          sections: sanitizeValue(sections),
          sectionsByDept: sanitizeValue(sectionsByDept),
          workingDays,
          saturdayEnabled,
          saturdayPeriods,
          preferRelaxation,
          currentStep,
          status,
          sampleOutdated,
          hasManualEdits,
          assignments: sanitizeValue(nextAssignments),
          entries: sanitizeValue(existingEntries),
          manualEdits: [],
          updatedAt: serverTimestamp(),
        });
      } else {
        await setDoc(docRef, {
          ownerId: uid,
          collegeName,
          department,
          departments,
          semesterGroup,
          semesters,
          sections: sanitizeValue(sections),
          sectionsByDept: sanitizeValue(sectionsByDept),
          workingDays,
          saturdayEnabled,
          saturdayPeriods,
          preferRelaxation,
          currentStep,
          status,
          sampleOutdated: false,
          hasManualEdits: false,
          assignments: sanitizeValue(nextAssignments),
          entries: [],
          manualEdits: [],
          createdAt: serverTimestamp(),
          updatedAt: serverTimestamp(),
        });
      }
    } catch (err) {
      handleFirestoreError(err, existing ? OperationType.UPDATE : OperationType.CREATE, path);
    }

    const now = new Date().toISOString();
    const saved: TimetableSetup = {
      id: setupId,
      college_name: collegeName,
      department,
      departments,
      semester_group: semesterGroup,
      semesters,
      sections,
      sections_by_dept: sectionsByDept,
      working_days: workingDays,
      saturday_enabled: saturdayEnabled,
      saturday_periods: saturdayPeriods,
      prefer_relaxation: preferRelaxation,
      current_step: currentStep,
      status,
      sample_outdated: sampleOutdated,
      has_manual_edits: hasManualEdits,
      assignments: nextAssignments,
      entries: existingEntries,
      created_at: existing?.created_at || now,
      updated_at: now,
    };
    cache.setups = [saved, ...setups.filter((s) => s.id !== setupId)];
    return saved;
  },

  validateInputs: async (setupId: string) => {
    const { faculty, subjects, rooms, setups } = await ensureCatalogLoaded();
    const setup = setups.find((s) => s.id === setupId) || (await api.getSetup(setupId));
    return computeRequest<ValidationResult>('/api/compute/validate-inputs', {
      setup,
      faculty,
      subjects,
      rooms,
    });
  },

  generateSample: async (setupId: string) => {
    const uid = requireUid();
    const { faculty, subjects, rooms, setups } = await ensureCatalogLoaded();
    const setup = setups.find((s) => s.id === setupId) || (await api.getSetup(setupId));
    const res = await computeRequest<{
      success: boolean;
      message: string;
      entries: TimetableEntry[];
      validation: ValidationResult;
      signature?: any[];
    }>('/api/compute/generate', { setup, faculty, subjects, rooms });

    if (res.signature) {
      cache.seenSignatures[setupId] = [res.signature];
    }

    const entries = (res.entries || []).map((e) => normalizeEntry(e)).slice(0, 1500);
    const path = `users/${uid}/setups/${setupId}`;
    try {
      await updateDoc(doc(db, 'users', uid, 'setups', setupId), {
        status: 'sample_generated',
        sampleOutdated: false,
        hasManualEdits: false,
        entries: sanitizeValue(entries),
        manualEdits: [],
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.UPDATE, path);
    }

    const updatedSetup: TimetableSetup = {
      ...setup,
      status: 'sample_generated',
      sample_outdated: false,
      has_manual_edits: false,
      entries,
      updated_at: new Date().toISOString(),
    };
    cache.setups = [updatedSetup, ...setups.filter((s) => s.id !== setupId)];
    return {
      success: true,
      message: res.message,
      setup: updatedSetup,
      validation: res.validation,
    };
  },

  validateTimetable: async (setupId: string) => {
    const { faculty, subjects, rooms, setups } = await ensureCatalogLoaded();
    const setup = setups.find((s) => s.id === setupId) || (await api.getSetup(setupId));
    return computeRequest<ValidationResult>('/api/compute/validate-timetable', {
      setup,
      entries: setup.entries,
      faculty,
      subjects,
      rooms,
    });
  },

  editEntry: async (
    setupId: string,
    payload: {
      department?: string;
      semester: number;
      section: string;
      old_day: string;
      old_period_index: number;
      new_day: string;
      new_period_index: number;
      new_faculty_id?: string;
      new_room_id?: number | null;
    }
  ) => {
    const uid = requireUid();
    const { faculty, subjects, rooms, setups } = await ensureCatalogLoaded();
    const setup = setups.find((s) => s.id === setupId) || (await api.getSetup(setupId));
    const res = await computeRequest<{
      saved: boolean;
      valid: boolean;
      entries: TimetableEntry[];
      validation: ValidationResult;
      message: string;
    }>('/api/compute/edit-entry', {
      setup,
      faculty,
      subjects,
      rooms,
      edit: payload,
    });

    const entries = (res.entries || []).map((e) => normalizeEntry(e)).slice(0, 1500);
    const hasManual = entries.some((e) => e.is_manual_edit);
    const nowIso = new Date().toISOString();
    const manualEdits = entries
      .filter((e) => e.is_manual_edit)
      .slice(0, 500)
      .map((e) => ({
        setup_id: setupId,
        semester: e.semester,
        section: e.section,
        day: e.day,
        period_index: e.period_index,
        subject_id: e.subject_id,
        faculty_id: e.faculty_id,
        room_id: e.room_id,
        lab_session_id: e.lab_session_id,
        edited_at: nowIso,
      }));

    const path = `users/${uid}/setups/${setupId}`;
    try {
      await updateDoc(doc(db, 'users', uid, 'setups', setupId), {
        hasManualEdits: hasManual,
        entries: sanitizeValue(entries),
        manualEdits: sanitizeValue(manualEdits),
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.UPDATE, path);
    }

    const updatedSetup: TimetableSetup = {
      ...setup,
      has_manual_edits: hasManual,
      entries,
      updated_at: nowIso,
    };
    cache.setups = [updatedSetup, ...setups.filter((s) => s.id !== setupId)];
    return {
      saved: true,
      valid: true,
      setup: updatedSetup,
      validation: res.validation,
      message: res.message,
    };
  },

  regenerate: async (setupId: string, mode?: 'keep_manual' | 'discard_manual') => {
    const uid = requireUid();
    const { faculty, subjects, rooms, setups } = await ensureCatalogLoaded();
    const setup = setups.find((s) => s.id === setupId) || (await api.getSetup(setupId));
    const seen = cache.seenSignatures[setupId] || [];

    const res = await computeRequest<{
      regenerated: boolean;
      same_as_current: boolean;
      message: string;
      entries: TimetableEntry[];
      has_manual_edits?: boolean;
      clear_manual_edits?: boolean;
      validation: ValidationResult;
    }>('/api/compute/regenerate', {
      setup,
      faculty,
      subjects,
      rooms,
      mode,
      seen_signatures: seen,
    });

    if (!res.regenerated) {
      return {
        regenerated: false,
        same_as_current: true,
        message: res.message,
        setup,
        validation: res.validation,
      };
    }

    const entries = (res.entries || []).map((e) => normalizeEntry(e)).slice(0, 1500);
    const hasManual = Boolean(res.has_manual_edits);
    const path = `users/${uid}/setups/${setupId}`;
    try {
      await updateDoc(doc(db, 'users', uid, 'setups', setupId), {
        status: 'sample_generated',
        sampleOutdated: false,
        hasManualEdits: hasManual,
        entries: sanitizeValue(entries),
        manualEdits: [],
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.UPDATE, path);
    }

    const updatedSetup: TimetableSetup = {
      ...setup,
      status: 'sample_generated',
      sample_outdated: false,
      has_manual_edits: hasManual,
      entries,
      updated_at: new Date().toISOString(),
    };
    cache.setups = [updatedSetup, ...setups.filter((s) => s.id !== setupId)];
    return {
      regenerated: true,
      same_as_current: false,
      message: res.message,
      setup: updatedSetup,
      validation: res.validation,
    };
  },

  confirmFinal: async (setupId: string) => {
    const uid = requireUid();
    const { faculty, subjects, rooms, setups, finalized } = await ensureCatalogLoaded();
    const setup = setups.find((s) => s.id === setupId) || (await api.getSetup(setupId));

    const check = await computeRequest<{
      confirmed: boolean;
      message: string;
      validation: ValidationResult;
      workload: any[];
    }>('/api/compute/confirm-check', { setup, faculty, subjects, rooms });

    const finalId = randomHexId(24);
    const snapshot = sanitizeValue({
      ...setup,
      status: 'finalized',
      sample_outdated: false,
    });
    const entries = sanitizeValue(setup.entries).slice(0, 1500);
    const validation = sanitizeValue(check.validation);
    const workload = sanitizeValue(check.workload || []).slice(0, 300);
    const departmentName = (setup.department || 'General').slice(0, 120);

    const finalPath = `users/${uid}/finalized/${finalId}`;
    try {
      await setDoc(doc(db, 'users', uid, 'finalized', finalId), {
        ownerId: uid,
        setupId,
        collegeName: (setup.college_name || '').slice(0, 180),
        department: departmentName,
        setupSnapshot: snapshot,
        entries,
        validation,
        workload,
        confirmedAt: serverTimestamp(),
      });
      await updateDoc(doc(db, 'users', uid, 'setups', setupId), {
        status: 'finalized',
        sampleOutdated: false,
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      handleFirestoreError(err, OperationType.CREATE, finalPath);
    }

    const now = new Date().toISOString();
    const finalizedRec: FinalizedTimetable = {
      id: finalId,
      setup_id: setupId,
      college_name: setup.college_name || '',
      department: departmentName,
      setup_snapshot: snapshot as TimetableSetup,
      entries: setup.entries,
      validation: check.validation,
      workload: check.workload || [],
      confirmed_at: now,
    };
    const updatedSetup: TimetableSetup = {
      ...setup,
      status: 'finalized',
      sample_outdated: false,
      updated_at: now,
    };
    cache.setups = [updatedSetup, ...setups.filter((s) => s.id !== setupId)];
    cache.finalized = [finalizedRec, ...finalized];
    return {
      confirmed: true,
      message: check.message,
      finalized: finalizedRec,
    };
  },

  // Finalized
  listFinalized: () => getFinalizedFresh(),

  getFinalized: async (id: string) => {
    const uid = requireUid();
    const path = `users/${uid}/finalized/${id}`;
    try {
      const snap = await getDoc(doc(db, 'users', uid, 'finalized', id));
      if (!snap.exists()) throw new ApiError('Finalized timetable not found.', 404, {});
      return docToFinalized(snap.id, snap.data() as Record<string, any>);
    } catch (err) {
      if (err instanceof ApiError) throw err;
      handleFirestoreError(err, OperationType.GET, path);
    }
  },

  // Stateless Exports (PDF / Excel)
  exportSamplePdf: (setup: TimetableSetup, validation?: ValidationResult | null) =>
    downloadExport(
      '/api/compute/export/pdf',
      {
        setup,
        entries: setup.entries,
        workload: validation?.workload_report || [],
        is_sample: true,
      },
      `${setup.department || 'Timetable'}_SAMPLE_Timetable.pdf`
    ),

  exportSampleExcel: (setup: TimetableSetup, validation?: ValidationResult | null) =>
    downloadExport(
      '/api/compute/export/excel',
      {
        setup,
        entries: setup.entries,
        workload: validation?.workload_report || [],
        is_sample: true,
      },
      `${setup.department || 'Timetable'}_SAMPLE_Timetable.xlsx`
    ),

  exportFinalizedPdf: (finalRec: FinalizedTimetable) =>
    downloadExport(
      '/api/compute/export/pdf',
      {
        setup: finalRec.setup_snapshot,
        entries: finalRec.entries,
        workload: finalRec.workload || [],
        is_sample: false,
      },
      `${finalRec.department || 'Timetable'}_FINAL_Timetable.pdf`
    ),

  exportFinalizedExcel: (finalRec: FinalizedTimetable) =>
    downloadExport(
      '/api/compute/export/excel',
      {
        setup: finalRec.setup_snapshot,
        entries: finalRec.entries,
        workload: finalRec.workload || [],
        is_sample: false,
      },
      `${finalRec.department || 'Timetable'}_FINAL_Timetable.xlsx`
    ),
};
