// Exercise the real demo UI before and after the container is recreated.
import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const url = process.env.DEMO_URL || "http://127.0.0.1:8766";
const expected = "Why a bicycle wheel spins";
const browser = await chromium.launch({
  executablePath: process.env.CHROME_BIN || "/usr/bin/google-chrome",
});
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    if (response.status() >= 400) errors.push([response.status(), response.url()]);
  });
  const title = page.locator("#outline-title");
  const approve = page.locator('[data-action="approve-outline"]');
  const next = page.locator('.demo-guide [data-view="scenes"]');
  await page.goto(url);
  await title.waitFor();
  if (!process.argv.includes("--reopen")) {
    assert.equal(await title.inputValue(), "Bicycle Hub");

    // Hold the real response to reproduce a slow refresh without a timed sleep.
    const pending = Promise.withResolvers();
    const refresh = Promise.withResolvers();
    await page.route("**/bicycle_hub/production", async (route) => {
      pending.resolve();
      await refresh.promise;
      await route.continue();
    }, { times: 1 });
    await title.fill(expected);
    const saved = page.waitForResponse("**/bicycle_hub/outline/draft");
    await page.locator('[data-action="save-outline"]').click();
    assert.equal((await saved).status(), 200);
    await pending.promise;
    try {
      assert.equal(await approve.isDisabled(), true);
    } finally {
      refresh.resolve();
    }
    const approved = page.waitForResponse("**/bicycle_hub/outline/approve");
    await approve.click();
    assert.equal((await approved).status(), 200);
    await next.waitFor();
    await page.reload();
  }
  await next.waitFor();
  assert.equal(await title.inputValue(), expected);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('[data-locale="ru"]').click();
  await page.locator('html[lang="ru"] .demo-guide').waitFor();
  assert.equal(await title.inputValue(), expected);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log("The approved sample is available on desktop and mobile.");
} finally {
  await browser.close();
}
