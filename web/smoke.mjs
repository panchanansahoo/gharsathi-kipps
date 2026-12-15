import { chromium } from "playwright";
import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
const dir = "../.cache/run";
await mkdir(dir, { recursive: true });
const browser = await chromium.launch({
  channel: process.env.CHROME_CHANNEL || "chrome",
  headless: true,
});
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    reducedMotion: "reduce",
  });
  const url = process.env.DEMO_URL || "http://127.0.0.1:8791";
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  const click = async (t) => {
    await (
      t === "Support desk"
        ? page.locator("button.nav").first()
        : page.getByText(t, { exact: true }).first()
    ).click({ timeout: 5500 });
    await page.locator(".shell[aria-busy=false]").waitFor({ timeout: 5000 });
  };
  const shot = async (name) => {
    await page.waitForTimeout(300);
    await page.screenshot({ path: dir + "/" + name + ".png" });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  };
  assert.equal(
    (await (await page.request.get(url + "/health")).json()).demo,
    true,
  );
  await page.request.post(url + "/api/reset", {
    data: { confirm: "reset demo" },
  });
  await page.goto(url);
  await page
    .getByText("Kitchen tap leaking")
    .first()
    .waitFor({ timeout: 4500 });
  await shot("desk");
  await click("Open chat");
  await click("Abar jol porchhe");
  await page.getByText("Book free revisit").waitFor({ timeout: 5000 });
  await shot("chat");
  await click("Book free revisit");
  await click("Provider jobs");
  await click("Accept");
  await click("Start visit");
  await click("Complete visit");
  await click("Customer chat");
  await click("Thik hoyeche");
  await click("5 stars");
  await click("Support desk");
  await click("Ceiling fan stopped");
  await click("Open chat");
  await click("I dispute this charge");
  await click("Support desk");
  await page.getByText("Disputed charge").first().waitFor({ timeout: 4000 });
  await shot("ticket");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("mobile");
  await page.request.post(url + "/api/reset", {
    data: { confirm: "reset demo" },
  });
  assert.deepEqual(errors, []);
  console.log("Passed two repairs, provider, handoff and mobile checks");
} finally {
  await browser.close();
}
