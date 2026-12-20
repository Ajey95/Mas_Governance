// Test a short panel in a temporary directory. Never write automated answers to a reviewer folder.
const { chromium } = require("playwright");
const { existsSync, readFileSync } = require("node:fs");
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");

(async () => {
  const chrome = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROME_PATH || (existsSync(chrome) ? chrome : undefined),
  });
  try {
    const page = await browser.newPage({ offline: true });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (r) => {
      if (!r.url().startsWith("file:")) errors.push("Unexpected network use");
    });
    page.setDefaultTimeout(10000);
    await page.goto(pathToFileURL(process.argv[2]).href);
    await page.getByLabel("Reviewer code").fill("QA-ONLY");
    await page.getByLabel("Review role").fill("automation test");
    const press = (name) => page.getByRole("button", { name, exact: true }).click();
    for (const view of ["plain", "explorer"]) {
      await press("Start timer");
      assert.equal(await page.locator(".replay").count(), view === "explorer" ? 1 : 0);
      if (view === "explorer") await page.getByLabel("Replay step").press("End");
      await page.getByLabel("First visible failure").selectOption("none");
      await press("Lock answer");
      await page.getByLabel("Reason").fill("Automated QA only");
      await press("Save answer");
    }
    const [download] = await Promise.all([page.waitForEvent("download"), press("Download answers")]);
    const records = readFileSync(await download.path(), "utf8")
      .trim()
      .split("\n")
      .map((s) => JSON.parse(s));
    assert.deepEqual(
      records.map((r) => r.presentation),
      ["plain", "explorer"],
    );
    assert(records.every((r) => r.elapsed_ms > 0 && r.reviewer_id === "QA-ONLY"));
    assert.deepEqual(errors, []);
    console.log("Offline diagnosis timer, replay, answer locking and JSONL download passed");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
