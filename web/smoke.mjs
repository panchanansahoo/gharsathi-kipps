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
  assert.equal(new URL(url).hostname, "127.0.0.1");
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

  const scenarios = [
    [
      "English",
      "Same problem again",
      "Kitchen tap leaking",
      "Fan stopped again",
      "Bathroom tap leaking",
    ],
    [
      "Bengali",
      "আবার একই সমস্যা হচ্ছে",
      "রান্নাঘরের কল থেকে জল পড়ছে",
      "ফ্যান আবার চলছে না",
      "বাথরুমের কল থেকে জল পড়ছে",
    ],
    [
      "Hindi",
      "फिर वही समस्या",
      "रसोई का नल टपक रहा है",
      "पंखा फिर नहीं चल रहा",
      "बाथरूम का नल टपक रहा है",
    ],
    [
      "Hinglish",
      "Phir se problem hai",
      "Kitchen ka nal leak ho raha hai",
      "Fan nahi chal raha",
      "Bathroom ka nal leak ho raha hai",
    ],
    [
      "Banglish",
      "Abar eki samasya",
      "Kol theke jol porchhe",
      "Fan ta abar cholchhe na",
      "Bathroom er kol theke jol porchhe",
    ],
  ];
  const send = async (t) => {
    await page.getByLabel("Report message").fill(t);
    const done = page.waitForResponse((r) => r.url().includes("/api/action"));
    await page.getByLabel("Send report").click();
    const result = await (await done).json();
    await page.locator(".shell[aria-busy=false]").waitFor();
    return result;
  };
  page.setDefaultTimeout(6500);
  for (const [lang, vague, tap, fan, bath] of scenarios) {
    for (const [t, status, id] of [
      [tap, "Covered", "GS-1024"],
      [fan, "Review coverage", "GS-1032"],
      [bath, "Choose provider", null],
    ]) {
      await page.request.post(url + "/api/reset", {
        data: { confirm: "reset demo" },
      });
      await page.goto(url);
      await click("Report a problem");
      if (lang === "English" && t === tap) await shot("return-mobile");
      if (lang === "Bengali" && t === tap) await shot("return");
      if (t === tap) {
        const q = await send(vague);
        assert.equal(q.choices.length, 2);
        await page.getByText("Waiting for clarification").waitFor();
        if (lang === "Bengali") await shot("clarify");
      }
      const r = await send(t);
      assert.equal(r.status, status);
      assert.equal(r.language, lang);
      if (id) assert.equal(r.id, id);
      else assert(!["GS-1024", "GS-1032"].includes(r.id));
      await page
        .locator(".conversation .badge")
        .getByText(status, { exact: true })
        .or(page.locator(".conversation .badge").filter({ hasText: status }))
        .first()
        .waitFor();
      if (lang === "English")
        await shot("result-mobile-" + status.split(" ")[0]);
      if (lang === "Banglish") await shot("result-" + status.split(" ")[0]);
      if (t === bath) await click("Decline quote");
      if (t === fan) {
        await click("I dispute this charge");
        await page.getByText("View support ticket").waitFor();
      }
      const state = await (await page.request.get(url + "/api/state")).json();
      assert(!state.jobs.some((j) => j.kind === "offer"));
      if (!id)
        assert.equal(
          state.cases.find((c) => c.id === r.id).status,
          "Cancelled",
        );
      if (t === fan)
        assert.equal(state.cases.find((c) => c.id === id).priority, "P2");
    }
    await page.setViewportSize({ width: 1440, height: 900 });
  }
  await page.request.post(url + "/api/reset", {
    data: { confirm: "reset demo" },
  });
  assert.deepEqual(errors, []);
  console.log(
    "Passed 15 returning-customer trials, two repairs, provider, handoff and mobile checks",
  );
} finally {
  await browser.close();
}
