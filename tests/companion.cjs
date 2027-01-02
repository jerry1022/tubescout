const { chromium } = require("playwright"),
  path = require("node:path"),
  assert = require("node:assert/strict");
(async () => {
  const ext = path.resolve("src/tubescout/extension");
  const ctx = await chromium.launchPersistentContext("", {
    channel: "chromium",
    executablePath: process.env.CHROMIUM,
    headless: true,
    ignoreDefaultArgs: ["--disable-extensions"],
    args: [
      "--disable-features=DisableLoadExtensionCommandLineSwitch",
      "--disable-extensions-except=" + ext,
      "--load-extension=" + ext,
    ],
  });
  try {
    const p = await ctx.newPage();
    await p.route("https://www.youtube.com/**", (r) =>
      r.fulfill({
        contentType: "text/html",
        body: "<title>Fixture</title><body>Mock video</body>",
      }),
    );
    const worker =
      ctx.serviceWorkers()[0] ||
      (await ctx.waitForEvent("serviceworker", { timeout: 10000 }));
    await p.goto("https://www.youtube.com/watch?v=short000001");
    await p.waitForSelector("#tubescout-companion", {
      state: "attached",
      timeout: 5000,
    });
    await worker.evaluate(() =>
      chrome.storage.local.set({
        "idea:short000001": { id: "short000001", title: "Fixture" },
      }),
    );
    await p.goto(
      "chrome-extension://" + new URL(worker.url()).host + "/saved.html",
    );
    await p.getByText("Fixture").waitFor({ timeout: 5000 });
    await p.locator("button").first().click();
    await p.waitForSelector("main p", { state: "detached" });
    assert.deepEqual(
      await worker.evaluate(() => chrome.storage.local.get(null)),
      {},
    );
    console.log("Companion passed");
  } finally {
    await ctx.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
