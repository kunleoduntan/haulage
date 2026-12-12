# Haulage master-data migration

The master migration ZIP contains nine blank Excel import templates and a load-order and reconciliation workbook. The templates come from Velora’s native Migration Centre. The package contains no company data or opening balances.

| Legacy export | Haulage target | Reconciliation key |
| --- | --- | --- |
| Trip Type | Trip Type | Trip Type name |
| Company service classifications | Fleet Service Category | Category name |
| Depot | Transport Depot | Depot name |
| Route | Route | Route name and endpoints |
| Shipping Line | Shipping Line | Shipping line name |
| Consignee | Consignee | Consignee and customer reference |
| Personnel | Personnel | Original ID and employee or supplier reference |
| Fleet Unit | Fleet Unit | Unit number, plate and linked personnel |
| Tyre | Tyre | Tyre serial and fleet unit |

## Rehearse before live import

1. Prepare the target Haulage test company. Back up its database and export its current masters. Match existing records against the source IDs, names, unit numbers and tyre serials. Reuse relevant seeded Trip Types and Fleet Service Categories. Keep an explicit source-to-target ID mapping for reused or renamed records.
2. Fill the Import sheet in each Excel workbook. Follow the order in **LOAD-ORDER.xlsx**. For financed units and linked service agreements, set up the relevant facility and agreement records first or defer the links for a reviewed enrichment pass. Validate customer, employee and supplier reference values against their authoritative records.
3. Sign in as a company System Manager. Use Velora's native **Check file** to validate each workbook with the same options planned for import. Resolve missing links, duplicates and mandatory values. Original IDs are retained only when **Keep names** is selected. Use **Insert** for new records and handle existing-record changes separately after review.
4. Use atomic import for each approved workbook. Reconcile accepted and rejected rows, IDs, and links immediately after each file. Prior successful files remain committed if a later file fails. Correct the failed file and recheck its dependent files before continuing.
5. Reconcile one representative end-to-end chain from personnel through fleet unit and tyre. Record the reconciler, counts and exceptions in **LOAD-ORDER.xlsx**.

This pack covers starting master data. Legacy transactions, attachment binaries, GPS history, chart balances and ledgers have separate migration and approval requirements. Apply the optional Fleet Chart Template through **Fleet Operations Settings** after completing the required VeloraERP setup. Keep ledger migration out of the master import.

## Command-line equivalent for a test company

Use the corresponding workbook path and company code. The first command validates and rolls back. The second applies the same settings to the reviewed file.

```bash
velora --company TEST-COMPANY import-data "Fleet Unit" data/008_Fleet_Unit.xlsx --mode insert --keep-names --atomic --dry-run
velora --company TEST-COMPANY import-data "Fleet Unit" data/008_Fleet_Unit.xlsx --mode insert --keep-names --atomic
```
