"""One-time workspace migration to the Haulage package identity."""
import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile

from packaging.version import Version
from sqlalchemy import select, update

from velora import db, site as site_module
from velora.meta.registry import Registry
from velora.db.system import installed_app, patch_log, pg_object
from velora.provision import backup_database
from velora.upgrade import dropfolder, maintenance
from velora.upgrade.backup import timestamp, verify_backup
from velora.upgrade.engine import collect_targets, health_check, upgrade_lock
from velora.workspace import Workspace, WorkspaceError

from . import __version__

OLD = "velora_haulage"
NEW = "haulage"
BASELINE = Version("0.1.0a8")
OWNER = "haulage-app-rename"


def _replace_names(names):
    return list(dict.fromkeys(NEW if name == OLD else name for name in names))


def _catalogue(ws):
    config = ws.common_config()
    skipped = config.get("default_apps_skip") or {}
    if OLD in skipped:
        merged = list(dict.fromkeys([*skipped.get(NEW, []), *skipped.pop(OLD)]))
        skipped[NEW] = merged
        ws.update_config(default_apps_skip=skipped)
    if OLD in (config.get("default_apps") or []):
        ws.update_config(default_apps=_replace_names(config["default_apps"]))
    if OLD in ws.apps() or NEW not in ws.apps():
        path = ws.apps_file
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
            temp.write("\n".join(_replace_names([*ws.apps(), NEW])) + "\n")
        temporary = Path(temp.name)
        temporary.chmod(path.stat().st_mode & 0o777)
        temporary.replace(path)


def _legacy_targets(ws):
    targets = []
    for target in collect_targets(ws):
        if target.site is None:
            continue
        with target.site.engine.connect() as conn:
            versions = dict(conn.execute(select(installed_app.c.name, installed_app.c.version)).all())
        if OLD not in versions:
            continue
        if NEW in versions:
            raise WorkspaceError(f"{target.label} already registers both identifiers. Resolve the duplicate before migrating.")
        if not versions[OLD] or Version(versions[OLD]) < BASELINE:
            raise WorkspaceError(f"{target.label} must be upgraded to legacy Haulage a8 or a9 before this identity migration.")
        Registry().load(_replace_names(target.site.installed_apps()))
        targets.append(target)
    return targets


def _rename_target(target, log):
    with site_module.use(target.site), db.transaction() as conn:
        paths = set(conn.execute(select(patch_log.c.patch)).scalars())
        for path in sorted(paths):
            if path.startswith(OLD + "."):
                new_path = NEW + path[len(OLD):]
                if new_path in paths:
                    raise WorkspaceError(f"{target.label}: duplicate patch history for {new_path}.")
                conn.execute(update(patch_log).where(patch_log.c.patch == path).values(patch=new_path))
        conn.execute(update(pg_object).where(pg_object.c.app == OLD).values(app=NEW))
        result = conn.execute(update(installed_app).where(installed_app.c.name == OLD).values(name=NEW, version=__version__))
        if result.rowcount != 1:
            raise WorkspaceError(f"{target.label}: app registration changed during migration.")
    health_check(target)
    log(f"{target.label}: migrated to {NEW}")


def migrate_identity(ws, *, apply=False, log=print):
    if not Workspace.is_workspace(ws.root):
        raise WorkspaceError("Choose the Velora workspace directory.")
    ws.activate()
    if not apply:
        targets = _legacy_targets(ws)
        for target in targets:
            log(target.label)
        log(f"{len(targets)} database(s) to migrate.")
        return
    with upgrade_lock(ws):
        if dropfolder.running_job(ws):
            raise WorkspaceError("An Update Centre job is running. Wait for it to finish.")
        active = maintenance.status(ws)
        if active and active.get("owner") not in ("manual", OWNER):
            raise WorkspaceError("Another operation holds maintenance mode.")
        targets = _legacy_targets(ws)
        if not targets and OLD not in ws.apps() and OLD not in (ws.common_config().get("default_apps") or []):
            log("No legacy Haulage registrations found.")
            return
        maintenance.enable(ws, "Updating the Haulage application identifier.", owner=OWNER)
        directory = ws.root / "backups" / f"haulage-rename-{timestamp()}"
        for target in targets:
            backup = backup_database(target.cfg, target.sqlite_file, directory, target.id)
            verify_backup(backup)
            log(f"Backup: {backup}")
        for target in targets:
            _rename_target(target, log)
        _catalogue(ws)
        log("Restore normal service after restarting Velora and its workers.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Back up and apply the rename. Default is preview.")
    args = parser.parse_args()
    try:
        migrate_identity(Workspace(args.workspace), apply=args.apply)
    except (WorkspaceError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
