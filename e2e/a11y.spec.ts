import AxeBuilder from "@axe-core/playwright";
import { expect, test, type APIRequestContext, type BrowserContext, type Page } from "@playwright/test";

// Accessibility of the core flows (Affan — Sprint 6; NFR-29, interface design §13: WCAG 2.1 AA).
//
// axe-core checks every core screen against WCAG 2.0/2.1 A and AA, and a few keyboard checks
// cover what axe cannot see: sign-in without a mouse, the requirement drawer opening and closing
// from the keyboard, and the time slider moving with the arrow keys.
//
// Needs the stack and `python -m app.cli seed-demo` (as the other specs); no model key needed.
// A known, accepted violation goes in ACCEPTED with the rule id and why — never silently.

const PASSWORD = "demo-password-123";
const OWNER = "owner@demo.local"; // sees every screen, compliance included
const API = `${process.env.E2E_API_URL ?? "http://localhost:8000"}/api/v1`;
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const ACCEPTED: { rule: string; why: string }[] = [];

async function ownerHeaders(request: APIRequestContext) {
  const session = await request.post(`${API}/auth/login`, { form: { username: OWNER, password: PASSWORD } });
  expect(session.ok()).toBeTruthy();
  const { access_token } = await session.json() as { access_token: string };
  return { Authorization: `Bearer ${access_token}` };
}

async function signIn(page: Page, email = OWNER) {
  await page.goto("/login");
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

/** The demo project's base URL, e.g. /w/<id>/p/<id>. */
async function demoProject(page: Page): Promise<string> {
  await page.getByLabel("Workspace", { exact: true }).selectOption({ label: "Demo Workspace" });
  await expect(page).toHaveURL(/\/w\/[0-9a-f-]+$/);
  await page.getByLabel("Project", { exact: true }).selectOption({ label: "Demo Project" });
  await expect(page).toHaveURL(/\/p\/[0-9a-f-]+$/);
  return new URL(page.url()).pathname;
}

async function expectAccessible(page: Page, screen: string, heading?: string) {
  if (heading) {
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  } else {
    await page.waitForLoadState("networkidle");
  }
  await expect(page.locator(".muted", { hasText: /^Loading…$/ })).toHaveCount(0);
  const results = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  const accepted = new Set(ACCEPTED.map((a) => a.rule));
  const violations = results.violations
    .filter((v) => !accepted.has(v.id))
    .map((v) => `${v.id} (${v.impact}): ${v.help} — ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`);
  expect(violations, `${screen} has accessibility violations`).toEqual([]);
}

test.describe("signed out", () => {
  test("sign-in, sign-up and join pages pass axe", async ({ page }) => {
    for (const [path, screen, heading] of [
      ["/login", "Sign in", "Welcome back"],
      ["/signup", "Sign up with a code", "Join your team"],
      ["/join", "Join", "Join with a code"],
    ]) {
      await page.goto(path);
      await expectAccessible(page, screen, heading);
    }
  });

  test("signing in works from the keyboard alone", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Work email").focus();
    await page.keyboard.type(OWNER);
    await page.keyboard.press("Tab");
    await expect(page.getByLabel("Password")).toBeFocused();
    await page.keyboard.type(PASSWORD);
    await page.keyboard.press("Enter");
    await expect(page).not.toHaveURL(/\/login/);
  });
});

test.describe("core screens", () => {
  let context: BrowserContext;
  let page: Page;
  let base = "";

  // Keep one owner session so scanning many screens does not trigger the login rate limit.
  test.beforeAll(async ({ browser }) => {
    context = await browser.newContext();
    const setup = await context.newPage();
    await signIn(setup);
    base = await demoProject(setup);
    await setup.close();
  });

  test.beforeEach(async () => {
    page = await context.newPage();
  });

  test.afterEach(async () => {
    await page?.close();
  });

  test.afterAll(async () => {
    await context?.close();
  });

  const SCREENS: [string, string][] = [
    ["", "Project home"],
    ["/map", "Map"],
    ["/requirements", "Requirements"],
    ["/requirements/new", "Composer"],
    ["/findings", "Findings"],
    ["/issues", "Issues"],
    ["/changes", "Change requests"],
    ["/changes/new", "Change editor"],
    ["/baselines", "Baselines"],
    ["/baselines/srs", "Updated SRS"],
    ["/insights", "Insights"],
    ["/insights/ai-feedback", "AI feedback"],
    ["/compliance", "Compliance"],
    ["/settings", "Project settings"],
  ];

  for (const [path, screen] of SCREENS) {
    test(`${screen} passes axe`, async () => {
      await page.goto(`${base}${path}`);
      await expectAccessible(page, screen);
    });
  }

  test("the inbox and members pages pass axe", async () => {
    await page.goto("/inbox");
    await expectAccessible(page, "Inbox");
    const workspace = base.split("/p/")[0];
    await page.goto(`${workspace}/members`);
    await expectAccessible(page, "Members & roles");
  });

  test("the map's table view and requirement drawer work from the keyboard", async ({ request }) => {
    const projectId = base.split("/p/")[1];
    const posted = await request.post(`${API}/projects/${projectId}/requirements`, {
      headers: await ownerHeaders(request),
      data: {
        fields: {
          template: "free_text",
          slots: { statement: "The application shall display a keyboard-accessible requirement." },
          type: "functional",
          priority: "must",
        },
      },
    });
    expect(posted.status()).toBe(201);
    const { requirement } = await posted.json() as { requirement: { source_req_id: string } };

    await page.goto(`${base}/map`);
    const toggle = page.getByRole("button", { name: "Table view" });
    await toggle.focus();
    await page.keyboard.press("Enter");
    await expect(toggle).toHaveAttribute("aria-pressed", "true");
    await expectAccessible(page, "Map, table view");

    const requirementButton = page.getByRole("table", { name: /^Requirements/ })
      .getByRole("button", { name: requirement.source_req_id, exact: true });
    await requirementButton.press("Enter");
    const drawer = page.getByRole("dialog");
    await expect(drawer.getByRole("heading", { name: requirement.source_req_id, exact: true })).toBeVisible();
    await expectAccessible(page, "Requirement drawer");
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    await expect(requirementButton).toBeFocused();
  });

  test("the time slider moves with the arrow keys", async ({ request }) => {
    const projectId = base.split("/p/")[1];
    const snapshot = await request.post(`${API}/projects/${projectId}/baselines`, {
      headers: await ownerHeaders(request),
      data: { label: `Accessibility baseline ${Date.now()}` },
    });
    expect(snapshot.status()).toBe(201);

    await page.goto(`${base}/map`);
    const slider = page.getByRole("slider", { name: "Map at" });
    await expect(slider).toBeVisible();
    const before = await slider.inputValue();
    await slider.press("Home");
    await expect(slider).toHaveValue("0");
    await slider.press("ArrowRight");
    await expect(slider).toHaveValue("1");
    await slider.press("End");
    await expect(slider).toHaveValue(before);
  });
});
