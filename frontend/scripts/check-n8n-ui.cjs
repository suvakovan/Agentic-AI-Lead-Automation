const { chromium } = require("@playwright/test");

(async () => {
  const browser = await chromium.launch({
    executablePath: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    headless: true,
  });
  try {
    const page = await browser.newPage();
    const eventIds = [];
    await page.route("**/webhooks/website", async (route) => {
      const data = route.request().postDataJSON();
      eventIds.push(data.submission_id);
      await route.fulfill({ json: { lead_id: 1, score: "Hot", points: 100, status: "Invited",
        duplicate: eventIds.length > 1 ? "replay" : "new", reason: "Synthetic fixture", workflow_id: "test" } });
    });
    await page.goto("http://127.0.0.1:16173/simulator");
    await page.getByRole("button", { name: "Run AI Qualification" }).click();
    await page.getByText("Duplicate: new").waitFor();
    await page.getByRole("button", { name: "Run AI Qualification" }).click();
    await page.getByText("Duplicate: replay").waitFor();
    if (eventIds.length !== 2 || eventIds[0] !== eventIds[1]) throw new Error("Replay ID changed");
    await page.getByLabel("Execution method").selectOption("n8n");
    await page.getByText(/n8n unavailable or not configured|Server reachable/).waitFor();
    await page.getByRole("link", { name: "Automation", exact: true }).click();
    await page.getByRole("heading", { name: "Automation", exact: true }).waitFor();
    console.log("Browser navigation, duplicate event ID and n8n selector verified");
  } finally {
    await browser.close();
  }
})().catch(() => { console.error("Browser verification failed"); process.exitCode = 1; });
