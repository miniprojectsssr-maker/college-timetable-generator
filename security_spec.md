# Security Specification & Payload-First TDD (`firestore.rules`)

## 1. Data Invariants
1. **Strict Workspace Ownership:** Every timetable collection (`departments`, `rooms`, `faculty`, `subjects`, `setups`, `finalized`) lives under `/users/{userId}/...` and requires `request.auth != null`, `request.auth.token.email_verified == true`, `request.auth.uid == userId`, and `data.ownerId == request.auth.uid`.
2. **Immutable Ownership & Creation Timestamps:** `ownerId`, `createdAt`, `numericId`, `facultyId`, and `setupId` cannot change on update. `createdAt` (and `confirmedAt`) must equal `request.time` on creation; `updatedAt` must equal `request.time` on create/update.
3. **Strict Key Allowlisting:** All creates require exact `keys().hasAll(...)` and `keys().hasOnly(...)`; all updates enforce `isValid[Entity](incoming())` plus `incoming().diff(existing()).affectedKeys().hasOnly(...)`.
4. **Immutable Finalized Snapshots:** A `finalized` timetable record cannot be updated once created (`allow update: if false`), preserving confirmed audit integrity.
5. **Path & Payload Bounding:** Every path ID matches `^[a-zA-Z0-9_\\-]+$` with `.size() <= 128`, every string enforces `.size()` limits, and every list enforces `.size()` caps to prevent resource exhaustion / shadow writes.

## 2. "Dirty Dozen" Adversarial Payloads (Must Return `PERMISSION_DENIED`)
1. **Unauthenticated read/write:** `request.auth == null` reading `/users/u1/departments` or creating a setup.
2. **Unverified email write:** `request.auth.token.email_verified == false` writing to `/users/u1/faculty/FAC1`.
3. **Cross-user read/list scraping:** User `u2` reading or listing `/users/u1/setups`.
4. **Cross-user `ownerId` spoofing:** User `u1` creating `/users/u1/subjects/1` with `ownerId: "u2"`.
5. **Shadow field injection:** Creating a `Department` with an extra field `{ isAdmin: true }` alongside valid fields.
6. **Fake timestamp backdating:** Creating a `Room` with `createdAt` set to a client-chosen past timestamp instead of `request.time`.
7. **Immutable `createdAt` tampering on update:** Updating a `Setup` while modifying `createdAt` or `ownerId`.
8. **Invalid path ID poisoning:** Creating `/users/u1/setups/../../admin` or a 300-character document ID.
9. **Oversized string DoS:** Creating a `Subject` with a 5,000-character `name` or `preferences`.
10. **Invalid enum injection:** Creating a `Room` with `roomType: "Auditorium"` or `Setup` with `status: "hacked"`.
11. **Mutating finalized timetable snapshot:** Sending `update` on `/users/u1/finalized/fin1` to alter confirmed entries.
12. **PII / Profile cross-read:** User `u2` requesting `get` on `/users/u1` profile document containing `email`.
