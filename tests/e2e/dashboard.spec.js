const { test, expect } = require("./fixtures");

const dateAt = days => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Berlin" })
  .format(new Date(Date.now() + days * 86400000));

test("camp phase dashboard keeps the same navigation and usable charts at all widths", { tag: "@cross-browser" }, async ({page}) => {
  await page.goto("/setup/");
  if (new URL(page.url()).pathname === "/setup/") {
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_email").fill("admin@example.test");
    await page.locator("#id_password1").fill("strong-test-pass-123");
    await page.locator("#id_password2").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  } else {
    await page.goto("/login/");
    await page.locator("#id_username").fill("admin@example.test");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  }
  await expect(page).toHaveURL(/\/camps\/$/);
  let entries;
  for (const [phase,offset] of [["pre",12],["live",-3],["post",-12]]) {
    await page.setViewportSize({width:1440,height:900});
    await page.goto("/camps/");
    await page.getByRole("link", { name: "Lager anlegen" }).click();
    await page.getByLabel("Name").fill(`Dashboard ${phase} ${Date.now()}`);
    await page.getByLabel("Jahr").fill(dateAt(offset).slice(0,4));
    await page.getByLabel("Beginn").fill(dateAt(offset));
    await page.locator("#id_ends_on").fill(dateAt(offset+9));
    await page.getByRole("button",{ name:"Speichern" }).click();
    const dashboard = page.locator(`[data-dashboard="${phase}"]`);
    await expect(dashboard).toBeVisible();
    await expect(dashboard.getByRole("table")).toHaveCount(0);
    const links = await page.locator("#admin-sidebar-items a").allTextContents();
    if (entries) expect(links).toEqual(entries);
    entries = links;
    await page.emulateMedia({reducedMotion:"reduce"});
    for (const [width,height] of [[1440,900],[390,844],[844,390],[320,700]]) {
      await page.setViewportSize({width,height});
      const result = await dashboard.evaluate(el => ({
        overflow: document.documentElement.scrollWidth - innerWidth,
        controls: [...el.querySelectorAll("a")].filter(a => a.offsetHeight < 44 || a.offsetWidth < 44 || a.scrollWidth > a.clientWidth + 1).map(a => a.innerText),
        animations: el.getAnimations({subtree:true}).length,
      }));
      expect(result).toEqual({overflow:0,controls:[],animations:0});
    }
    const magnified = await dashboard.evaluate(el => {
      const root = document.documentElement;
      const amount = el.querySelector(".camp-work-items strong");
      const original = amount.textContent;
      const size = root.style.fontSize;
      root.style.fontSize = "200%";
      amount.textContent = "1234567890123456789";
      const overflow = Math.max(root.scrollWidth - innerWidth,
        ...[...el.querySelectorAll("a, strong, h2")].map(node => node.scrollWidth - node.clientWidth));
      amount.textContent = original;
      root.style.fontSize = size;
      return overflow;
    });
    expect(magnified).toBeLessThanOrEqual(1);
    const people = dashboard.locator('[data-kpi="people"]');
    await people.focus();
    await expect(people).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading",{name:"Teilnehmerverwaltung"})).toBeVisible();
  }
});
