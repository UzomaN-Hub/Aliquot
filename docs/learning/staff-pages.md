# Staff pages: how they're built

Stage 4's first slice (PAGES 27–28, FLOWS §2.5 and §11). Most of it reuses patterns you've seen in the console's Team pages. Three ideas are new.

## 1. Two modules that need each other
`auth` (sign-in) reads accounts from `staff`. Now `staff` (the Manager's pages) needs `auth` to end sessions, make invite links and cancel recovery codes. If each imported the other **at the top of the file**, Python could start loading one, jump into the other, and find the first only half-loaded: an `ImportError` that depends on load order.

So `staff/service.py` imports `auth` **inside** the functions that need it, with a comment saying why. The rule from decision 027 still holds: `staff` calls `auth`'s service, never its repository or tables, and import-linter checks that.

## 2. One data cache per signed-in person
The web app keeps fetched data in a **TanStack Query** cache, so the Staff list doesn't reload on every click. The lab app had never fetched data before, so it had no cache, and the first browser run of the Staff page crashed ("No QueryClient set"). The browser test caught it; the unit tests had their own cache and couldn't.

The cache now lives **inside the signed-in shell** (`components/patterns/app-shell.tsx`). Signing out unmounts the shell and the cache with it, so the next person at a shared lab computer never sees the last person's data.

## 3. Following a form field safely
Sections only appear once a scientist role is ticked. The form must "watch" the roles field. React Hook Form's `watch()` returns a new function each time, which React Compiler can't safely memoise (lint caught it). `useWatch({ control, name: "roles" })` is the safe, subscribed version.

## Rules worth remembering
- **Manager only**, checked in the API (`ManagerOnly` in `auth/dependencies.py`); the page also says so plainly.
- **New roles apply now:** changing roles or sections ends that person's sessions, so their next click uses the new permissions.
- **Leaving is immediate** (decision 025) and **nothing is deleted**.
- **The lab always keeps a Manager:** active Managers are row-locked during the check, so two Managers can't deactivate each other at the same moment.
- **Links are shown once:** replays (decision 027) never return them.

## Tests
- `apps/api/app/modules/staff/tests/test_staff_api.py` (23).
- `apps/web/src/features/staff/components/staff-list.test.tsx` (5).
- `apps/web/e2e/lab-staff.spec.ts`: invite, join, deactivate, out at once.
