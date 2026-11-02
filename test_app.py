import csv
import io
import os
import sqlite3
import tempfile
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('FLASK_DEBUG', 'true')
import app as tracker
from openpyxl import load_workbook
from werkzeug.security import generate_password_hash


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path_patch = patch.object(tracker, "DB_PATH", Path(self.directory.name) / "test.sqlite3")
        self.path_patch.start()
        tracker.app.config.update(TESTING=True, SECRET_KEY="registry-test-key", SESSION_COOKIE_SECURE=False)
        self.client = tracker.app.test_client()
        with tracker.app.app_context():
            tracker.init_db()
            db = tracker.get_db()
            self.node_id = db.execute("INSERT INTO nodes (name, type) VALUES ('Support', 'process')").lastrowid
            self.pillar_id = db.execute("INSERT INTO pillars (name) VALUES ('Efficiency')").lastrowid
            db.commit()
        self.data = dict(node_id=self.node_id, title="Mail triage", problem_statement="Manual sorting",
                         short_description="Classify incoming mail", contributor="Haythi", status="Planned",
                         use_case_type="Automation", effort_value=30, effort_unit="Minutes",
                         frequency_per_month=20, savings_percent=80, app_tags="SAP, SAP, Workday",
                         output_type="GPT", tool_url="https://example.com/tool")

    def tearDown(self):
        self.path_patch.stop()
        self.directory.cleanup()

    def cases(self):
        return self.client.get('/api/bootstrap').get_json()['useCases']

    def login(self):
        with patch.dict(os.environ, {'FAST_ADMIN_ID': 'test-admin', 'FAST_ADMIN_PASSWORD_HASH': generate_password_hash('test-only-password')}):
            self.assertEqual(self.client.post('/admin/login', json={'admin_id': 'test-admin', 'password': 'wrong'}).status_code, 401)
            self.assertEqual(self.client.post('/admin/login', json={'admin_id': 'test-admin', 'password': 'test-only-password'}).status_code, 200)

    def test_minutes_and_hours_only_savings(self):
        response = self.client.post('/api/use-cases', json=self.data)
        self.assertEqual(response.status_code, 200)
        case = self.cases()[0]
        self.assertEqual(case['effort_hours'], .5)
        self.assertEqual(case['monthly_hours_saved'], 8)
        self.assertFalse(case['cost_provided'])
        self.assertEqual(case['app_tags'], 'SAP, Workday')

    def test_cost_pillar_edit_and_zero_cost(self):
        payload = dict(self.data, cost_per_run=100, pillar_id=self.pillar_id)
        case_id = self.client.post('/api/use-cases', json=payload).get_json()['id']
        case = self.cases()[0]
        self.assertEqual(case['estimated_monthly_savings'], 1600)
        self.assertEqual(case['pillar'], 'Efficiency')
        self.assertEqual(len(self.client.get('/api/bootstrap?pillar=Efficiency').get_json()['useCases']), 1)
        self.assertEqual(self.client.put(f'/api/use-cases/{case_id}', json=dict(payload, cost_per_run=0)).status_code, 200)
        self.assertTrue(self.cases()[0]['cost_provided'])
        self.client.put(f'/api/use-cases/{case_id}', json=dict(payload, cost_per_run=''))
        self.assertFalse(self.cases()[0]['cost_provided'])

    def test_invalid_input_and_links(self):
        for fields in [dict(effort_value=-1), dict(savings_percent=101), dict(effort_value='nan'),
                       dict(tool_url='javascript:alert(1)'), dict(node_id=999), dict(title='')]:
            self.assertEqual(self.client.post('/api/use-cases', json=dict(self.data, **fields)).status_code, 400)
        self.assertEqual(self.cases(), [])

    def upload(self, records, preview=False):
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=['Node ID', 'Use Case Title', 'Current Problem / Opportunity',
                                'Short Description', 'Contributor', 'Type', 'Status', 'Effort Per Run', 'Effort Unit',
                                'Frequency / Month', 'Savings From Automation %', 'Process', 'Sub-process', 'Task', 'Pillar'])
        writer.writeheader()
        writer.writerows(records)
        data = {'file': (io.BytesIO(stream.getvalue().encode()), 'cases.csv')}
        if preview:
            data['preview'] = 'true'
        return self.client.post('/api/use-cases/import', data=data)

    def test_bulk_preview_atomic_validation_and_append(self):
        record = {'Node ID': self.node_id, 'Use Case Title': 'Bulk example',
                  'Current Problem / Opportunity': 'Manual', 'Short Description': 'Automation',
                  'Contributor': 'Nathan', 'Type': 'AI', 'Status': 'Built', 'Effort Per Run': 15,
                  'Effort Unit': 'Minutes', 'Frequency / Month': 40, 'Savings From Automation %': 50}
        self.assertEqual(self.upload([record], preview=True).get_json()['count'], 1)
        self.assertEqual(self.cases(), [])
        failed = self.upload([record, dict(record, **{'Node ID': 999})])
        self.assertEqual(failed.status_code, 400)
        self.assertIn('Row 3', failed.get_json()['errors'][0])
        self.assertEqual(self.cases(), [])
        self.assertEqual(self.upload([record]).get_json()['imported'], 1)
        self.assertEqual(self.cases()[0]['monthly_hours_saved'], 5)
        self.assertEqual(self.client.get('/api/bootstrap').get_json()['contributors'], ['Nathan'])

    def test_template_export_and_roundtrip(self):
        self.client.post('/api/use-cases', json=self.data)
        template = load_workbook(io.BytesIO(self.client.get('/api/use-cases/template').data))
        self.assertIn('Hierarchy Reference', template.sheetnames)
        self.assertEqual([c.value for c in template['Use Cases'][1]][:3], ['Process', 'Sub-process', 'Task'])
        self.assertNotIn('Node ID', [c.value for c in template['Use Cases'][1]])
        self.assertIn('Equivalent Current Cost / Run (USD)', [c.value for c in template['Use Cases'][1]])
        self.assertNotIn('Equivalent Current Cost / Run', [c.value for c in template['Use Cases'][1]])
        self.assertEqual(template['Hierarchy Lists'].sheet_state, 'hidden')
        validations = list(template['Use Cases'].data_validations.dataValidation)
        self.assertTrue(any('VLOOKUP($A2' in (v.formula1 or '') for v in validations))
        exported = self.client.get('/export').data
        book = load_workbook(io.BytesIO(exported))
        self.assertIn('Monthly Hours Saved', [c.value for c in book.active[1]])
        self.assertIn('Current Monthly Cost (USD)', [c.value for c in book.active[1]])
        self.assertIn('Monthly Savings From Automation (USD)', [c.value for c in book.active[1]])
        result = self.client.post('/api/use-cases/import', data={'file': (io.BytesIO(exported), 'export.xlsx')})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(self.cases()), 2)
        self.assertEqual(self.cases()[0]['monthly_hours_saved'], 8)
        self.assertFalse(self.cases()[0]['cost_provided'])

    def test_usd_and_legacy_cost_headers(self):
        for header in ('Equivalent Current Cost / Run (USD)', 'Equivalent Current Cost / Run'):
            record = {'Process': 'Support', 'Use Case Title': header,
                      'Current Problem / Opportunity': 'Manual', 'Short Description': 'Automate',
                      'Contributor': 'Haythi', 'Type': 'AI', 'Status': 'Planned',
                      header: 12.5, 'Frequency / Month': 20, 'Savings From Automation %': 80}
            stream = io.StringIO()
            writer = csv.DictWriter(stream, fieldnames=list(record))
            writer.writeheader()
            writer.writerow(record)
            response = self.client.post('/api/use-cases/import', data={
                'file': (io.BytesIO(stream.getvalue().encode()), 'costs.csv')})
            self.assertEqual(response.status_code, 200)
        for case in self.cases():
            self.assertEqual(case['cost_per_run'], 12.5)
            self.assertEqual(case['estimated_monthly_savings'], 200)

    def test_setup_still_admin_only(self):
        self.assertEqual(self.client.post('/api/nodes', json={'name': 'No', 'type': 'process'}).status_code, 401)
        self.assertEqual(self.client.post('/api/use-cases', json=self.data).status_code, 200)

    def test_excel_template_import_with_named_hierarchy(self):
        template = load_workbook(io.BytesIO(self.client.get('/api/use-cases/template').data))
        sheet = template['Use Cases']
        row = {'Process': 'Support', 'Use Case Title': 'Workbook import', 'Current Problem / Opportunity': 'Manual',
               'Short Description': 'Automate routing', 'Type': 'AI', 'Status': 'Planned', 'Contributor': 'New person',
               'Pillar': 'Efficiency', 'Effort Per Run': 30, 'Effort Unit': 'Minutes', 'Frequency / Month': 10, 'Savings From Automation %': 100}
        sheet.append([row.get(cell.value) for cell in sheet[1]])
        content = io.BytesIO()
        template.save(content)
        content.seek(0)
        result = self.client.post('/api/use-cases/import', data={'file': (content, 'filled-template.xlsx')})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.cases()[0]['monthly_hours_saved'], 5)
        self.assertEqual(self.cases()[0]['pillar'], 'Efficiency')

    def test_pillars_are_only_use_case_tags(self):
        with tracker.app.app_context():
            db = tracker.get_db()
            db.execute('INSERT INTO node_pillars VALUES (?, ?)', (self.node_id, self.pillar_id))
            db.commit()
        self.client.post('/api/use-cases', json=self.data)
        self.assertIsNone(self.cases()[0]['pillar'])
        self.assertEqual(self.client.get('/api/bootstrap?pillar=Efficiency').get_json()['useCases'], [])
        self.assertNotIn('pillars', self.client.get('/api/bootstrap').get_json()['nodes'][0])
        self.login()
        created = self.client.post('/api/nodes', json={'name': 'New', 'type': 'process', 'pillar_ids': [self.pillar_id]}).get_json()['id']
        with tracker.app.app_context():
            self.assertEqual(tracker.get_db().execute('SELECT count(*) FROM node_pillars WHERE node_id = ?', (created,)).fetchone()[0], 0)

    def test_separate_pillar_upload_and_hierarchy(self):
        def upload_pillars(content):
            return self.client.post('/api/pillars/import', data={'file': (io.BytesIO(content.encode()), 'pillars.csv')})
        self.assertEqual(upload_pillars('Pillar,Description\nValue,Outcomes\n').status_code, 401)
        self.login()
        self.assertEqual(upload_pillars('Pillar,Description\nValue,Outcomes\n').get_json()['imported'], 1)
        self.assertEqual(upload_pillars('Pillar,Description\nValid,Okay\n,Missing name\n').status_code, 400)
        result = self.client.post('/api/hierarchy/import', data={'file': (io.BytesIO(b'Process,Sub-process,Task,Pillar\nFinance,Review,Check,Never imported\n'), 'hierarchy.csv'), 'replace': 'true'})
        self.assertEqual(result.status_code, 200)
        payload = self.client.get('/api/bootstrap').get_json()
        self.assertEqual({p['name'] for p in payload['pillars']}, {'Efficiency', 'Value'})
        self.assertEqual(len(payload['nodes']), 3)
        with tracker.app.app_context():
            self.assertEqual(tracker.get_db().execute('SELECT count(*) FROM node_pillars').fetchone()[0], 0)

    def test_bulk_named_hierarchy_and_atomic_mismatch(self):
        with tracker.app.app_context():
            db = tracker.get_db()
            sub = db.execute("INSERT INTO nodes (name, type, parent_id) VALUES ('Review', 'subprocess', ?)", (self.node_id,)).lastrowid
            task = db.execute("INSERT INTO nodes (name, type, parent_id) VALUES ('Triage', 'task', ?)", (sub,)).lastrowid
            db.commit()
        row = {'Process': 'Support', 'Sub-process': 'Review', 'Task': 'Triage', 'Use Case Title': 'Named import', 'Current Problem / Opportunity': 'Manual', 'Short Description': 'Sort', 'Contributor': 'Person', 'Type': 'AI', 'Status': 'Planned', 'Pillar': 'Efficiency'}
        self.assertEqual(self.upload([row], preview=True).get_json()['count'], 1)
        self.assertEqual(self.upload([row, dict(row, **{'Sub-process': 'Wrong'})]).status_code, 400)
        self.assertEqual(self.cases(), [])
        self.assertEqual(self.upload([row]).status_code, 200)
        self.assertEqual(self.cases()[0]['node_id'], task)
        self.assertEqual(self.cases()[0]['pillar'], 'Efficiency')

    def test_migrate_old_schema(self):
        legacy_path = Path(self.directory.name) / 'legacy.sqlite3'
        with closing(sqlite3.connect(legacy_path)) as db:
            db.execute('CREATE TABLE use_cases (id INTEGER PRIMARY KEY, node_id INTEGER, title TEXT, problem_statement TEXT, use_case_type TEXT, short_description TEXT, status TEXT, contributor TEXT, created_date TEXT, updated_date TEXT, effort_hours REAL, cost_per_run REAL, frequency_per_month REAL, savings_percent REAL)')
            db.execute("INSERT INTO use_cases VALUES (1, 1, 'Legacy', 'Pain', 'AI', 'Description', 'Built', 'Person', '2026-01-01', '2026-01-01', 2, 100, 10, 50)")
            db.commit()
        with patch.object(tracker, 'DB_PATH', legacy_path), tracker.app.app_context():
            tracker.init_db()
            db = tracker.get_db()
            db.execute("INSERT INTO nodes (id, name, type) VALUES (1, 'Legacy process', 'process')")
            db.commit()
            with tracker.app.test_request_context('/'):
                case = tracker.filtered_use_cases()[0]
                self.assertEqual(case['monthly_hours_saved'], 10)
                self.assertTrue(case['cost_provided'])
                self.assertEqual(case['effort_unit'], 'Hours')

    def test_all_setup_routes_require_admin_and_logout_revokes_access(self):
        for method, url in [('post', '/api/nodes'), ('put', '/api/nodes/1'), ('delete', '/api/nodes/1'),
                            ('post', '/api/pillars'), ('put', '/api/pillars/1'), ('delete', '/api/pillars/1'),
                            ('post', '/api/pillars/import'), ('get', '/api/pillars/template'), ('post', '/api/hierarchy/import')]:
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url).status_code, 401)
        self.login()
        self.assertEqual(self.client.get('/api/bootstrap').get_json()['isAdmin'], True)
        self.assertEqual(self.client.post('/admin/logout').status_code, 200)
        self.assertEqual(self.client.post('/api/nodes', json={'name': 'New', 'type': 'process'}).status_code, 401)

    def test_admin_configuration_and_malformed_login(self):
        with patch.dict(os.environ, {'FAST_ADMIN_ID': '', 'FAST_ADMIN_PASSWORD_HASH': ''}):
            self.assertEqual(self.client.post('/admin/login', json={}).status_code, 503)
        with patch.dict(os.environ, {'FAST_ADMIN_ID': 'a', 'FAST_ADMIN_PASSWORD_HASH': generate_password_hash('test-password')}):
            self.assertEqual(self.client.post('/admin/login', json=['not an object']).status_code, 400)

    def test_valid_hierarchy_crud_and_invalid_parent_rejection(self):
        self.login()
        for payload in [{'name': '', 'type': 'process'}, {'name': 'Bad root', 'type': 'process', 'parent_id': self.node_id},
                        {'name': 'Bad sub', 'type': 'subprocess'}, {'name': 'Bad task', 'type': 'task', 'parent_id': self.node_id}]:
            self.assertEqual(self.client.post('/api/nodes', json=payload).status_code, 400)
        sub = self.client.post('/api/nodes', json={'name': 'Review', 'type': 'subprocess', 'parent_id': self.node_id}).get_json()['id']
        task = self.client.post('/api/nodes', json={'name': 'Check', 'type': 'task', 'parent_id': sub}).get_json()['id']
        self.assertEqual(self.client.put(f'/api/nodes/{sub}', json={'name': 'Review', 'parent_id': task}).status_code, 400)
        self.assertEqual(self.client.put(f'/api/nodes/{sub}', json={'name': 'Renamed', 'parent_id': self.node_id}).status_code, 200)
        self.assertEqual(self.client.post('/api/nodes', json={'name': 'renamed', 'type': 'subprocess', 'parent_id': self.node_id}).status_code, 400)
        self.assertEqual(self.client.put(f'/api/nodes/{task}', json={'name': 'Check', 'type': 'process'}).status_code, 400)
        self.assertEqual(self.client.get('/api/bootstrap').status_code, 200)
        self.assertEqual(self.client.delete(f'/api/nodes/{sub}').status_code, 200)
        self.assertEqual(self.client.put(f'/api/nodes/{task}', json={}).status_code, 404)

    def test_pillar_validation_and_delete_preserves_use_cases(self):
        self.login()
        self.assertEqual(self.client.post('/api/pillars', json={'name': ''}).status_code, 400)
        self.assertEqual(self.client.post('/api/pillars', json={'name': 'efficiency'}).status_code, 400)
        self.assertEqual(self.client.post('/api/pillars', json={'name': 'Value'}).status_code, 200)
        self.assertEqual(self.client.put(f'/api/pillars/{self.pillar_id}', json={'name': 'Value'}).status_code, 400)
        self.client.post('/api/use-cases', json=dict(self.data, pillar_id=self.pillar_id))
        self.assertEqual(self.client.delete(f'/api/pillars/{self.pillar_id}').status_code, 200)
        self.assertEqual(len(self.cases()), 1)
        self.assertIsNone(self.cases()[0]['pillar_id'])
        self.assertEqual(self.client.delete(f'/api/pillars/{self.pillar_id}').status_code, 404)

    def test_use_case_delete_and_missing_record(self):
        case_id = self.client.post('/api/use-cases', json=self.data).get_json()['id']
        self.assertEqual(self.client.delete(f'/api/use-cases/{case_id}').status_code, 200)
        self.assertEqual(self.cases(), [])
        self.assertEqual(self.client.put(f'/api/use-cases/{case_id}', json=self.data).status_code, 404)

    def test_numeric_overflow_and_invalid_dates(self):
        for fields in [dict(node_id=float('inf')), dict(pillar_id=10**100), dict(created_date='invalid'),
                       dict(effort_value=1e308, frequency_per_month=1e308), dict(cost_per_run=1e308, frequency_per_month=1e308)]:
            self.assertEqual(self.client.post('/api/use-cases', json=dict(self.data, **fields)).status_code, 400)
        self.assertEqual(self.cases(), [])

    def test_multiline_csv_and_bad_files(self):
        row = {'Process': 'Support', 'Use Case Title': 'Multiline', 'Current Problem / Opportunity': 'First line\nSecond line',
               'Short Description': 'Comma, and quotes "remain"', 'Contributor': 'Person', 'Type': 'AI', 'Status': 'Planned'}
        self.assertEqual(self.upload([row]).status_code, 200)
        self.assertEqual(self.cases()[0]['problem_statement'], row['Current Problem / Opportunity'])
        result = self.client.post('/api/use-cases/import', data={'file': (io.BytesIO(b'not an Excel file'), 'bad.xlsx')})
        self.assertEqual(result.status_code, 400)
        self.assertEqual(len(self.cases()), 1)

    def test_export_is_literal_and_works_without_records(self):
        self.assertEqual(load_workbook(io.BytesIO(self.client.get('/export').data)).active.max_row, 1)
        self.client.post('/api/use-cases', json=dict(self.data, title='=SUM(1,2)'))
        sheet = load_workbook(io.BytesIO(self.client.get('/export').data), data_only=False).active
        index = [c.value for c in sheet[1]].index('Use Case Title') + 1
        self.assertEqual(sheet.cell(2, index).data_type, 's')
        self.assertEqual(sheet.cell(2, index).value, '=SUM(1,2)')

    def test_bulk_import_row_limit(self):
        row = {'Node ID': self.node_id, 'Use Case Title': 'Volume check', 'Current Problem / Opportunity': 'Manual',
               'Short Description': 'Automate', 'Type': 'AI', 'Status': 'Built', 'Contributor': 'Person'}
        self.assertEqual(self.upload([row] * 5001).status_code, 400)
        self.assertEqual(self.cases(), [])
        result = self.upload([row] * 5000)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()['imported'], 5000)
        self.assertEqual(len(self.cases()), 5000)

    def test_production_startup_guards_and_cookie_flags(self):
        env = dict(os.environ)
        for key in ('FLASK_DEBUG', 'FAST_SECRET_KEY'):
            env.pop(key, None)
        failed = subprocess.run([sys.executable, '-c', 'import app'], cwd=tracker.BASE_DIR, env=env, capture_output=True, text=True, timeout=15)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn('FAST_SECRET_KEY', failed.stderr)
        env['FAST_SECRET_KEY'] = 'test-only-production-session-key'
        result = subprocess.run([sys.executable, '-c', "import app; print(app.app.config['SESSION_COOKIE_SECURE'], app.app.config['SESSION_COOKIE_HTTPONLY'], app.app.config['SESSION_COOKIE_SAMESITE'])"], cwd=tracker.BASE_DIR, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'True True Lax')


if __name__ == '__main__':
    unittest.main()
