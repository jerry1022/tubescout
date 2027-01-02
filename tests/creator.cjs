const { chromium } = require("playwright"),
  assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM,
    channel: "chromium",
  });
  try {
    const p = await browser.newPage({ viewport: { width: 390, height: 844 } });
    p.setDefaultTimeout(9000);
    const errors = [];
    p.on("pageerror", (err) => {
      errors.push(err.message);
      console.log(err.message);
    });
    const click = (t) =>
      p.getByRole("button", { name: t, exact: true }).first().click();
    await p.goto("http://127.0.0.1:8775/creator", { waitUntil: "networkidle" });
    await click("試用示範資料");
    await p.keyboard.press("Control+k");
    await p.locator("#query").fill("找出台灣最近七天成長最快的 AI 頻道");
    assert.match(await p.locator("#matches").innerText(), /台灣 AI 研究室/);
    await p.keyboard.press("Escape");
    for (let i = 0; i < 11; i++) {
      await p.locator("nav button").nth(i).click();
      await p.waitForTimeout(90);
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        "overflow " + i,
      );
      if (i === 1) await click("記錄改版基準");
      if (i === 4) {
        await click("看範例");
        await p.getByText("開始教學", { exact: false }).first().waitFor();
      }
      if (i === 9)
        for (const t of ["下載 PNG", "錄製 WebM"]) {
          const [d] = await Promise.all([p.waitForEvent("download"), click(t)]);
          assert.ok(require("node:fs").statSync(await d.path()).size > 1000);
        }
    }
    await p.evaluate(() => navigator.serviceWorker.ready.then(() => true));
    await p.reload({ waitUntil: "networkidle" });
    await p.context().setOffline(true);
    await p.reload();
    await click("試用示範資料");
    assert.deepEqual(errors, []);
    console.log("Creator browser passed");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
