# FAST Build 2 Hosting Handover

Prepared: 2026-11-02. Deploy from `codex/registry-upgrade-2026-10-30`, using the
specific release commit supplied with this handover. Do not deploy the original
`main` branch or merge Build 2 into it without the owner's approval.

## Required hosting settings

| Setting | Required value / purpose |
| --- | --- |
| `FLASK_DEBUG` | `false` |
| `FAST_SECRET_KEY` | Long random secret, kept stable across restarts and releases |
| `FAST_ADMIN_ID` | Admin ID agreed with the owner; not necessarily an email |
| `FAST_ADMIN_PASSWORD_HASH` | Werkzeug hash of a new password agreed with the owner |
| `FAST_DB_PATH` | Absolute writable path on persistent storage, e.g. `/opt/fast/data/fast_tracker.sqlite3` |
| `PORT` | Hosting platform's port; example below defaults to `8000` |

Store secrets in the hosting platform's secret settings, never in Git, email or
container images. Set the hash as a literal value: password hashes contain `$`
characters that must not be expanded by a shell. Provision one configured Setup
admin account; this build does not include a multi-admin account-management screen.

Generate the password hash using a hidden prompt (after installing dependencies):

```sh
python3 -c "import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass.getpass('New admin password: ')))"
```

Choose a unique password of at least 12 characters. Generate a separate session
secret:

```sh
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

The ignored `instance/local_admin.json` and `configure_admin.py` support local
development only. Gunicorn does not load that file. Configure production admin
settings explicitly; do not reuse development credentials. Changing the session
secret invalidates existing admin sessions.

## Hosting and startup

This build uses SQLite. Run a single app instance on a persistent disk; do not
deploy it to temporary storage or multiple independent replicas. Autoscaling or a
managed PostgreSQL service requires a database-layer change, not just a connection
setting. The SQLite file and its containing directory must be writable by the app
service user and must not be publicly downloadable.

From the repository root:

```sh
pip install -r requirements.txt
gunicorn wsgi:app --workers 1 --bind 0.0.0.0:${PORT:-8000}
```

Use a supervised service with automatic restart and logs. Terminate HTTPS at the
hosting platform or reverse proxy, redirect HTTP to HTTPS, and keep the app's port
private. Production admin cookies require HTTPS. Do not use `python3 app.py` as the
production start command. Configure the platform health check as `GET /healthz`.

## Existing data or fresh setup

Git contains source code, not the owner's database or uploaded entries. Agree
which data should be carried into the new deployment before starting it.

- Existing installation: stop writes, take a consistent SQLite backup, and retain
  the previous release and backup securely. Point the new release at the existing
  persistent database, or securely transfer a consistent copy to the new host.
- Fresh installation: the app creates an empty database. Log into Setup, upload
  the Process / Sub-process / Task hierarchy, and separately add or upload pillars.
  Register use cases manually or bulk upload through Process Explorer.
- Schema initialization adds the Build 2 fields without replacing existing rows.
  Old effort values remain hours. Old positive costs count as provided; legacy zero
  costs remain unknown until explicitly saved. All cost amounts are treated as USD;
  this release does not convert previously entered currencies.

Normal hierarchy uploads retain existing items and add missing ones. Omitting a row
does not delete it. Keep **Replace hierarchy and delete all use cases** unchecked
for routine updates: selecting it deletes the existing hierarchy and all use cases.
Pillars are a separate catalog and optional tags on individual use cases.

Use-case bulk uploads append, not update. Uploading the same file again creates
additional use cases. The use-case registry is display-only; add, edit and import
through Process Explorer. Uploaded spreadsheet contents are imported into SQLite;
the original upload is not retained as an ongoing configuration file.

## Access and security boundary

Setup login protects hierarchy and pillar administration. The rest of the app has
no user login: anyone who can reach it can view, export, add, edit and delete use
cases. Contributor names are labels, not verified identities or permissions.

Confirm this access model with the owner. For an internal registry, restrict access
at the network or hosting layer as appropriate. Broad internet exposure needs a
focused security review; application-level login rate limiting is not implemented.
Do not treat the completed functional checks as a security certification.

## Backups and rollback

Schedule consistent SQLite backups using its backup API, or pause writes before
taking a file backup. Do not rely on copying a live database file without a
consistency strategy. Keep backups separate from the active disk and test restore.

For a failed release, stop writes and preserve a backup of the failed deployment
before rollback. Restore the prior app release and, if needed, its matching
pre-upgrade database backup. A database restore loses entries created after that
backup; obtain owner approval. Switching Git commits alone does not restore data.
The original pre-Build-2 code reference is recorded in `VERSION_HISTORY.md`.

## Hosted acceptance checklist

- `/healthz` returns success, and the public HTTPS URL loads without browser errors.
- Setup rejects incorrect credentials, accepts the configured admin, and locks
  again after Logout. Test from the actual HTTPS URL, not a local HTTP connection.
- Existing hierarchy and use-case counts match the agreed starting dataset.
- Add and edit a test use case using an existing contributor and a new contributor.
- Confirm optional pillar, application tags, output type and tool link save correctly.
- Check 30 minutes/run, 20 runs/month, 80% savings: 8 hours saved/month.
- With USD 100 manual cost/run, the same example saves USD 1,600/month.
- Blank cost retains hours-only savings; explicit zero is displayed as zero cost.
- Check hierarchy, pillar and use-case imports using disposable test records, plus
  Excel export, registry dropdowns and mobile layouts.
- Restart the app and confirm records persist; verify a backup can be restored in
  a separate test environment.
- Confirm secrets and local databases are absent from the published repository.

The local backend suite currently has 22 passing tests. Browser checks passed at
390, 768 and 1440 pixels, including typography and column alignment. These do not
replace hosted acceptance, sustained load testing or a full security assessment.
See `tests/README.md` for reproducible checks and `DEPLOYMENT.md` for further detail.
