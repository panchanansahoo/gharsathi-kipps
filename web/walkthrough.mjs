// Records a labelled walkthrough from a loopback demo. Never uses a live tenant.
import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { once } from "node:events";
import assert from "node:assert/strict";
const base = process.env.DEMO_URL || "http://127.0.0.1:8791";
assert.equal(new URL(base).hostname, "127.0.0.1");
const browser = await chromium.launch({
  channel: process.env.CHROME_CHANNEL || "chrome",
  headless: true,
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
page.setDefaultTimeout(6000);
const ff = spawn(
  "ffmpeg",
  [
    "-y",
    "-loglevel",
    "error",
    "-f",
    "image2pipe",
    "-framerate",
    "5",
    "-vcodec",
    "mjpeg",
    "-i",
    "pipe:0",
    "-c:v",
    "libx264",
    "-threads",
    "3",
    "-pix_fmt",
    "yuv420p",
    "-crf",
    "17",
    "-r",
    "25",
    "-movflags",
    "+faststart",
    "../GharSathi-walkthrough.mp4",
  ],
  { stdio: ["pipe", "inherit", "inherit"] },
);
try {
  assert.equal(
    (await (await page.request.get(base + "/health")).json()).demo,
    true,
  );
  const reset = async () =>
    await page.request.post(base + "/api/reset", {
      data: { confirm: "reset demo" },
    });
  await reset();
  await page.goto(base);
  await page.getByText("Kitchen tap leaking").first().waitFor();
  await page.evaluate(() => {
    const caption = document.createElement("div");
    caption.id = "sub";
    caption.style.cssText =
      "position:fixed;left:0;right:0;bottom:0;z-index:100;background:#092b27;color:white;font-size:22px;font-weight:500;height:98px;display:flex;align-items:center;gap:24px;padding:0 38px;border-top:3px solid #bfee82";
    document.body.append(caption);
    document.body.style.paddingBottom = "100px";
  });
  async function frame(count = 1) {
    const data = await page.screenshot({ type: "jpeg", quality: 94 });
    for (let n = 0; n < count; n++)
      if (!ff.stdin.write(data)) await once(ff.stdin, "drain");
  }
  async function label(part, copy, seconds = 6) {
    await page.evaluate(
      ([p, t]) => {
        const sub = document.querySelector("#sub");
        sub.replaceChildren();
        let name = document.createElement("div");
        name.style.cssText =
          "color:#cff593;font-weight:800;font-size:17px;min-width:195px";
        name.innerText = p + " · LOCAL DEMO";
        sub.append(name, document.createTextNode(t));
      },
      [part, copy],
    );
    await page.waitForTimeout(180);
    await frame(seconds * 5);
  }
  async function click(name) {
    let target =
      name === "Support desk"
        ? page.locator("button.nav").first()
        : name.startsWith("Approve")
          ? page.locator(".option").first()
          : page.getByText(name, { exact: true }).first();
    await target.hover();
    await target.evaluate((x) => (x.style.outline = "3px solid #dd9f34"));
    await frame(3);
    await target.evaluate((x) => (x.style.outline = ""));
    await target.click();
    await page.locator(".shell[aria-busy=false]").waitFor();
  }

  async function report(t) {
    const input = page.getByLabel("Report message");
    await input.fill(t);
    await frame(7);
    await page.getByLabel("Send report").click();
    await page.locator(".shell[aria-busy=false]").waitFor();
  }
  await click("Report a problem");
  await label(
    "01 · THE PROBLEM",
    "A plumber marked the job complete. Sixty hours later the leak is back. Does Ananya have to pay twice?",
    7,
  );
  await label(
    "02 · SAVE",
    "This is a local WhatsApp simulation. One fictional contact has two completed repairs at the same PIN.",
    7,
  );
  await label(
    "03 · CONTEXT",
    "The live adapter reads a language preference from Kipps Contacts. PostgreSQL keeps both repair histories. Live verification is pending.",
    8,
  );
  await click("আবার একই সমস্যা হচ্ছে");
  await label(
    "04 · ASK ONCE",
    "“It’s happening again.” Ananya could mean the tap or the fan. GharSathi asks one question in Bengali.",
    7,
  );
  await label(
    "05 · FAIR TIMING",
    "Neither repair changes. The server saves the report time, so a slow reply will not cost her a valid guarantee.",
    7,
  );
  await report("Kitchen er kol theke abar jol porchhe");
  await label(
    "06 · MATCH",
    "She answers in Banglish. The kitchen tap is leaking again. She never had to find a booking number or repeat her PIN.",
    8,
  );
  await label(
    "07 · DECIDE",
    "60 hours have passed. The plumbing guarantee lasts 72 hours. The original visit cost ₹180. One return is free.",
    7,
  );
  await click("Book free revisit");
  await label(
    "08 · CONSENT",
    "Ananya agrees to the time and the ₹0 visit. The offer still needs Arjun’s acceptance.",
    6,
  );
  await click("Provider jobs");
  await label(
    "09 · ACTION",
    "The assigned professional can respond here or through the WhatsApp integration. Both use the same offer reference.",
    6,
  );
  await click("Accept");
  await label(
    "10 · RESERVE",
    "Acceptance reserves a single slot and queues the confirmation. A duplicate callback cannot reserve it twice.",
    7,
  );
  await click("Start visit");
  await label(
    "11 · SERVICE",
    "We advance this sample visit. Only the assigned professional can record completion.",
    5,
  );
  await click("Complete visit");
  await click("Customer chat");
  await label(
    "12 · FOLLOW UP",
    "The worker asks whether the leak is fixed. The customer has the final word. Silence keeps the case open.",
    7,
  );
  await click("Thik hoyeche");
  await label(
    "13 · CONFIRM",
    "“Thik hoyeche” means the leak is fixed. Now the customer can rate the visit.",
    6,
  );
  await click("5 stars");
  await click("Support desk");
  await label(
    "14 · OUTCOME",
    "One free visit used. The original guarantee clock stays in place. Another failure would go to P1 support.",
    7,
  );
  await click("Report a problem");
  await click("Fan ta abar cholchhe na");
  await label(
    "15 · SECOND FAULT",
    "Ananya says the fan stopped again. GharSathi selects the fan directly. At 60 hours, the 48-hour electrical guarantee has expired.",
    9,
  );
  await click("I dispute this charge");
  await label(
    "16 · DISPUTE",
    "She challenges the charge. The assistant requests a P2 handoff and pauses routine messages for her conversation.",
    7,
  );
  await page
    .getByLabel("Customer message")
    .fill("Can someone check the original fee?");
  await page.getByLabel("Send message").click();
  await page.locator(".shell[aria-busy=false]").waitFor();
  await label(
    "17 · MANUAL MODE",
    "A second message is saved for support. The bot stays quiet.",
    5,
  );
  await click("View support ticket");
  await label(
    "18 · HANDOFF",
    "The operator sees the original terms, language and decision. In live use, the operator confirms assignment in Kipps Inbox.",
    7,
  );
  await page
    .locator(".handoff input")
    .fill("I have your fan visit details. I will review Ravi’s fee with you.");
  await click("Send demo reply");
  await click("Open chat");
  await label(
    "19 · SUPPORT",
    "This is a simulated operator reply. The live handoff still needs a connected Inbox and a human operator.",
    7,
  );
  await click("Reset demo");
  await label(
    "20 · NEW SERVICE",
    "We restore the same fictional history to show an independent outcome with an unused kitchen guarantee.",
    6,
  );
  await click("Restore samples");
  await click("Report a problem");
  await click("Kitchen tap is fine, bathroom tap leaking");
  await label(
    "21 · DIFFERENT TAP",
    "The bathroom tap is a separate job. Ananya sees the proposed time, professional and visit fee before anyone is contacted.",
    8,
  );
  await click("Decline quote");
  await label(
    "22 · NO DISPATCH",
    "She declines. No offer goes to a professional. The original kitchen repair stays untouched.",
    6,
  );
  await click("Report a problem");
  await report("The kitchen tap is leaking again");
  await label(
    "23 · OLDER REPAIR",
    "The kitchen leak returns. Even with a newer request on file, the assistant finds the right repair and offers its unused guarantee.",
    8,
  );
  await click("Event history");
  await label(
    "24 · EVIDENCE",
    "The timeline explains each decision. A simulated job or API submission cannot prove delivery to a phone.",
    7,
  );
  await label(
    "25 · TESTS",
    "All 15 scripted local cases passed across five language styles. Real WhatsApp delivery and Inbox takeover remain unverified.",
    8,
  );
  await label(
    "26 · TRY IT",
    "GharSathi · Customer Support. Run the demo and inspect the tests at github.com/panchanansahoo/gharsathi-kipps",
    8,
  );
  await reset();
} finally {
  ff.stdin.end();
  await browser.close();
  if (ff.exitCode === null) await once(ff, "exit");
  assert.equal(ff.exitCode, 0);
}
