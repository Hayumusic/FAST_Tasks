const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const os = require('node:os');

const base = 'http://127.0.0.1:5003';
const screenshots = (name) => path.join(os.tmpdir(), `fast-qa-${name}.png`);

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.FAST_CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
  try {
    const context = await browser.newContext({viewport: {width: 1440, height: 1050}, timezoneId: 'Asia/Kolkata'});
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', response => { if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`); });
    page.on('requestfailed', request => {
      // Chromium reports an attachment handoff as an aborted navigation.
      if (request.url() === base + '/api/use-cases/template' && request.failure()?.errorText === 'net::ERR_ABORTED') return;
      errors.push(request.failure()?.errorText + ' ' + request.url());
    });
    page.on('console', message => {
      if (message.type() === 'error' && !/Failed to load resource.*status of (400|401)/.test(message.text())) errors.push(message.text());
    });
    const marker = await page.request.get(base + '/__qa__/info');
    assert.equal((await marker.json()).disposable_qa, true, 'Refuse to test against real application data');
    await page.addInitScript(() => localStorage.setItem('fast-column-widths', 'null'));
    await page.goto(base);
    await page.waitForSelector('.metric-card');
    assert.match(await page.title(), /FAST/);
    assert.equal(await page.locator('#dashboard').isVisible(), true);
    await page.locator('.concentration-topic summary').click();
    assert.equal(await page.locator('.topic-copy:visible').count(), 3);
    assert.match(await page.locator('.topic-case').filter({hasText: 'Owner mapping'}).innerText(), /\$1,600\.00 USD cost saved/);
    assert.match(await page.locator('.topic-case').filter({hasText: 'Inventory assistant'}).innerText(), /Cost savings: not provided/);
    await page.locator('.topic-copy p').first().evaluate(el => {
      el.textContent = 'A long use case description that must wrap without shifting the status or savings columns. '.repeat(5);
    });
    const alignment = await page.locator('.topic-case').evaluateAll(rows => rows.map(row => ({
      status: row.querySelector(':scope > span').getBoundingClientRect().left,
      savings: row.querySelector('.topic-savings').getBoundingClientRect().left,
      titleTop: row.querySelector('.topic-copy').getBoundingClientRect().top,
      statusTop: row.querySelector(':scope > span').getBoundingClientRect().top,
    })));
    assert.equal(new Set(alignment.map(row => row.status)).size, 1);
    assert.equal(new Set(alignment.map(row => row.savings)).size, 1);
    assert.ok(alignment.every(row => Math.abs(row.titleTop - row.statusTop) < 6));
    assert.match(await page.locator('.metric-currency').first().innerText(), /\$[\d,.]+\s+Monthly Cost \(USD\)/i);
    const metricFonts = await page.locator('.metric-card strong').evaluateAll(items => items.map(item => {
      const style = getComputedStyle(item);
      return [style.fontFamily, style.fontSize, style.fontWeight, style.lineHeight].join('|');
    }));
    assert.equal(new Set(metricFonts).size, 1, 'All metric values must share the same typography');
    assert.ok(await page.locator('.metric-currency strong').evaluateAll(items => items.every(item =>
      item.getBoundingClientRect().height <= parseFloat(getComputedStyle(item).lineHeight) + 1
    )), 'Currency amounts must fit on one line');
    await page.screenshot({path: screenshots('dashboard')});

    await page.locator('.section-tabs [data-section-target="explorer"] .nav-icon').click();
    assert.equal(await page.locator('#explorer').isVisible(), true);
    assert.equal(await page.locator('.process-column').count(), 3);
    const chainColors = await page.locator('.process-column').evaluateAll(items => items.map(el => el.style.getPropertyValue('--chain-accent')));
    assert.equal(new Set(chainColors).size, 3);
    assert.equal(await page.locator('.board-subprocess:visible').count(), 0);
    await page.getByRole('button', {name: 'Expand All', exact: true}).click();
    assert.equal(await page.locator('.task-chip:visible').count(), 3);
    await page.locator('.board-process .board-node-name').filter({hasText: 'Portfolio Management'}).click();
    assert.equal(await page.locator('#detail-panel .case-card').count(), 3);
    await page.screenshot({path: screenshots('board')});
    await page.locator('#close-detail-panel').click();
    assert.equal(await page.locator('#detail-panel').isVisible(), false);
    await page.locator('#populated-only').check();
    assert.equal(await page.locator('.process-column').count(), 1);
    await page.locator('#populated-only').uncheck();
    await page.getByRole('button', {name: 'Collapse All', exact: true}).click();
    assert.equal(await page.locator('.board-subprocess:visible').count(), 0);

    await page.locator('#add-usecase-from-explorer').click();
    const form = page.locator('#usecase-form');
    assert.equal(await form.locator('[name="title"]').evaluate(el => el === document.activeElement), true);
    assert.equal(await page.locator('.app-frame').evaluate(el => el.inert), true);
    await form.locator('[type="submit"]').focus();
    await page.keyboard.press('Tab');
    assert.equal(await form.locator('.btn-close').evaluate(el => el === document.activeElement), true);
    await page.keyboard.press('Shift+Tab');
    assert.equal(await form.locator('[type="submit"]').evaluate(el => el === document.activeElement), true);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#add-usecase-from-explorer').evaluate(el => el === document.activeElement), true);
    await page.locator('#add-usecase-from-explorer').click();
    await form.locator('[name="title"]').fill('QA saved use case');
    await form.locator('[name="process_id"]').selectOption({label: 'Application Support'});
    await form.locator('[name="subprocess_id"]').selectOption({label: 'Review'});
    await form.locator('[name="task_id"]').selectOption({label: 'Assess application records and ownership'});
    await form.locator('[name="contributor_choice"]').selectOption('__new__');
    await form.locator('[name="contributor_choice"]').selectOption('Existing Contributor');
    assert.equal(await form.locator('[name="new_contributor"]').isDisabled(), true);
    await form.locator('[name="effort_value"]').fill('2');
    await form.locator('[name="effort_unit"]').selectOption('Hours');
    await form.locator('[name="cost_per_run"]').fill('100');
    assert.equal(await page.locator('[data-estimate="run-hours"]').innerText(), '2 h');
    assert.equal(await page.locator('[data-estimate="monthly-hours"]').innerText(), 'Enter monthly frequency');
    await form.locator('[name="frequency_per_month"]').fill('10');
    await form.locator('[name="savings_percent"]').fill('50');
    assert.equal(await page.locator('[data-estimate="monthly-hours"]').innerText(), '10 h');
    await form.locator('[name="effort_unit"]').selectOption('Minutes');
    await form.locator('[name="effort_value"]').fill('30');
    assert.equal(await page.locator('[data-estimate="monthly-hours"]').innerText(), '2.5 h');
    assert.equal(await page.locator('[data-estimate="monthly-cost"]').innerText(), '$500.00 USD');
    await form.locator('[name="pillar_id"]').selectOption({label: 'Efficiency'});
    await form.locator('[name="app_tags"]').fill('SAP HANA, Workday');
    await form.locator('[name="output_type"]').selectOption('Web app');
    await form.locator('[name="tool_url"]').fill('https://example.com/qa');
    await form.locator('[name="problem_statement"]').fill('Pain point stays separate');
    await form.locator('[name="short_description"]').fill('Detailed use case description.');
    await page.locator('.savings-section').scrollIntoViewIfNeeded();
    await page.screenshot({path: screenshots('form')});
    await form.getByRole('button', {name: 'Save', exact: true}).click();
    await page.waitForSelector('#useCaseModal', {state: 'hidden'});
    let payload = (await (await page.request.get(base + '/api/bootstrap')).json());
    let saved = payload.useCases.find(uc => uc.title === 'QA saved use case');
    assert.equal(saved.contributor, 'Existing Contributor');
    assert.equal(saved.monthly_hours_saved, 2.5);
    assert.equal(saved.estimated_monthly_savings, 500);
    await page.locator('.board-process .board-node-name').filter({hasText: 'Application Support'}).click();
    await page.locator('#detail-panel .edit-usecase').click();
    await form.locator('[name="contributor_choice"]').selectOption('__new__');
    await form.locator('[name="new_contributor"]').fill('New Contributor');
    await form.locator('[name="cost_per_run"]').fill('');
    await form.getByRole('button', {name: 'Save', exact: true}).click();
    await page.waitForSelector('#useCaseModal', {state: 'hidden'});
    payload = (await (await page.request.get(base + '/api/bootstrap')).json());
    saved = payload.useCases.find(uc => uc.title === 'QA saved use case');
    assert.equal(saved.contributor, 'New Contributor');
    assert.equal(saved.cost_provided, 0);
    await page.getByRole('button', {name: 'Home - Dashboard', exact: true}).click();
    assert.equal(await page.locator('#dashboard').isVisible(), true);

    await page.locator('.section-tabs [data-section-target="usecases"]').click();
    assert.equal(await page.locator('#usecases .edit-usecase, #usecases #bulk-upload-open').count(), 0);
    assert.equal(await page.locator('#usecase-table .table-filter-row input').count(), 0);
    assert.equal(await page.locator('#usecase-table .table-filter-row select').count(), 18);
    const filter = key => page.locator(`[data-table-filter="${key}"]`);
    await filter('title').selectOption('QA saved use case');
    assert.match(await page.locator('#registry-count').innerText(), /1 of 4/);
    assert.equal(await page.locator('#usecase-table tbody tr td').nth(0).innerText(), 'QA saved use case');
    assert.equal(await page.locator('#usecase-table tbody tr td').nth(1).innerText(), 'Pain point stays separate');
    await page.locator('#reset-registry-filters').click();
    await filter('app_tags').selectOption('SAP');
    assert.match(await page.locator('#registry-count').innerText(), /3 of 4/);
    await page.locator('#reset-registry-filters').click();
    await filter('estimated_monthly_savings').selectOption('__fast_missing__');
    assert.match(await page.locator('#registry-count').innerText(), /2 of 4/);
    await page.locator('#reset-registry-filters').click();
    await filter('estimated_monthly_savings').selectOption('0');
    assert.match(await page.locator('#registry-count').innerText(), /1 of 4/);
    await page.locator('#reset-registry-filters').click();
    await page.locator('#global-search').fill('reconcile');
    assert.match(await page.locator('#registry-count').innerText(), /3 of 4/);
    await page.locator('#reset-registry-filters').click();
    const resizer = page.locator('[data-resize-column="title"]');
    await resizer.focus(); await page.keyboard.press('ArrowRight');
    assert.equal(await page.locator('col[data-column="title"]').evaluate(el => el.style.width), '270px');
    const reopened = await page.context().newPage();
    await reopened.goto(base);
    await reopened.waitForSelector('.metric-card');
    assert.equal(await reopened.locator('col[data-column="title"]').evaluate(el => el.style.width), '270px');
    await reopened.close();
    await page.locator('[data-sort-column="monthly_hours_saved"]').click();
    assert.match(await page.locator('#usecase-table tbody tr').first().innerText(), /8 h/);
    await page.screenshot({path: screenshots('registry')});

    await page.locator('.section-tabs [data-section-target="explorer"]').click();
    const downloadPromise = page.waitForEvent('download');
    await page.locator('#explorer a[href="/api/use-cases/template"]').click();
    const download = await downloadPromise;
    assert.match(download.suggestedFilename(), /Template.xlsx/);
    assert.equal(await download.failure(), null);
    await page.locator('#bulk-upload-open').click();
    const file = page.locator('#bulk-upload-form [name="file"]');
    await file.setInputFiles({name: 'bad.csv', mimeType: 'text/csv', buffer: Buffer.from('Process,Use Case Title\nUnknown,Missing fields\n')});
    await page.locator('#bulk-submit').click();
    await page.getByText('No rows imported.', {exact: false}).waitFor();
    await file.setInputFiles({name: 'good.csv', mimeType: 'text/csv', buffer: Buffer.from('Process,Sub-process,Task,Use Case Title,Current Problem / Opportunity,Short Description,Type,Status,Contributor,Effort Per Run,Effort Unit,Frequency / Month,Savings From Automation %\nApplication Support,Review,Assess application records and ownership,Bulk QA,Manual task,Automated routing,AI,Planned,New Contributor,30,Minutes,20,100\n')});
    await page.locator('#bulk-submit').click();
    await page.getByRole('button', {name: 'Import 1 Use Cases', exact: true}).waitFor();
    await page.locator('#bulk-submit').click();
    await page.getByText('1 use cases imported.', {exact: true}).waitFor();
    await page.locator('#bulkUploadModal .btn-close').click();

    await page.locator('.section-tabs [data-section-target="setup"]').click();
    await page.locator('#admin-login-form [name="admin_id"]').fill('qa-admin');
    await page.locator('#admin-login-form [name="password"]').fill('wrong');
    await page.getByRole('button', {name: 'Unlock Setup', exact: true}).click();
    await page.getByText('Invalid admin ID or password', {exact: true}).waitFor();
    await page.locator('#admin-login-form [name="password"]').fill('qa-only-disposable-test');
    await page.getByRole('button', {name: 'Unlock Setup', exact: true}).click();
    await page.waitForSelector('#setup.active');
    await page.locator('#add-node').click();
    const node = page.locator('#node-form');
    await node.locator('[name="name"]').fill('Review');
    await node.locator('[name="type"]').selectOption('subprocess');
    await node.locator('[name="parent_id"]').selectOption({label: 'Application Support'});
    await node.getByRole('button', {name: 'Save', exact: true}).click();
    await page.getByText('This hierarchy item already exists under the selected parent', {exact: true}).waitFor();
    await node.locator('[name="name"]').fill('Browser-created sub-process');
    await node.getByRole('button', {name: 'Save', exact: true}).click();
    await page.waitForSelector('#nodeModal', {state: 'hidden'});
    await page.locator('.setup-item').filter({hasText: 'Browser-created sub-process'}).getByRole('button', {name: 'Edit', exact: true}).click();
    assert.equal(await node.locator('[name="parent_id"]').inputValue(), '4');
    assert.equal(await node.locator('[name="type"]').isDisabled(), true);
    assert.equal(await node.locator('[name="pillar_ids"]').count(), 0);
    await node.locator('[name="name"]').fill('<img src=x onerror="window.qaXss=1">');
    await node.getByRole('button', {name: 'Save', exact: true}).click();
    await page.waitForSelector('#nodeModal', {state: 'hidden'});
    assert.equal(await page.evaluate(() => window.qaXss || 0), 0);
    assert.equal(await page.locator('#setup-nodes img').count(), 0);
    await page.locator('#add-pillar').click();
    const pillar = page.locator('#pillar-form');
    await pillar.locator('[name="name"]').fill('Efficiency');
    await pillar.getByRole('button', {name: 'Save', exact: true}).click();
    await page.getByText('A pillar with this name already exists', {exact: true}).waitFor();
    await page.keyboard.press('Escape');
    await page.locator('#pillar-file').setInputFiles({name: 'pillars.csv', mimeType: 'text/csv', buffer: Buffer.from('Pillar,Description\nValue,Outcomes\n')});
    await page.getByText('1 pillars added or updated.', {exact: true}).waitFor();
    await page.screenshot({path: screenshots('setup')});
    await page.locator('#admin-logout').click();
    await page.waitForSelector('#dashboard.active');
    assert.equal(await page.locator('#dashboard').isVisible(), true);

    for (const width of [390, 768, 1440]) {
      await page.setViewportSize({width, height: 900});
      for (const section of ['explorer', 'usecases', 'dashboard']) {
        await page.locator(`.section-tabs [data-section-target="${section}"]`).click();
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${section} overflow at ${width}`);
      }
      await page.locator('.section-tabs [data-section-target="explorer"]').click();
      await page.evaluate(() => scrollTo(0, 0));
      await page.screenshot({path: screenshots(`responsive-${width}`)});
    }
    const datePage = await context.newPage();
    await datePage.addInitScript(() => {
      const NativeDate = Date;
      globalThis.Date = class extends NativeDate {
        constructor(...args) { super(...(args.length ? args : ['2026-11-01T20:00:00Z'])); }
        static now() { return new NativeDate('2026-11-01T20:00:00Z').getTime(); }
      };
    });
    await datePage.goto(base);
    await datePage.locator('#add-usecase-dashboard').click();
    assert.equal(await datePage.locator('#usecase-form [name="created_date"]').inputValue(), '2026-11-02');
    await datePage.close();
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({passed: true, viewports: [390, 768, 1440], checks: ['navigation and home', 'board colours and collapse', 'detail panel', 'keyboard dialog focus', 'existing/new contributor', 'saved/preview hours and cost', '18 dropdowns', 'sorting and resizing', 'bulk validation/import', 'template download', 'admin gate/login/logout', 'Setup validation/editing', 'safe text rendering', 'pillar import', 'responsive overflow'], errors}, null, 2));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
