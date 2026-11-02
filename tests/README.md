# FAST Checks

Run backend tests from the repository root:

```sh
python3 -m unittest -v test_app
python3 -m py_compile app.py configure_admin.py wsgi.py tests/qa_server.py
```

The backend suite uses temporary databases. It covers migrations, CRUD, invalid
hierarchy relationships, all admin-only endpoints, login/logout, calculation
validation, imports/exports, CSV line breaks, literal Excel text, the 5000-row import
limit, and production startup/cookie configuration.

For browser checks, start `python3 tests/qa_server.py` in a separate terminal, then
run `node tests/browser_smoke.cjs` with Playwright available to Node (set `NODE_PATH`
to the bundled packages directory when using the Codex runtime). By default the
suite uses installed macOS Chrome; set `FAST_CHROME_PATH` for another Chromium
executable. Screenshots are saved as `fast-qa-*.png` in the OS temporary directory.

The QA server binds only to loopback port 5003, creates a disposable database and
provides a test-only account. The browser script checks the QA marker before making
any changes and refuses to run against the normal preview app on port 5001. Restart
the QA server before rerunning the suite so fixtures are fresh. Stop it after testing.

The browser suite checks navigation, boards, highlights, modal keyboard focus,
contributors, savings, registry dropdowns, column resizing/persistence, imports,
downloads, Setup validation, safe text rendering, and 390/768/1440-pixel layouts.
It also checks form dates around midnight in Asia/Kolkata. Expected rejected-input
responses (400/401) and the verified download handoff are distinguished from
unexpected browser or server errors.

These checks use Chromium and local test servers. They do not replace testing the
hosted environment, a full security assessment, a sustained concurrency/load test,
or opening the generated workbook in desktop Excel to validate its dropdown UX.
