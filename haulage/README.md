# Haulage for Velora

**Version 0.1.0a11 · a10 final plus Update Centre and chart-pack uplift**

This package converts the supplied Frappe Haulage app into a native Velora application. It includes 38 DocTypes (27 parent records and 11 child tables), a Haulage workspace, ten native reports, and form previews for trips, fuel and maintenance. It has one Python dependency, Velora Framework. No Node installation or application build is required.

## Staging installation

Use a test company on Velora 1.20.0rc7. Extract the source ZIP and run the command from your Velora workspace. Replace the company code and path with your own.

```bash
velora --company STAGING-COMPANY install-app /absolute/path/to/haulage --no-restart
velora --company STAGING-COMPANY doctypes
```

For a local workspace site, use `--site haulage.local` in place of `--company STAGING-COMPANY`. Restart the Velora service if it is already running. Open **Haulage** in Desk as a System Manager. Configure any additional roles and approvals through Velora's Permission and Workflow tools before wider access.

## Walkthrough

1. Create the record named **Fleet Operations Settings** if you want to configure a fuel price, fleet load threshold or claim escalation threshold.
2. Create a **Fleet Unit** and any relevant **Transport Depot**, **Route**, **Personnel** and **Consignee** records.
3. Record a **Fleet Service Agreement** and a **Billing Model**. Simple billing supports flat, per-kilometre and per-tonne/load rates, with optional fuel index adjustment from a Rate Card.
4. Open a **Freight Order**, enter the cargo quantity and add drop points where applicable. The order estimates revenue when the pricing inputs are available.
5. Create a **Dispatch Trip**, enter odometer and weight readings, and review the calculated distance, load, charges and approved surcharges. For an override, enter the amount and reason. A submitted trip is an operational record.
6. Enter a **Fuel Issue** against the relevant unit and trip. The fuel report separates company-paid cost from client-supplied fuel value. Record parts and labour on a **Fleet Maintenance Job** to calculate the recorded maintenance cost.
7. Use the native Haulage reports for fleet and trip status, fuel cost by unit, maintenance cost by unit and damage claim status. Use **Export** for Excel.

## Additional workflows in 0.1.0a2

- **Financing schedule.** Enter the principal, annual rate, whole-period tenor, repayment frequency and start date. Select **Generate Draft Schedule on Save**. The schedule uses equal instalments with a final rounding adjustment and keeps due dates anchored to the start day when feasible. A zero interest rate is supported. Pending rows are regenerated only on request, and regeneration is blocked when an existing row carries a payment reference or a non-pending status. The schedule is indicative and assumes payments in arrears. Confirm lender fees, day-count basis and actual balances separately.
- **Monthly billing review.** Use a submitted Fleet Service Agreement covering the full month and assign the unit to that agreement. Set up a **Monthly Fixed + Variable** model with manual fixed amounts and the per-kilometre basis. Enter the first day of the month in **Monthly Billing Review**. Save recalculates the estimate from submitted trips with an actual departure inside the month and matching unit, agreement and model. The estimate excludes surcharges, taxes and actual-cost recharges. Save again after any source cancellation or correction to refresh the estimate.
- **GPS speed review.** Set a speed threshold in **Fleet Operations Settings** and record a **GPS Ping**. The saved assessment uses the threshold at save time. Filter **Haulage GPS Speed Review** by fleet unit and start date. The report uses recorded pings and does not imply continuous monitoring.
- **Freight order links.** A trip inherits missing customer, agreement and billing model values from its linked order. Conflicting customer or agreement values and billing models assigned to another agreement are rejected.

## Fleet exceptions in 0.1.0a4

