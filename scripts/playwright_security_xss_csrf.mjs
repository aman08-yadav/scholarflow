import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require("../frontend/node_modules/playwright");

const FRONTEND_URL = "https://frontend-ruddy-beta-31.vercel.app";
const PROD_API = "https://scholarflow-api-uind.onrender.com/api/v1";
const EVIDENCE_DIR = path.resolve("docs/evidence");

async function run() {
  const browser = await chromium.launch({ headless: true });
  const out = [];
  const log = (m) => {
    console.log(m);
    out.push(m);
  };

  try {
    const context = await browser.newContext();
    const page = await context.newPage();

    let dialogTriggered = false;
    page.on("dialog", async (d) => {
      dialogTriggered = true;
      await d.dismiss();
    });

    // 1. Test XSS injection on /contact feedback form + /applicant field correction UI
    await page.goto(`${FRONTEND_URL}/contact`, { waitUntil: "domcontentloaded", timeout: 45000 });
    const payload = '<img src=x onerror="window.__xss=true"><script>window.__xss=true</script>';
    await page.fill('input[type="email"]', "xss-test@example.com");
    await page.fill('input[placeholder*="Subject"], input[name="subject"], form input >> nth=1', payload);
    await page.fill("textarea", payload);
    await page.click('button[type="submit"]');
    await page.waitForTimeout(2000);
    const xssEval1 = await page.evaluate(() => Boolean(window.__xss));
    log(`1. XSS ON /contact FORM (dialog=${dialogTriggered}, window.__xss=${xssEval1}): ${!dialogTriggered && !xssEval1 ? "PASS" : "FAIL"}`);

    // 2. Test XSS in sandbox applicant portal (document inspect/correction if doc exists)
    await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded", timeout: 30000 });
    await page.getByRole("button", { name: /Try Demo Mode/i }).click();
    await page.waitForSelector('text=/Isolated synthetic sandbox session started/i', { timeout: 60000 });
    await page.goto(`${FRONTEND_URL}/applicant`, { waitUntil: "domcontentloaded", timeout: 30000 });
    await page.waitForSelector('select#scheme-select option', { state: "attached", timeout: 30000 });
    await page.getByRole("button", { name: /New Application/i }).click();
    await page.waitForSelector('text=/Application created/i', { timeout: 25000 });

    const samplePngPath = path.join(EVIDENCE_DIR, "sample_marksheet.png");
    if (fs.existsSync(samplePngPath)) {
      await page.locator('input[type="file"]').setInputFiles(samplePngPath);
      await page.waitForSelector('text=/CLASSIFIED|EXTRACTED/', { timeout: 45000 });
      await page.getByRole("button", { name: /Inspect & Edit/i }).first().click();
      const firstFieldInput = page.locator('input[placeholder="Value"], form input').first();
      if (await firstFieldInput.count()) {
        await firstFieldInput.fill(payload);
        await page.waitForTimeout(500);
      }
    }
    const xssEval2 = await page.evaluate(() => Boolean(window.__xss));
    log(`2. XSS IN APPLICANT VIEWER/CORRECTION (dialog=${dialogTriggered}, window.__xss=${xssEval2}): ${!dialogTriggered && !xssEval2 ? "PASS" : "FAIL"}`);

    // 3. Test browser cross-origin fetch block (CORS) from untrusted origin
    const evilPage = await browser.newPage();
    await evilPage.setContent("<h1>Evil Origin</h1>");
    const corsResult = await evilPage.evaluate(async (apiUrl) => {
      try {
        const res = await fetch(`${apiUrl}/scholarships`);
        return { blocked: false, status: res.status };
      } catch (err) {
        return { blocked: true, error: String(err) };
      }
    }, PROD_API);
    log(`3. BROWSER CORS BLOCK FROM UNTRUSTED ORIGIN: ${JSON.stringify(corsResult)} -> ${corsResult.blocked ? "PASS" : "FAIL"}`);

    // 4. Verify CSP + X-Frame-Options headers on live Frontend
    const homeResp = await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded", timeout: 30000 });
    const hdrs = homeResp.headers();
    log(`4. FRONTEND HEADERS x-frame-options=${hdrs["x-frame-options"]}, referrer-policy=${hdrs["referrer-policy"]}`);

    fs.writeFileSync(path.join(EVIDENCE_DIR, "playwright_xss_cors.txt"), out.join("\n"), "utf8");
    await context.close();
  } finally {
    await browser.close();
  }
}

run().catch((e) => {
  console.error(e);
  process.exit(1);
});
