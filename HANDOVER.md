# EAM Project Handover

**Updated:** 2026-11-24  
**Workspace:** `/home/isaac/Desktop/work/EAM`  
**Purpose:** Handover of the current GLPI-inspired EAM admin and normalized multi-app model work. This document distinguishes implemented foundations from incomplete or unverified functionality.

## Executive summary

The project started as a Django app with a custom email-authenticated `Users.User`, a small legacy `Assets` app, and a custom Django Admin dashboard. The admin shell and asset-domain foundation were implemented in that existing app. In the latest work, the requested normalized 14-app architecture was scaffolded alongside the existing applications rather than destructively replacing their applied migrations.

The SQLite database currently has both schemas:

- Legacy `Assets` (capital A) and `Users` records/models remain installed and untouched.
- New normalized `assets` (lowercase) plus `core`, `accounts`, `organization`, `catalog`, `suppliers`, `allocations`, `inventory`, `procurement`, `maintenance`, `verification`, `finance`, `licences`, and `reports` were added. New lowercase asset tables use explicit `eam_*` table names to avoid collisions on SQLite.

**Do not delete the database or rewrite/delete applied migrations.** The Phase 0 stabilization is now complete: the audit signal migration-time failure is fixed, the procurement drift migration is applied, the accounts role seed migration is applied, and all checks/tests pass from a clean test database.

## Existing functionality before normalized-app work

- Custom user model `Users.User`; `AUTH_USER_MODEL = "Users.User"`; email is the login identifier; existing nine role codes are stored directly in `User.role`.
- Server-rendered `/login/`, `/change-password/` and role dashboard pages, plus JWT API login/password endpoints.
- A custom Django Admin site with a responsive EAM visual shell, sidebar, dashboard cards and user metrics.
- The legacy `Assets` app already had an initial asset/category/attributes model set, movements/activity, maintenance, stocktakes/verification, suppliers, procurement records and depreciation records. Its dashboard and admin were implemented in that uppercase app.
- Existing Django checks and the previous 19 `Assets Users` tests passed before the normalized app changes began.

## Work completed in the current normalized-app pass

### App packages and model foundations

Scaffolded the 14 requested apps and registered them in `EAM/settings.py`, while retaining the legacy `Users` and `Assets` apps:

`core`, `accounts`, `organization`, `catalog`, `suppliers`, `assets`, `allocations`, `inventory`, `procurement`, `maintenance`, `verification`, `finance`, `licences`, `reports`.

Implemented starter models in each app for:

- Core timestamps/stamps/soft-delete, number sequences, generic audit, approval steps, document references.
- Roles, user-role assignments and approval limits; a role-permission backend is present and configured.
- Departments, employee profiles, locations and floor plan upload paths.
- Categories, typed category field definitions, brands and asset models.
- Normalized assets, status history and movement history.
- Assignments, reservations, transfers and exit clearance.
- Stock items, balances and movements.
- Requisitions, LPOs and GRNs with lines.
- Warranties, incidents, maintenance records/schedules.
- Verification campaigns/checks/discrepancies.
- Budgets, asset financials, depreciation policies/entries and disposals.
- Software products/licences/assignments.
- Alert rules, notifications and saved reports.

### Services/selectors/permissions

Service-layer starter implementations were added for role seeding/assignment, asset registration/tag allocation/attribute validation/status transition, allocation/acknowledgement/return/transfer/reservations/exit clearance, stock movement, procurement receipt processing, maintenance, verification, depreciation/disposal, licence assignment and dashboard selectors.

Some functions are still incomplete and need review before production use. They have not yet been comprehensively tested. Read the “Known blockers and risks” and “Next phases” sections before extending them.

### Migrations applied

The generated initial migrations for the normalized apps were applied to the configured SQLite database. Procurement migration `0002_lpoline_stock_item_requisitionline_stock_item` was also applied.

Current `showmigrations` state after Phase 0 stabilization:

- Existing `Assets` and `Users` migrations: applied.
- Normalized app initial migrations: applied.
- `procurement.0002_lpoline_stock_item_requisitionline_stock_item`: applied.
- `procurement.0003_alter_purchaserequisition_options`: applied.
- `accounts.0002_seed_roles_and_legacy_assignments`: applied.

All pending migrations have been applied. `makemigrations --check --dry-run` now reports "No changes detected".

## Important architecture and integration gaps