- **Automatic overspeed alerts.** In **Fleet Operations Settings**, set the speed threshold and enable **Generate Overspeed Alerts**. Each newly recorded ping above the threshold creates one automatic GPS Alert in the same save. Existing pings are not processed retroactively. The ping and recorded alert evidence are retained after capture.
- **Open GPS Alerts.** Filter the queue by fleet unit and drill down to the alert or its source ping. On the alert, select **Acknowledged** and save. Velora captures the signed-in user and UTC time. Acknowledged alerts leave the open queue and remain in the GPS Alert register.
- **Fleet Compliance Expiry.** Enter the insurance, roadworthiness and vehicle licence expiry dates on Fleet Unit. The report lists dated documents already expired or due within 30 days of the selected assessment date. The report supports fleet-unit filtering, source drill-down and Excel export.
- **Upgrade from a3.** Back up the staging database, replace the application checkout with the complete a4 folder, and run the ordinary Velora migration command for the selected company/site. Automatic alert creation defaults to off on existing sites until configured.

## Roles and access

Assign the company-local roles through Velora **Users, Roles & Access**. Installation and upgrades register the roles without assigning them to users or changing existing role definitions. Every role below is prefixed with **Haulage** in Desk.

| Role | Main responsibility |
| --- | --- |
| Operations Manager | Manage dispatch, fleet, fuel, maintenance and damage cases. Submit or cancel eligible operational records. |
| Dispatcher | Prepare freight orders and dispatch trips, and maintain dispatch masters. |
| Fleet Officer | Maintain fleet units, tyres and service categories. |
| Maintenance Officer | Prepare job cards and maintain service categories and tyres. |
| Fuel Officer | Record fuel issues and review fuel usage. |
| Telematics Officer | Record GPS pings and work alerts. |
| Compliance Officer | Review expiry and telemetry exceptions and prepare damage claims. |
| Commercial Officer | Prepare rates, agreements, billing models and monthly reviews. |
| Commercial Manager | Manage commercial preparation and submit or cancel eligible agreements. |
| Finance Officer | Prepare payment advice, vouchers, financing, advances and retirements. |
| Personnel Officer | Maintain the personnel register. |
| Executive Viewer | Review fleet and dispatch performance. |
| Auditor | Read company operational and finance evidence. |

**System Manager** can open every Haulage parent DocType and run every Haulage report, and can print or export records. Child tables are accessed through their parent document. The ledger register remains read-only and the framework continues to enforce configured workflows, explicit permission rules, and document lifecycle restrictions. Trip revenue overrides are editable by System Manager and Haulage Operations Manager.

## Company setup

Installation and upgrade seed five **Trip Types** and five **Fleet Service Categories** in each company where Haulage is installed. Existing records with matching names are preserved. Dispatchers can select the trip type on a trip. Maintenance teams can select the service category on a job. Company-specific records such as customers, suppliers, vehicles, routes and depots are set up by the implementation team.

Open **Fleet Chart Template** to preview and export the account pack. It contains four accounts selected from the VeloraERP 2.106.34 standard IFRS chart and eight Haulage-specific detail accounts under the existing standard revenue, cost of sales and maintenance groups. The report identifies accounts already present, accounts ready to add, and incompatible codes or missing ERP anchors.

Chart application is an explicit setup action. App installation and upgrades only seed the operating masters, roles and print formats. To apply the chart template, use a System Manager account in a company with its VeloraERP chart already set up. Select **Apply Fleet Chart Template on Save** on **Fleet Operations Settings** and save. The app creates only eligible missing Account masters, using the existing ERP groups and account types. Resolve any conflicts shown on the report before applying. The operation is atomic and repeatable. Review tax treatment and posting mappings as part of company setup. The pack leaves balances, posting rules, control accounts and ledger records untouched. The chart report remains available in standalone mode as a reference.

## Printing and dispatch reporting

Open **Print** on Dispatch Trip, Freight Order, Fuel Issue, Fleet Maintenance Job or Client Payment Advice. The app registers a print format for each document. The formats favour clear headings, compact tables, readable status labels and a print-friendly layout. You can edit them through the native Print Format Designer. The release installer preserves company edits.

Open **Dispatch Performance** from the Haulage workspace. Select the actual departure date range and optionally a fleet unit. The report lists submitted trips, compares planned with recorded arrival, and identifies missing times explicitly. It opens the source trip and exports to Excel.

## Install updates from Velora Update Centre

