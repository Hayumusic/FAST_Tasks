# FAST Deployment Notes

This app is intentionally lightweight for low monthly data volume.

For the Build 2 release, start with [HOSTING_HANDOVER.md](HOSTING_HANDOVER.md).
It includes required settings, admin provisioning, data transfer, access boundaries,
backup/rollback steps, and hosted acceptance checks.

## Cost-effective AWS path

- Run the Flask app on a small AWS Lightsail instance.
- Use Gunicorn behind Nginx for production traffic.
- Keep SQLite on a persistent disk by setting `FAST_DB_PATH`.
- Enable Lightsail snapshots so the database is backed up.

Example environment:

```sh
FAST_DB_PATH=/opt/fast/data/fast_tracker.sqlite3
FLASK_DEBUG=false
PORT=8000
FAST_SECRET_KEY=<long-random-session-secret>
FAST_ADMIN_ID=<admin-id>
FAST_ADMIN_PASSWORD_HASH=<werkzeug-password-hash>
```

Start command:

```sh
gunicorn wsgi:app --bind 0.0.0.0:${PORT:-8000}
```

Health check:

```text
GET /healthz
```

## Backend deployment checklist

- Install dependencies with `pip install -r requirements.txt`.
- Run the start command from the repository root, where `app.py`, `wsgi.py`, `static/`, and `templates/` exist.
- Set `FLASK_DEBUG=false` in hosted environments.
- Set `PORT` to the platform-provided port, or default to `8000` with Gunicorn.
- Set `FAST_DB_PATH` to a persistent disk path if using SQLite.
- Set `FAST_SECRET_KEY` to a long random value so admin sessions remain secure. The app will not start with `FLASK_DEBUG=false` unless this is set.
- WSGI imports default to production mode even when `FLASK_DEBUG` is omitted and require `FAST_SECRET_KEY`. Direct `python3 app.py` runs default to local debug mode, using a random secret if no local configuration exists.
- Set `FAST_ADMIN_ID` and `FAST_ADMIN_PASSWORD_HASH` to enable Setup access.
- Do not commit or deploy `instance/fast_tracker.sqlite3`; the app creates an empty database on first start.
- Back up the SQLite file via Lightsail snapshots or a scheduled copy from the persistent disk.
- Use `/healthz` for load balancer or uptime checks.

Generate an admin password hash locally:

```sh
python3 -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('replace-with-admin-password'))"
```

Generate a session secret locally:

```sh
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Setup is admin-only. Dashboard, Process Explorer, Use Cases, and export remain open without login.

If starting from another directory, pass the app folder explicitly:

```sh
gunicorn --chdir /path/to/FAST_Tasks wsgi:app --bind 0.0.0.0:${PORT:-8000}
```

## More managed AWS path

For stricter production requirements, move the database to PostgreSQL on RDS and keep the Flask app on App Runner or Elastic Beanstalk. The current low-cost build keeps persistence isolated through `get_db()`, so the database layer can be migrated without changing the frontend workflows.

## Registry upgrade

Back up the SQLite database before deploying this version. Schema initialization adds
the application tags, optional pillar, output type, tool link, effort unit, and
cost-presence fields without replacing existing rows. Existing effort values remain
hours. For old records, a positive cost is treated as provided; a zero cost is treated
as unknown until explicitly saved in the new form.

Savings calculations:

- Monthly effort hours = effort per run (converted from minutes if needed) x monthly frequency.
- Monthly hours saved = monthly effort hours x savings percentage / 100.
- Monthly cost saved = equivalent current cost per run x monthly frequency x savings percentage / 100.
- Blank cost keeps hours savings available; no monetary saving is inferred from time alone.
- All costs and cost savings are in USD (US dollars). The app does not convert currencies or change existing stored amounts.

Process Explorer > Download Template / Bulk Upload provides an Excel template with
dependent Process, Sub-process and Task dropdowns, registration fields, allowed values,
and instructions. The hierarchy must already exist in Setup. Import validates the entire file before saving and offers a count
preview before confirmation. CSV is also supported. Imports append new use cases;
reimporting a previously imported file creates additional records. Use normal Edit
through the Process Explorer detail panel for updates. The register is display-only.
The ordinary Excel export can also be imported as new records. Files support up to 5000 data rows.

Contributor selections come from all saved contributor names. Choose Add new
contributor to introduce another name. Application names accept comma-separated tags.
The optional pillar selector tags only that use case; leaving it blank means no pillar.
Setup keeps the existing dependent hierarchy and has a separate pillar-list upload
(Pillar, Description columns). Hierarchy imports ignore pillar columns/sheets and do
not replace the pillar catalog. Legacy node-pillar associations remain in the database
for historical preservation but are no longer read or written by the app.

Register column widths are saved in the browser. Drag a column divider or focus it
and use left/right arrows. Reset Columns restores defaults. Savings columns support
numeric sorting. Process Explorer highlights branches with use cases and offers a
With use cases only filter. The side-by-side board retains its earlier layout with
per-value-chain accents and separate hierarchy-level colours. Parent detail panels
include descendant use cases. Effort Concentration keeps the earlier summary rows;
click a row to expand or collapse its use-case topics.
Expanded topics show the use-case title, description, hours saved and cost saved.
Process Explorer use-case cards also show both savings measures. Missing cost is
labelled as not provided; an explicit zero cost is displayed as zero savings.
All register column filters are dropdowns populated from saved values. Application
filters select individual tags, and monetary filters distinguish missing cost from
zero. The top-level search remains available separately from the column filters.

The use-case form offers saved contributors or Add new contributor. The new-name
field is disabled when a saved name is selected. Savings previews sit beside the
numeric inputs and update for both minutes and hours. Cost is the total manual cost
per run (not an hourly rate). Per-run savings can be previewed without frequency;
monthly savings require the monthly frequency. An explicit 0% savings is retained
and produces zero savings, including when editing an older record.

Run backend regression checks with `python3 -m unittest -v test_app`.
See `tests/README.md` for the isolated browser suite and its test coverage/limits.

## Local admin testing

Run `python3 configure_admin.py --id haythi` and choose a password with at least
12 characters. Alternatively use `--generate-password` to generate and display one.
This stores only the password hash and a random session secret in the ignored
`instance/local_admin.json` file, restricted to the local OS user. Restart
`python3 app.py` to apply it, then click Setup and enter the chosen credentials.

This file is loaded only by direct local `app.py` debug runs. Existing environment
variables take precedence. Production/Gunicorn continues to use the environment
variables documented above; local credentials are never shipped or committed.
