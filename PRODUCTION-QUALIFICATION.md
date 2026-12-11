# Haulage 0.1.0a8 production qualification

**Release decision: qualified to install for controlled acceptance testing. Full production rollout remains gated.**

| Gate | Result | Evidence |
| --- | --- | --- |
| Package and upgrade | Passed on test environment | Native Update Centre detected and installed the a8 wheel on a PostgreSQL 16.2 a7 site. The worker backed up the database, applied dispatch indexes, left maintenance mode and detected the installed wheel. |
| Restore | Passed on test environment | Restored the pre-upgrade PostgreSQL backup to a separate database and migrated it to a8. Verified the recovered fleet record, app version and indexes. |
| Operations | Passed on test environment | SQLite and PostgreSQL scenario coverage included dispatch, fuel, maintenance, GPS evidence, billing review, compliance and cancellation. |
| Concurrency | Passed on test environment | Eight concurrent dispatch inserts allocated unique names. A stale edit was rejected and the committed value retained. |
| Access and isolation | Passed on test environment | PostgreSQL checked non-Administrator roles. Velora platform password sessions on SQLite verified separate company records, restricted settings access and denial of access to an unassigned company. |
| Browser and output | Passed on test environment | Chromium opened the Haulage hub and trip Print picker, rendered the dispatch preview, and generated a PDF. HTTP tests exercised report execution, Excel export and permission checks. |
| ERP chart template | Passed on test environment | VeloraERP 2.106.34 on PostgreSQL verified application from Fleet Operations Settings, conflict rejection, repeated application and zero ledger changes. |
| Target deployment | Pending | Test the actual service restart, HTTPS, production database grants, workers and backup retention on the target host. |
| Business acceptance and migration | Pending | Reconcile representative legacy transactions, masters, links and attachments. Validate company-specific role assignments, approvals and operating processes. |
| Live telematics | Pending | Implement and qualify the selected provider integration using real device data. |
| ERP financial operations | Pending | Implement and qualify native invoice, payment, stock and ledger posting, settlement and reversal workflows before activating finance processing. The app presently provides operational records, draft financial preparation and an additive account template. |

## Target installation sequence

1. Use a PostgreSQL test company with the intended roles and workflow configuration. Retain prior wheels and current database backups.
2. For a wheel-managed installation, upload a8 to Update Centre and choose **Install updates**. Verify the installed version and service restart. For source deployments, follow the app checkout and migration instructions in README.md.
3. Sign in as a company System Manager and open Haulage. Submit and cancel a sample trip. Confirm that it leaves the submitted count and active report. Exercise print and Excel export, then verify a dispatcher cannot open Fleet Operations Settings.
4. Where VeloraERP is installed and its standard chart is ready, review Fleet Chart Template before applying it explicitly from Fleet Operations Settings. Test the resulting accounts and company-specific posting configuration before further integration.
5. Restore a backup into a separate rehearsal database and reconcile representative records. Record the recovery duration and approval decision before promoting the package.

## Repeatable tests

Run each suite against a separate disposable database. The regression, roles, chart and HTTP suites default to SQLite and accept HAULAGE_TEST_DB_URL. The concurrency and volume tests require PostgreSQL. The HTTP suite needs ReportLab for PDF and accepts HAULAGE_TEST_CHROMIUM for browser qualification. The integrated chart suite requires VeloraERP 2.106.34 and its ProjectOne dependency.
