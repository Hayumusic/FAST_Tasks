"""Run the browser suite against disposable data on loopback port 5003."""
import os
import secrets
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['FLASK_DEBUG'] = 'true'
os.environ['FAST_SECRET_KEY'] = secrets.token_urlsafe(48)

from werkzeug.security import generate_password_hash
import app as tracker

os.environ['FAST_ADMIN_ID'] = 'qa-admin'
os.environ['FAST_ADMIN_PASSWORD_HASH'] = generate_password_hash('qa-only-disposable-test')


def main():
    with tempfile.TemporaryDirectory(prefix='fast-qa-') as directory:
        tracker.DB_PATH = Path(directory) / 'qa.sqlite3'
        with tracker.app.app_context():
            tracker.init_db()
            db = tracker.get_db()
            for name in ['Portfolio Management', 'Application Support', 'Integration Management']:
                process = db.execute("INSERT INTO nodes (name, type) VALUES (?, 'process')", (name,)).lastrowid
                sub = db.execute("INSERT INTO nodes (name, type, parent_id) VALUES ('Review', 'subprocess', ?)", (process,)).lastrowid
                task = db.execute("INSERT INTO nodes (name, type, parent_id) VALUES ('Assess application records and ownership', 'task', ?)", (sub,)).lastrowid
                if name == 'Portfolio Management':
                    for title, extra in [('Inventory assistant', {}), ('Owner mapping', {'cost_per_run': 100}), ('Zero cost review', {'cost_per_run': 0})]:
                        tracker.insert_use_case(tracker.validated_use_case(dict(node_id=task, title=title,
                            problem_statement='Manual reconciliation across multiple systems.',
                            short_description='Classify records and reconcile application ownership.',
                            contributor='Existing Contributor', use_case_type='AI', status='Built',
                            effort_value=30, effort_unit='Minutes', frequency_per_month=20, savings_percent=80,
                            output_type='GPT', app_tags='SAP, ServiceNow', tool_url='https://example.com/tool', **extra)))
            db.execute("INSERT INTO pillars (name) VALUES ('Efficiency')")
            db.commit()

        @tracker.app.get('/__qa__/info')
        def info():
            return {'disposable_qa': True}

        tracker.app.run(host='127.0.0.1', port=5003, debug=False, use_reloader=False)


if __name__ == '__main__':
    main()
