import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require("../frontend/node_modules/playwright");

const FRONTEND_URL = "https://frontend-ruddy-beta-31.vercel.app";
const EVIDENCE_DIR = path.resolve("docs/evidence");
fs.mkdirSync(EVIDENCE_DIR, { recursive: true });

async function run() {
  const browser = await chromium.launch({ headless: true });
  const logs = [];
  const log = (m) => {
    console.log(m);
    logs.push(m);
  };

  try {
    // 1. Fresh Incognito Desktop Browser Context
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();

    await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded", timeout: 45000 });
    await page.waitForSelector("h1");
    await page.waitForLoadState("load");
    const title = await page.title();
    log(`1. HOME TITLE: ${title}`);
    await page.screenshot({ path: path.join(EVIDENCE_DIR, "01_home_desktop.png"), fullPage: true });

    // Check Hindi & Punjabi language toggle
    await page.selectOption("#lang-select", "hi");
    await page.waitForSelector('h1:has-text("स्कॉलरफ्लो")', { timeout: 10000 }).catch(() => {});
    const hiText = await page.locator("h1").textContent();
    log(`2. HINDI TOGGLE H1: ${hiText}`);
    await page.selectOption("#lang-select", "pa");
    await page.waitForSelector('h1:has-text("ਸਕਾਲਰਫਲੋ")', { timeout: 10000 }).catch(() => {});
    const paText = await page.locator("h1").textContent();
    log(`3. PUNJABI TOGGLE H1: ${paText}`);
    await page.selectOption("#lang-select", "en");

    // Verify Legal, Help, Status, Contact pages render cleanly
    for (const route of ["/privacy", "/terms", "/help", "/status", "/contact"]) {
      await page.goto(`${FRONTEND_URL}${route}`, { waitUntil: "domcontentloaded", timeout: 30000 });
      await page.waitForSelector("h1");
      const h1 = await page.locator("h1").textContent();
      log(`4. ROUTE ${route}: H1="${h1}"`);
    }

    // Back to Home and click "Try Demo Mode" (brand-new incognito user sandbox)
    const apiUrls = [];
    page.on("request", (req) => {
      if (req.url().includes("/api/v1/")) apiUrls.push(req.url());
    });
    await page.goto(FRONTEND_URL, { waitUntil: "load", timeout: 45000 });
    const demoBtn = page.getByRole("button", { name: /Try Demo Mode/i });
    await demoBtn.waitFor({ state: "visible", timeout: 15000 });
    await demoBtn.click();
    await page.waitForSelector('text=/Isolated synthetic sandbox session started/i', { timeout: 60000 });
    await page.waitForURL("**/applicant", { timeout: 15000 });
    const directRenderCalls = apiUrls.filter((u) => u.includes("onrender.com"));
    log(`5. SANDBOX DEMO + AUTO-REDIRECT + SAME-ORIGIN PROXY (directRenderCalls=${directRenderCalls.length}): ${directRenderCalls.length === 0 ? "PASS" : "FAIL"}`);

    // Create Application -> Upload synthetic image -> Wait for OCR -> Inspect -> Evaluate -> PDF Report
    await page.waitForSelector('select#scheme-select option', { state: "attached", timeout: 30000 });
    await page.getByRole("button", { name: /New Application/i }).click();
    await page.waitForSelector('text=/Application created/i', { timeout: 25000 });
    log("6. INCOGNITO APPLICANT CREATED APPLICATION: PASS");

    // Upload synthetic marksheet PNG via file input
    const samplePngPath = path.join(EVIDENCE_DIR, "sample_marksheet.png");
    if (fs.existsSync(samplePngPath)) {
      const fileInput = page.locator('input[type="file"]');
      await fileInput.setInputFiles(samplePngPath);
      await page.waitForSelector('text=/queued for OCR/i', { timeout: 25000 });
      log("7. LIVE FRONTEND UPLOAD TO SUPABASE S3: PASS");

      // Wait up to 60s for OCR job status to reach CLASSIFIED or EXTRACTED
      await page.waitForSelector('text=/CLASSIFIED|EXTRACTED/', { timeout: 60000 });
      log("8. LIVE WORKER OCR COMPLETED IN UI: PASS");

      await page.getByRole("button", { name: /Inspect & Edit/i }).first().click();
      await page.waitForSelector('text=/Extracted Fields/i', { timeout: 15000 });

      await page.getByRole("button", { name: /Evaluate Eligibility/i }).click();
      await page.waitForSelector('text=/Explainable Eligibility Recommendation/i', { timeout: 30000 });
      const dlPromise = page.waitForEvent("download", { timeout: 45000 });
      await page.getByRole("button", { name: /Download PDF Report/i }).click();
      const dl = await dlPromise;
      log(`9. EXPLAINABLE ELIGIBILITY + AUTHENTICATED REPORT DOWNLOAD (${dl.suggestedFilename()}): PASS`);
    }

    await page.screenshot({ path: path.join(EVIDENCE_DIR, "02_applicant_portal_desktop.png"), fullPage: true });
    await page.getByRole("button", { name: /Sign Out/i }).click();
    await page.waitForSelector('text=/sign in or click Try Demo Mode/i', { timeout: 10000 });
    await context.close();

    // 2. Mobile 360px Responsive Check
    const mobCtx = await browser.newContext({ viewport: { width: 360, height: 780 } });
    const mobPage = await mobCtx.newPage();
    await mobPage.goto(FRONTEND_URL, { waitUntil: "domcontentloaded", timeout: 30000 });
    await mobPage.waitForSelector("h1");
    const overflow = await mobPage.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2);
    log(`10. MOBILE 360px HORIZONTAL OVERFLOW: ${overflow}`);
    await mobPage.screenshot({ path: path.join(EVIDENCE_DIR, "03_home_mobile_360px.png"), fullPage: true });
    await mobCtx.close();

    fs.writeFileSync(path.join(EVIDENCE_DIR, "playwright_prod_e2e.txt"), logs.join("\n"), "utf8");
    console.log("PLAYWRIGHT EVIDENCE SAVED.");
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