1. **The normalized models are not yet the active admin UI.** The previous customized dashboard and registrations still target uppercase `Assets`. Lowercase normalized models are not comprehensively registered in admin, and the dashboard does not use `reports.selectors.asset_dashboard`.
2. **Legacy and normalized domains coexist.** Users may have different departments in the old free-text `Users.User.department` and normalized `organization.Department`/`EmployeeProfile`. No backfill or authoritative source policy exists yet.
3. **The selected “rebuild schema” was implemented conservatively as side-by-side schemas.** The existing applied tables were not discarded, per the no-destructive-migration constraint. A deliberate cutover/retirement plan is still needed.
4. **No DRF API phase has been implemented for the normalized apps.** Existing DRF endpoints refer to the legacy `Users`/`Assets` structure.
5. **No complete functional workflows/admin screens** exist yet for the normalized apps. The services are not all connected to forms, admin actions, routes or UI.
6. **No role-to-permission seed mapping has been applied.** `accounts.Role.permissions` is configurable, but role records/permission grants are not in the live DB because the seed migration is pending. `accounts.permissions.ROLE_PERMISSION_CODES` and `accounts.backends.RolePermissionsBackend` are starter authorization code, not a fully validated authorization policy.

## Known blockers and risks (address first)

### 1. ~~Fresh test database migration fails in `core/signals.py`~~ — **RESOLVED**

Fixed by comparing `sender._meta.apps` with the current apps registry in all signal handlers. Fresh test database migrations and test execution now succeed.

### 2. ~~Procurement migration drift~~ — **RESOLVED**

Generated and applied `procurement.0003_alter_purchaserequisition_options` (harmless model-options sync). `makemigrations --check --dry-run` now reports "No changes detected".

### 3. ~~Fresh tests have not run successfully~~ — **RESOLVED**

All 19 `Assets Users` tests pass from a clean test database after the above fixes.

### 4. Review starter service code before relying on it

At minimum, inspect/fix:

- `assets.services.register_asset`: calls `audit(... action=AuditLogAction.CREATE ...)`; exercise this under tests, verify generated asset tags are race-safe on PostgreSQL and SQLite, and verify inherited field type/date/min-max/uniqueness rules.
- `assets.services.transition_asset`: ensure every status mutation is routed through it. Current allocation functions update asset status directly, even though they write histories.
- `allocations.services`: ensure approval/role policy, actor checks, assignment acknowledgement, transfer close/open, reservations and exit clearance meet the defined rules; add concurrency tests for DB constraints.
- `procurement.services.process_grn_line`: test idempotency, accepted/rejected quantities, stock receipt, budget committed/spent math, warranty, serial number handling, depreciation policy and all-or-nothing transaction behavior. It expects related line fields (including stock item and warranty months) to exist; ensure migrations and models agree.
- `finance.services.execute_disposal`: ensure financial approval, open-assignment check, exact previous asset status and history are correct; avoid duplicate history entries.
- `inventory.services`: verify lock ordering and balance creation under concurrent writers; `select_for_update` does not provide equivalent locking on SQLite.
- `core.signals`: prevent recursive/early writes and decide retention of PII/sensitive fields in generic JSON snapshots. Signals do not cover bulk writes.
- `accounts.UserRole`: uniqueness with nullable department may permit duplicate “global” role assignments on PostgreSQL/SQLite because NULL values are commonly treated as distinct. Consider a conditional unique constraint for global assignments.
- `accounts.backends.RolePermissionsBackend`: Django permission checks should be tested for model, app, group and object permissions; it currently only contributes permission names from active role links.

### 5. Production configuration remains unsafe

`DEBUG=True`, a hardcoded development-style secret, empty `ALLOWED_HOSTS`, SMTP fallback configuration and SQLite are still in settings. This work has not addressed deployment hardening or PostgreSQL migration/verification.

## Suggested next phases

### Phase 0 — Stabilize schema/migration graph — **COMPLETED**

1. ✅ Fix migration-time audit-signal failure; add a test that builds a fresh test DB from zero.
2. ✅ Generate and inspect `procurement.0003` drift migration.
3. ✅ Apply the pending accounts role data migration to a backed-up dev DB and verify legacy user-role mapping/counts.
4. ✅ Run `check`, migration checks, and all tests from a clean test database; verify `showmigrations`.
5. ✅ Add explicit migrations/dependency ordering tests for a fresh database. Keep old migrations intact.

All Phase 0 items are complete. The schema/migration graph is now stable.

### Phase 1 — Core/accounts/organization

