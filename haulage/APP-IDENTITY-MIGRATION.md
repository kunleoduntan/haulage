# Haulage a10 app identity

The Velora app, Python package and wheel distribution all use **haulage**. Desk displays **Haulage**. Existing URLs for DocTypes and documents continue to use their existing names. Saved links to the old app hub can be refreshed from Desk.

## New installations

Extract the installation ZIP and upload the **haulage** wheel to Update Centre. Use Install updates for workspace-wide installation. For a selected company, install the wheel into Velora's service environment and run the following command from the workspace.

```bash
velora --company TEST-COMPANY install-app haulage --no-restart
```

## Existing installations

The one-time identity migration is for workspaces already on the former **velora_haulage** a8 or a9 release. Very early releases must first complete the ordinary in-place upgrade to that baseline. Use the Velora workspace's normal operating account, not a separate Python environment.

1. Schedule downtime and stop Velora web and background processes for the workspace. Retain the existing wheel or checkout and a copy of workspace configuration and database backups. Leave the old package importable for initial discovery.
2. Install the new wheel with the Python interpreter used by the Velora service. Keep the original app registered until the identity migration runs. An alternate checkout already at apps/haulage can shadow the wheel, so verify that the intended package is importable.
3. Preview the migration, then apply it when the listed company or site databases are correct.

```bash
python -m pip install --no-deps /path/to/haulage-0.1.0a11-py3-none-any.whl
python -m haulage.rename_installation --workspace /absolute/path/to/velora-workspace
python -m haulage.rename_installation --workspace /absolute/path/to/velora-workspace --apply
```

The migration backs up each affected database before changing registrations. It updates the existing app entry, patch history, PostgreSQL object ownership metadata and workspace defaults. It retains operational records, IDs, account settings and DocType tables. It targets workspace sites and active or suspended platform companies, as defined by Velora's upgrade engine.

4. Check the reported backups and affected companies. Archive superseded Haulage wheels from the Update Centre drop folder. Restart Velora and its workers while maintenance mode is still active. When ready, turn maintenance off and verify Haulage opens with existing records and the new app name.

```bash
velora --workspace /absolute/path/to/velora-workspace maintenance off
```

5. Keep the old package and backups for the recovery window. Future Update Centre packages use **haulage**.

If the migration stops partway, leave maintenance active, review the affected sites and backups, and resume once the cause is resolved. The command skips completed registrations. For rollback, restore affected databases from their pre-rename backups and restore the original workspace configuration and package before reopening the service. Review any older bookmarks or integrations that explicitly use the retired app identifier.
