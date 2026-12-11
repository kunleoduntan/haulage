"""Run with VeloraERP 2.106.34 and its ProjectOne dependency importable."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import velora
from velora.exceptions import ValidationError
from velora.reporting.runner import run_report
from velora_erp.finance.standard_chart import seed
from velora_erp.setup import ensure_account_types, ensure_currencies

with TemporaryDirectory() as tmp:
    cfg = velora.configure(db_url=os.environ.get("HAULAGE_TEST_DB_URL") or 'sqlite:///' + str(Path(tmp) / 'erp.db'),
                          apps=['velora_erp', 'velora_projectone', 'haulage'])
    velora.init(cfg)
    velora.migrate()
    with velora.session_as(velora.Session('Administrator', roles=['System Manager'])):
        ensure_account_types()
        ensure_currencies()
        assert not seed()['skipped']
    with velora.session_as(velora.Session('manager@test.local', roles=['System Manager'])):
        settings = velora.new_doc('Fleet Operations Settings', name='Fleet Operations Settings').insert()
        ledger_before = velora.get_count('Account Ledger Record')
        preexisting = velora.get_count('Account')
        statuses = [row.values['status'] for row in run_report('Fleet Chart Template').rows]
        assert statuses.count('Ready to add') == 8 and statuses.count('Present') == 4

        conflict = velora.new_doc('Account', account_code='HLG-7584', account_name='Custom existing account',
                                 account_group='COST OF SALES', account_type='COST_OF_SALES', parent_account='7500').insert()
        settings.apply_fleet_chart = 1
        try:
            settings.save()
        except ValidationError as exc:
            assert 'Code conflict' in str(exc)
        else:
            raise AssertionError('An existing conflicting account must block the pack')
        assert velora.get_count('Account') == preexisting + 1
        assert velora.get_doc('Account', conflict.name).account_name == 'Custom existing account'
        conflict.delete()

        settings.save()
        assert not settings.apply_fleet_chart
        assert velora.get_count('Account') == preexisting + 8
        assert velora.get_doc('Account', 'HLG-7581').parent_account == '7500'
        assert all(row.values['status'] == 'Present' for row in run_report('Fleet Chart Template').rows)
        settings.apply_fleet_chart = 1
        settings.save()
        assert velora.get_count('Account') == preexisting + 8
        assert velora.get_count('Account Ledger Record') == ledger_before
print('PASS installed ERP standard, preview, conflict rollback, additive install, repeat run and zero ledger changes')