1. Use **Platform Administration → Update Centre → Upload wheel files** to add the release wheel. Administrators can also stage it in the workspace's `updates` folder. Stage the wheels for all apps you intend to update before starting.
2. Review the detected versions and choose **Install updates**. Velora runs the shared background job, takes backups before database migration and displays progress in Update Centre.
3. A configured service restart command reloads the updated code. Without one, restart the service after the job finishes.

The a5-to-a6 wheel upgrade was verified on two SQLite sites in one workspace, including database backups, company-local presets and invocation of a configured restart hook. A workspace copy of the app under `apps/haulage` can take precedence over an installed wheel. For an existing source-based deployment, keep using the source upgrade procedure below until that checkout is moved out of the import path and replaced by a wheel-managed installation in the Velora service environment. Keep the existing app identifier and company records during the transition. Update Centre discovers staged wheels, so publishing or delivering wheels to the server is a separate step.

## Migration and remaining scope


| a1/a2 DocType | a3 DocType |
| --- | --- |
| Haulage Trip | Dispatch Trip |
| Haulage Depot | Transport Depot |
| Haulage Maintenance Work Order | Fleet Maintenance Job |
| Haulage Monthly Billing Review | Monthly Billing Review |
| Haulage Settings | Fleet Operations Settings |

The application title is **Haulage** and its install identifier is `haulage`. If the workspace already uses the former identifier, follow APP-IDENTITY-MIGRATION.md. The naming table above is historical context for the old DocType migration. The app identity change retains the current DocType names.

- Customers, suppliers, staff records, ERP transaction IDs, and legacy attachment or signature values are reference fields in this standalone package. Existing Frappe records and attachments need a reconciled data migration. The uploaded archive contains app source.
- Payment vouchers, advice, personnel advances, retirements and financing facilities support staging records. The Fleet Ledger Entry register is read-only. The app does not write GL, stock or cash entries, issue invoices, settle advances or repayments, or establish Fleet Ledger balances.
- Automated monthly invoicing, live financing accounting, statutory axle rules, automated fleet-status and service updates, live telematics, scheduled notifications and automated alert types other than overspeed, source print formats, and the full set of legacy dashboards and profitability reports remain open. Custom formulas can be retained for review. They are never executed by the application.
- Operational submission and cancellation use the Velora document engine. Before go-live, qualify PostgreSQL, browser behaviour, permission and workflow configurations, reconciled data import, and the VeloraERP transaction and cancellation flows.

## Verification

`TEST-RESULTS.txt` records the executed checks. `tests/smoke.py` runs against a fresh SQLite database with Velora 1.20.0rc7 available to Python. Run with `PYTHONPATH=. python tests/smoke.py` from the app source directory after installing Velora.

## a8 qualification

The native Update Centre installed the a8 wheel on a PostgreSQL 16.2 a7 site. The pre-upgrade backup was restored to a separate database and migrated. The workspace trip count now includes active submissions only. The Fleet Ledger Entry register rejects modifications through the document lifecycle.

See PRODUCTION-QUALIFICATION.md for executed checks, target installation steps and the remaining release gates.

## a10 handoff

The final delivery includes the wheel, a separate source ZIP, and a master-migration ZIP. The latter provides nine blank Excel templates and a load-order and reconciliation workbook. See MASTER-MIGRATION.md for the controlled import procedure. The earlier qualification evidence and master-data rehearsal remain in TEST-RESULTS.txt.

## a11 uplift

- **Chart pack.** Migration Centre > Chart packs now lists the Haulage fleet accounts (taken from `presets/fleet_chart.json`). If a standard parent account such as 7500 or 8300 is missing, it is rebuilt from the standard chart before the pack is applied, so the run no longer stops on a missing parent. The existing Fleet Chart Template report and the Apply fleet chart setting are unchanged.
- **Role catalogue.** The reviewed Haulage roles are also published through `app_roles`, so they appear in the role list without running the install step first. Roles and DocType permissions are otherwise unchanged from a10.
- **Packaging.** Nested JSON (DocTypes, presets, chart packs) is declared as package data so it ships in the wheel.
- **Update Centre.** `velora app source haulage <git url>` registers the repository once. After that, Update Centre shows new commits and installs them on a click. Use `velora --company <ID> install-app haulage` for the first install.