1. Validate global role and scoped role assignment uniqueness; seed role permissions and document whether roles supplement or replace `User.role`.
2. Add tests for the permission backend and roles.
3. Decide whether and when to normalize the old text department and how to map existing users into `EmployeeProfile`.
4. Add safe floor-plan upload validation/storage policy.

### Phase 2 — Catalog/assets

1. Add selectors/admin/forms for category-driven asset registration and searching.
2. Enforce tag immutability at service/admin/API boundary; test sequence concurrency.
3. Complete inherited `FieldDefinition` validation (including date parsing, min/max, choice and unique values).
4. Enforce individual-versus-stock tracking in both service and DB-facing forms.
5. Ensure model history and all asset status changes are centralized and tested.

### Phase 3 — Allocation/lifecycle

1. Add robust assignment creation, acknowledgement, return and transfer admin/UI flows.
2. Enforce one-open-assignment concurrency and use database constraints where possible.
3. Complete reservation overlap/approval/expiry behavior and scheduled alerts.
4. Build exit-clearance creation, per-item resolution, licence revocation, completion rules, and profile state transitions.

### Phase 4 — Maintenance and alerts

Complete maintenance start/finish transitions, warranty claim eligibility, schedules, incidents, recurring issue reporting and notifications.

### Phase 5 — Inventory/procurement/finance

Complete requisition approval limits, LPO/GRN workflow, idempotent receiving, stock movements and balances, accepted serial tracking, warranty and finance creation, budget commitments/spend and reconciliation. Use transactions, row locks and integration tests.

### Phase 6 — Verification/licences/reports

Complete campaign snapshots, check closure, discrepancy resolution, estimated monthly depreciation labeling, disposal approval/execution, licence seat enforcement/expiry alerts, reports and saved filters.

### Phase 7 — Admin dashboard + inventory UI

Move the current EAM admin dashboard data source from legacy uppercase `Assets` to the normalized selectors. Register normalized models with searchable/filterable admin, permission-aware navigation and useful record detail/history. Only show links/actions that work. Add the requested charts/maintenance/procurement/activity panels against real data.

### Phase 8 — REST API

Add DRF serializers/viewsets/filters/permissions in each relevant app. API views should call the same services/selectors; do not duplicate lifecycle logic in serializers or views.

### Phase 9 — cutover and deployment

Once the normalized system is verified, decide the legacy table/data migration, compatibility period and removal plan. Test a backup/restore and migration on PostgreSQL, then harden secrets, hosts, debug, uploaded files, static assets and SMTP settings.

## Useful commands

Run from the project directory with the selected interpreter:

```sh
cd /home/isaac/Desktop/work/EAM
/home/isaac/Desktop/work/scope/bin/python manage.py check
/home/isaac/Desktop/work/scope/bin/python manage.py showmigrations
/home/isaac/Desktop/work/scope/bin/python manage.py makemigrations --check --dry-run
/home/isaac/Desktop/work/scope/bin/python manage.py test Assets Users
```

For the normalized app test suite, add the app labels after migration bootstrap is fixed, for example `test accounts organization catalog assets allocations inventory procurement maintenance verification finance licences reports core`.

## Files to start with next session (Phase 1+)

- `accounts.models.UserRole` — validate global vs scoped role uniqueness; consider conditional unique constraint.
- `accounts.permissions.ROLE_PERMISSION_CODES` and `accounts.backends.RolePermissionsBackend` — seed role permissions and test authorization policy.
- `organization.models.EmployeeProfile` / `Users.User.department` — decide normalization strategy for existing users.
- `assets.services.register_asset` / `assets.services.transition_asset` — centralize all status mutations; test tag concurrency and inherited field validation.
- `allocations.services` — verify approval/role policy, assignment acknowledgement, transfer close/open, reservations, exit clearance; add concurrency tests.
- `procurement.services.process_grn_line` — test idempotency, accepted/rejected quantities, stock receipt, budget math, warranty, serial handling, depreciation policy.
- `finance.services.execute_disposal` — verify financial approval, open-assignment check, exact previous status, avoid duplicate history.
- `inventory.services` — verify lock ordering and balance creation under concurrent writers; note SQLite `select_for_update` limitations.
- `core.signals` — confirm migration-safe behavior; decide PII retention in JSON snapshots; note bulk operations not covered.
- `Users.admin_site.py`, `templates/admin/index.html`, `Assets.admin.py` — current dashboard/admin still target legacy uppercase models; plan cutover to normalized selectors.
