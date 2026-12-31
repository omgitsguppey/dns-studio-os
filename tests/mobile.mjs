import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
  args: ["--no-sandbox"],
});
try {
  const page = await browser.newPage({
    viewport: { width: 393, height: 852 },
    isMobile: true,
    hasTouch: true,
  });
  page.setDefaultTimeout(18000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const btn = (name) => page.getByRole("button", { name, exact: true });
  const shot = async (name) => {
    await page.waitForTimeout(340);
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      name,
    );
    await page.screenshot({
      path: process.env.DNS_DATA + "/" + name + ".png",
      fullPage: false,
    });
  };
  await page.goto("http://localhost:3041/");
  await page
    .locator("[type=password]")
    .fill(fs.readFileSync(process.env.DNS_SECRETS + "/owner", "utf8").trim());
  await btn("Sign in").click();
  await btn("New production").waitFor();
  await shot("Home");
  await btn("New production").click();
  await btn("Single frame").click();
  await page.getByPlaceholder("Enter your title").fill("DNS");
  await shot("Create");
  await btn("Approve single frame workflow").click();
  await btn("Run now").waitFor();
  await btn("Talent").click();
  await page.getByText("Profile 1", { exact: true }).click();
  await shot("Talent");
  await btn("Library").click();
  await page
    .locator("input[type=file]")
    .setInputFiles(["public/amber.png", "public/pearl.png"]);
  await page.getByText("amber.png").waitFor();
  await shot("Library");
  await btn("Create").click();
  await btn("Dataset package").click();
  await page.getByText("amber.png").click();
  await page.getByText("pearl.png").click();
  await btn("Approve dataset package workflow").click();
  await btn("Run now").click();
  await btn("Review").waitFor({ timeout: 18000 });
  await shot("Schedule");
  await btn("Review").click();
  const dl = page.waitForEvent("download");
  await page.getByText("Download").click();
  await (await dl).saveAs(process.env.DNS_DATA + "/dataset.zip");
  await btn("Close").click();
  await btn("Settings").click();
  await btn("Switch to light mode").click();
  await shot("Settings");
  await page.setViewportSize({ width: 1280, height: 900 });
  await btn("Home").click();
  await shot("Desktop");
  assert.deepEqual(errors, []);
  console.log("PASS Chromium phone, desktop and data processing");
} finally {
  await browser.close();
}
