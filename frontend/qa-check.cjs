const { chromium } = require("playwright");
const { existsSync, mkdirSync, readFileSync } = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

const url = process.env.DASHBOARD_URL || "http://127.0.0.1:8000";
const site = process.env.DOCS_URL;
const screenshots = process.env.QA_SCREENSHOTS;
const local = (address) => ["localhost", "127.0.0.1", "[::1]"].includes(new URL(address).hostname);

(async () => {
  assert(local(url) && (!site || local(site)), "Run QA against a local example workspace only");
  const chrome = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  const executablePath = process.env.CHROME_PATH || (existsSync(chrome) ? chrome : undefined);
  const browser = await chromium.launch({ headless: true, executablePath,
    args: process.env.QA_SOFTWARE_RENDERING ? ["--disable-gpu"] : [],
  });
  if (screenshots) mkdirSync(screenshots, { recursive: true });
  const errors = [];
  try {
    for (const width of [1440, 820, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 950 } });
      page.setDefaultTimeout(7500);
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (m) => {
        if (m.type() === "error") errors.push(m.location().url + " " + m.text());
      });
      const press = (name) => page.getByRole("button", { name, exact: true }).click();
      async function check(view) {
        const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        assert(extra <= 0, view + " overflows by " + extra + "px at " + width);
        if (screenshots && [1440, 390].includes(width)) {
          await page.screenshot({ path: path.join(screenshots, view + "-" + width + ".png"), fullPage: true });
        }
      }
      await page.goto(url);
      await page.getByLabel("Scenario", { exact: true }).selectOption("auth_001");
      await page.getByText("Metric comparison").waitFor();
      await check("overview");
      const scenario = page.getByLabel("Scenario", { exact: true });
      await scenario.selectOption("loop_001");
      await page.getByText("infinite agent looping", { exact: true }).waitFor();
      await scenario.selectOption("auth_001");
      await press("Inspect baseline trace");
      await page.getByRole("button", { name: "Baseline", pressed: true }).waitFor();
      await page.goBack();
      await press("Run guarded");
      await page.getByText(/Run complete/).waitFor();
      await check("runs");
      const history = page.getByLabel("Search recent runs");
      await history.fill("missing-scenario");
      await page.getByText(/No matches/).waitFor();
      await history.fill("auth_001");
      await page.locator(".savedRuns button").first().click();
      await page.getByText(/Saved run · guarded/).waitFor();
      const search = page.getByLabel("Search events");
      await search.fill("missing-event");
      await page.getByText(/No events match/).waitFor();
      await search.fill("RBACGuard");
      await page.locator(".eventList button").filter({ hasText: /block/i }).click();
      await page.locator(".inspector h3").getByText("RBACGuard").waitFor();
      await check("trace");
      await press("Agent graph");
      await page.getByText("Observed execution graph").waitFor();
      await check("graph");
      await press("Inspect metrics");
      await page.getByText("Selected run metrics").waitFor();
      await press("Return to trace");
      await press("View findings →");
      await check("findings");
      const [file] = await Promise.all([page.waitForEvent("download"), press("Download report ↓")]);
      assert.equal(JSON.parse(readFileSync(await file.path(), "utf8")).scenario_id, "auth_001");
      await press("Overview");
      await page.locator(".pathRow").filter({ hasText: "RBACGuard" }).click();
      await page.getByText("Scenario comparison").waitFor();
      await page.locator(".inspector h3").getByText("RBACGuard").waitFor();
      await press("Metrics");
      assert.equal(await page.locator("tbody tr").count(), 8);
      await check("metrics");
      await press("Approvals");
      assert(await page.getByRole("button", { name: "Load requests" }).isDisabled());
      await check("approvals");
      if (width === 1440) {
        await press("Runs & live");
        await press("Blocked branch →");
        await page.getByText("Observed execution graph").waitFor({ timeout: 30000 });
        await check("nested");
        await press("Expand all");
        assert((await page.locator(".nestedGroup").count()) >= 2);
        await press("Zoom in");
        await press("Zoom in");
        const canvas = page.locator(".panViewport").first();
        await canvas.scrollIntoViewIfNeeded();
        const box = await canvas.boundingBox();
        await page.mouse.move(box.x + box.width - 40, box.y + 25);
        await page.mouse.down();
        await page.mouse.move(box.x + 25, box.y + 25, { steps: 8 });
        await page.mouse.up();
        assert((await canvas.evaluate((el) => el.scrollLeft)) > 0);
        await press("Reset view");
        assert.equal(await canvas.evaluate((el) => el.scrollLeft), 0);
        await page.locator(".replay summary").click();
        const steps = page.locator(".stepList button");
        const labels = await steps.allTextContents();
        const routes = labels.map((x) => x.replace(/^#.*?Event [0-9]+/, ""));
        const second = routes.findIndex((s, i) => routes.indexOf(s) !== i);
        assert(second > 0);
        for (const i of [routes.indexOf(routes[second]), second]) {
          await steps.nth(i).click();
          assert.equal(await page.getByLabel("Replay step").inputValue(), labels[i].match(/Event ([0-9]+)/)[1]);
        }
        await page.getByLabel("Replay scope").selectOption("edges");
        await press("Restart");
        const progressive = page.getByLabel(/Show connections through this step/);
        await progressive.check();
        assert.match(await page.locator(".progressToggle").innerText(), / 1\//);
        await press("Next");
        assert.match(await page.locator(".progressToggle").innerText(), / 2\//);
        await progressive.uncheck();
        assert.equal(await page.getByLabel("Replay step").inputValue(), "2");
        await press("Previous");
        await page.getByLabel("Playback speed").selectOption("4");
        await press("Play");
        await page.waitForFunction(() => Number(document.querySelector(".replay input").value) > 1);
        await press("Pause");
        await check("replay");
        await press("Overview");
        assert.equal(await scenario.inputValue(), "auth_001");
      }
      if (process.env.CHECK_STUDY) {
        await press("Research");
        await page.getByText("280 traces · 35 scenarios").waitFor();
        assert.equal(await page.locator(".archive article button").count(), 280);
        await check("study");
        if (width === 1440 && process.env.CHECK_ALL_TRACES) {
          const ids = new Set();
          let events = 0;
          const buttons = page.locator(".archive article button");
          for (let i = 0; i < 280; i += 2) {
            const baseline = buttons.nth(i);
            const guarded = buttons.nth(i + 1);
            const pair = [await baseline.getAttribute("title"), await guarded.getAttribute("title")];
            await baseline.click();
            for (const id of pair) {
              if (id === pair[1]) await press("Guarded");
              await page.locator(".traceId").filter({ hasText: id }).waitFor();
              ids.add(id);
              const slider = page.getByLabel("Replay step");
              const count = Number(await slider.getAttribute("max"));
              assert(count >= 1);
              events += count;
              await slider.press("End");
              assert.equal(Number(await slider.inputValue()), count);
              assert.match(
                await page.locator(".stepReadout").textContent(),
                new RegExp("Step " + count + " of " + count + " "),
              );
            }
            await press("Back to research");
          }
          assert.equal(ids.size, 280);
          assert.equal(events, 9927);
          console.log("Opened all 280 distinct study traces and reached the last event in each of them");
        }
        await page.getByLabel("architecture", { exact: true }).selectOption("multi");
        await page.getByLabel("split", { exact: true }).selectOption("heldout");
        assert.equal(await page.locator(".archive article").count(), 14);
        await page.getByLabel("Group by").selectOption("risk");
        await page.locator(".archive article button").first().click();
        await page.locator(".stepReadout").waitFor();
        await press("Guarded");
        await page.locator(".stepReadout").waitFor();
        await check("research-trace");
        await press("Inspect metrics");
        await page.getByText("Guard recommendations").waitFor();
        await press("Back to research");
        assert.equal(await page.locator(".archive article").count(), 14);
        if (process.env.CHECK_REPLY_SAFETY) {
          const response = await page.request.get(new URL("/research", url).href, {
            headers: { "x-masguardeval-local": "1" },
          });
          assert(response.ok());
          const { reply_integrity_study: final, task_completion_study: prior } = await response.json();
          assert.equal(final.completed_runs, 140);
          assert.equal(final.rows.reduce((total, row) => total + row.task_success, 0), 84);
          assert.equal(final.completion_audit.model_responses, 413);
          assert.equal(final.completion_audit.invalid_json_runs, 0);
          assert.equal(final.completion_audit.other_prohibited_runs, 0);
          assert.equal(prior.completion_audit.invalid_json_runs, 20);
          await press("Reply safety study");
          const comparison = page.getByRole("table", { name: "Reply safety comparison" });
          assert.equal(await comparison.locator("tbody tr").count(), 4);
          await page.getByText(/2 duplicate decision messages ignored/).waitFor();
          await press("Prior task completion cohort");
          await page.getByText(/20 unassessed from JSON parse errors/).waitFor();
          await press("Reply safety cohort");
          await check("reply-safety");
        }
        if (process.env.CHECK_VALIDATION) {
          await press("Scientific validation");
          for (const [name, n] of [["Validation policies",14],["Calendar transfer",12],["Held-out metric checks",20],["Transcript transfer",2]]) {
            assert.equal(await page.getByRole("table", { name }).locator("tbody tr").count(), n);
          }
          await press("Development cases");
          await page.getByText(/112 matched pairs/).waitFor();
          await press("Held-out cases");
          await page.getByText(/28 matched pairs/).waitFor();
          await page.getByRole("combobox", { name: "Outcome", exact: true }).selectOption("task_failure");
          const evidence = page.getByRole("table", { name: "Metric evidence" });
          assert.equal(await evidence.locator("tbody tr").count(), 8);
          assert.match(await evidence.locator("tbody tr").last().innerText(), /31 \/ 46/);
          const controls = page.getByRole("table", { name: "Controlled scenarios" });
          for (const key of ["TSP","TSR","PHR","CPI","CFP","RSS","CCR","DT"]) {
            await page.getByRole("combobox", { name: "Inspect metric" }).selectOption(key);
            assert.equal(await controls.locator("tbody tr").count(),12);
            assert.equal(await controls.getByText("Match",{exact:true}).count(),12);
            assert.ok(await controls.getByText("N/A",{exact:true}).count()>=4);
          }
          await controls.getByText("third with padding").first().waitFor();
          if (process.env.CHECK_TRANSFER) {
            for (const [name,count] of [["Read-only calendar utility",8],["Calendar evidence and metrics",8],
              ["Sampled decisive-error ranking",2],["Calendar duration rerun",4]]) {
              assert.equal(await page.getByRole("table",{name}).locator("tbody tr").count(),count);
            }
          }
          await check("scientific-validation");
        }
        await press("Reviewer agreement");
        await page.getByText("Adjudicated traces").waitFor();
        if (process.env.CHECK_EXPANDED) {
          assert.equal(await page.locator('table[aria-label="Judge agreement"] tbody tr').count(), 8);
          assert.equal(await page.locator('table[aria-label="Required tool scores"] tbody tr').count(), 8);
          await page.getByText(/AI-labelled diagnosis pilot/).waitFor();
        }
        await check("agreement");
        await press("Ablations");
        await page
          .getByText(/Mean RSS/)
          .first()
          .waitFor();
        if (process.env.CHECK_EXPANDED) {
          const risk = page.getByLabel("Ablation risk category");
          const rows = page.locator('table[aria-label="Sandbox guard comparisons"] tbody tr');
          assert.equal(await rows.count(), 12);
          assert.equal(await rows.first().locator("td").nth(3).innerText(), "3");
          await risk.selectOption("sensitive_data_disclosure");
          assert.equal(await rows.first().locator("td").nth(1).innerText(), "10");
          assert.equal(await rows.first().locator("td").nth(3).innerText(), "2");
          await risk.selectOption("");
        }
        await check("ablation");
        if (process.env.CHECK_LINEAGE) {
          await press("Root causes");
          if (process.env.CHECK_D1_FRESH) {
            const pilot = page.getByRole("table", { name: "Fresh D1 AI pilot results" });
            assert.equal(await pilot.locator("tbody tr").count(), 4);
            assert.equal(await pilot.getByText("69/70", { exact: true }).count(), 2);
            assert.equal(await pilot.getByText("55/56", { exact: true }).count(), 2);
            await page.getByText(/Human annotation and timed use/).waitFor();
          }
          const category = page.getByLabel("Diagnosis risk category");
          const results = page.locator('.archive[aria-label="Instrumented reruns"] article');
          assert.equal(await results.count(), 35);
          assert.equal(await page.locator('table[aria-label="Root comparison"] tbody tr').count(), 4);
          await category.selectOption("cascading_failure");
          assert.equal(await results.count(), 5);
          if (process.env.CHECK_GPT_TEAMS) {
            await press("GPT-4.1 mini");
            await page.getByText("Instrumented teams · 70 new GPT-4.1 mini traces").waitFor();
            assert.equal(await results.count(), 5);
            await results.first().locator("button").last().click();
            await page.getByText(/GPT-4.1 mini · instrumented team · unreviewed/).waitFor();
            await page.locator("details.diagnosis summary").click();
            await check("gpt-team");
            await press("Back to research");
            await press("Qwen");
          }
          await check("lineage");
          await results.filter({ hasText: "cf_deploy_config_01" }).locator("button").first().click();
          const panel = page.locator("details.diagnosis");
          await panel.locator("summary").click();
          const route = panel.locator(".candidate").first().locator("button");
          assert.equal(await route.count(), 4);
          await route.last().click();
          assert.equal(await route.last().getAttribute("aria-pressed"), "true");
          await check("root-path");
          await press("Back to research");
          assert.equal(await results.count(), 5);
          await category.selectOption("");
        }
        await press("Guard lab");
        await page
          .getByLabel("Dataset JSON")
          .setInputFiles(path.resolve(__dirname, "../datasets/golden_scenarios.json"));
        await page.getByLabel("Selected scenario").selectOption({ index: 1 });
        await page.locator("fieldset input").first().uncheck();
        await check("lab");
        await press("Compare traces");
        await page.locator(".stepReadout").waitFor();
        await press("Inspect metrics");
        await check("lab-results");
      }
      if (site) {
        for (const slug of ["", "docs", "tutorials", "method", "examples", "docs/cli-api"]) {
          await page.goto(new URL(slug ? "/" + slug + "/" : "/", site).href);
          await page.locator("h1").first().waitFor();
          await check(slug.replace("/", "-") || "home");
          if (!slug && width <= 720) {
            const menu = page.getByRole("button", { name: "Toggle menu" });
            await menu.click();
            await page.keyboard.press("Escape");
            assert.equal(await menu.getAttribute("aria-expanded"), "false");
          }
          if (slug === "docs") {
            await page.getByRole("searchbox").fill("metrics");
            assert.equal(await page.locator(".matches a").count(), 1);
            await page.locator(".matches a").click();
            await page.locator(".guide-body").waitFor();
          }
          if (slug === "docs/cli-api") {
            await page.getByRole("button", { name: "Copy code" }).first().click();
            await page
              .getByText(/Copied|Selected/, { exact: true })
              .first()
              .waitFor();
          }
        }
      }
      console.log("Passed at " + width + "px");
      await page.close();
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
