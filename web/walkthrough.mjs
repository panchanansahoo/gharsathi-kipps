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
  await label(
    "01",
    "The plumber marked the repair complete. Sixty hours later, Ananya’s tap is leaking again.",
    6,
  );
  await click("Open chat");
  await label(
    "02",
    "This local simulator uses sample data. The live integration requires Kipps Contacts, WhatsApp and Inbox.",
    7,
  );
  await click("Abar jol porchhe");
  await label(
    "03",
    "She switches from Bengali to Banglish. “Abar jol porchhe” means the leak has returned. The same request stays open.",
  );
  await click("Support desk");
  await label(
    "04",
    "The original plumbing guarantee lasts 72 hours. At hour 60, the same fault qualifies for one free revisit.",
  );
  await click("Open chat");
  await click("Book free revisit");
  await label(
    "05",
    "Ananya agrees to a free visit. A pending offer still needs the professional’s acceptance.",
  );
  await click("Provider jobs");
  await label(
    "06",
    "Arjun sees the return visit and ₹0 fee. The dashboard and WhatsApp adapter use the same booking record.",
  );
  await click("Accept");
  await label(
    "07",
    "One acceptance reserves the slot and schedules the confirmation. Duplicate acceptances cannot reserve it twice.",
  );
  await click("Start visit");
  await label(
    "08",
    "We advance the sample service visit here. Only the assigned professional can mark the job complete.",
    5,
  );
  await click("Complete visit");
  await click("Customer chat");
  await label(
    "09",
    "The Python worker checks the outcome with Ananya. A completed visit alone does not close the case.",
  );
  await click("Thik hoyeche");
  await label(
    "10",
    "“Thik hoyeche” confirms the repair. Now GharSathi asks for a rating.",
    5,
  );
  await click("5 stars");
  await click("Support desk");
  await label(
    "11",
    "The support desk records the confirmed resolution, rating and used revisit. The original guarantee stays unchanged.",
  );
  await click("Ceiling fan stopped");
  await label(
    "12",
    "Rohan reports an electrical fault after the same 60 hours. Electrical coverage ended after 48 hours.",
  );
  await click("Open chat");
  await click("I dispute this charge");
  await label(
    "13",
    "Rohan disputes a charge. GharSathi opens a P2 case and pauses routine automation.",
    5,
  );
  await click("Support desk");
  await label(
    "14",
    "Support has the job, policy and reason for escalation. No need to ask Rohan to start over.",
  );
  await page
    .locator(".handoff input")
    .fill(
      "I have your fan repair details. I will review the charge with Ravi.",
    );
  await click("Send demo reply");
  await click("Open chat");
  await label(
    "15",
    "This operator reply is simulated. With a connected account, a person would reply in Kipps Inbox.",
    6,
  );
  await click("Event history");
  await label(
    "16",
    "The event history exposes each decision. Simulated jobs are labelled separately from live sends.",
    6,
  );
  await click("Support desk");
  await click("New request");
  await page.locator("[name=issue]").fill("Leaking kitchen tap");
  await label(
    "17",
    "For a new request, collect service, PIN, time and language. This form stands in for agent intake.",
    5,
  );
  await click("Find professionals");
  await label(
    "18",
    "Offer only eligible local professionals. The customer approves a specific price before anyone receives the job.",
    5,
  );
  await click("Approve ₹180");
  await click("Provider jobs");
  await click("Decline");
  await click("Customer chat");
  await label(
    "19",
    "If the first professional declines, the customer chooses whether to accept the next quote or reschedule.",
    6,
  );
  await click("Support desk");
  await label(
    "20",
    "GharSathi follows a booking through to a customer-confirmed repair or an informed human handoff.",
    5,
  );
  await reset();
} finally {
  ff.stdin.end();
  await browser.close();
  if (ff.exitCode === null) await once(ff, "exit");
  assert.equal(ff.exitCode, 0);
}
