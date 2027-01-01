const { expect, expectContrast, openAdmin, runDjangoShell, test, waitForPageFonts } = require("./fixtures");

test.use({ serviceWorkers: "block" });

async function openCamp(page, workerIndex) {
  await openAdmin(page);
  const ids = JSON.parse(runDjangoShell(workerIndex, `
import json
from datetime import timedelta
from django.utils import timezone
from billing.models import Camp, Charge, Participant, ParticipantPin, PriceRule
camp = Camp.objects.get(name="E2E-Lagerzugang")
person, _ = Participant.objects.get_or_create(camp=camp, first_name="Kim", last_name="Menütest")
ParticipantPin.objects.update_or_create(participant=person, defaults={"locked_until": timezone.now()+timedelta(hours=1)})
Participant.objects.get_or_create(camp=camp, first_name="Bo", last_name="Menütest", defaults={"archived_at": timezone.now()})
Charge.objects.get_or_create(participant=person, kind="other", description="Musterposition", unit_price="2.50")
PriceRule.objects.get_or_create(camp=camp, kind="drink", name="Testgetränk", unit_price="1")
print(json.dumps({"camp": camp.pk, "person": person.pk}))
`));
  await page.getByRole("link", { name: /E2E-Lagerzugang/ }).click();
  await waitForPageFonts(page, `/camps/${ids.camp}/`);
  return ids;
}

async function expectMenuBounds(panel) {
  await expect(panel).toBeVisible();
  await expect.poll(() => panel.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return rect.left >= 0 && rect.right <= document.documentElement.clientWidth &&
      element.scrollWidth <= element.clientWidth;
  })).toBe(true);
}

async function expectTargets(panel, labels) {
  const items = panel.locator("button, a");
  await expect(items).toHaveText(labels);
  for (const item of await items.all()) {
    await item.scrollIntoViewIfNeeded();
    await expect.poll(() => item.evaluate(element => {
      const rect = element.getBoundingClientRect();
      return rect.width >= 44 && rect.height >= 44 && element.scrollWidth <= element.clientWidth &&
        [rect.left + 4, rect.x + rect.width / 2, rect.right - 4].every(x =>
          element.contains(document.elementFromPoint(x, rect.y + rect.height / 2)));
    }), { message: await item.innerText() }).toBe(true);
  }
}

test.describe("Touch and keyboard menus", () => {
  test.use({ hasTouch: true });
  test("both edges and every action remain reachable from the directory and archive", { tag: "@cross-browser" },
    async ({ page }, { workerIndex }) => {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.emulateMedia({ colorScheme: "dark" });
      const { camp, person } = await openCamp(page, workerIndex);
      const writes = [];
      page.on("request", request => { if (request.method() === "POST") writes.push(request.url()); });
      await page.locator('[data-kpi="people"]').tap();
      await page.getByRole("link", { name: "Kim Menütest", exact: true }).tap();
      await waitForPageFonts(page, `/participants/${person}/`);
      const trigger = page.getByText("Weitere Aktionen", { exact: true });
      const panel = page.locator(".participant-more-actions__menu");
      const pdf = "Einzelabrechnung als PDF öffnen";
      const actions = ["Teilnehmer archivieren", "Timeout zurücksetzen", "PIN setzen", "PIN sperren", pdf];
      await trigger.tap();
      await expectMenuBounds(panel);
      await expectTargets(panel, actions);
      const archive = panel.getByRole("button", { name: actions[0] });
      await archive.tap();
      const dialog = page.getByRole("dialog", { name: "Teilnehmer archivieren?" });
      await expect(dialog).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(archive).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(panel).toBeHidden();
      await expect(trigger).toBeFocused();
      for (const [width, height] of [[320, 640], [568, 320], [780, 844], [781, 844], [1440, 960]]) {
        await page.setViewportSize({ width, height });
        await trigger.press("Enter");
        await expectMenuBounds(panel);
        await trigger.press("Tab");
        await expect(archive).toBeFocused();
        await expectTargets(panel, actions);
        await page.keyboard.press("Escape");
        await expect(trigger).toBeFocused();
        await expect(panel).toBeHidden();
      }
      await page.setViewportSize({ width: 320, height: 640 });
      await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
      await trigger.evaluate(element => element.scrollIntoView({ block: "center" }));
      await trigger.press("Enter");
      await expectMenuBounds(panel);
      await expect.poll(() => panel.evaluate(element =>
        element.getBoundingClientRect().bottom <= document.querySelector(".admin-bottom-nav").getBoundingClientRect().top
      )).toBe(true);
      await expectTargets(panel, actions);
      await page.keyboard.press("Escape");
      await expect(trigger).toBeFocused();
      await page.setViewportSize({ width: 375, height: 812 });
      await page.goto(`/camps/${camp}/?bereich=teilnehmende`);
      await page.getByRole("link", { name: /^Archiviert \(/ }).tap();
      await page.getByRole("link", { name: "Bo Menütest", exact: true }).tap();
      await trigger.tap();
      await expectMenuBounds(panel);
      await expectTargets(panel, ["Teilnehmer wiederherstellen", pdf]);
      await page.getByRole("heading", { level: 1 }).tap();
      await expect(panel).toBeHidden();
      expect(writes).toEqual([]);
    });

  test("appearance still tabs into the switches after a touch dismissal", { tag: "@cross-browser" }, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await openAdmin(page);
    await page.context().clearCookies();
    expect((await page.goto("/legal/impressum/")).status()).toBe(403);
    await waitForPageFonts(page, "/legal/impressum/");
    const summary = page.locator(".appearance-popover > summary");
    const panel = page.locator(".appearance-popover__panel");
    await summary.press("Enter");
    await page.keyboard.press("Tab");
    await expect(panel.getByRole("switch").first()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(summary).toBeFocused();
    await summary.tap();
    await expect(panel).toBeVisible();
    await page.touchscreen.tap(1, 635);
    await expect(panel).toBeHidden();
    await summary.press("Enter");
    await page.keyboard.press("Tab");
    await expect(panel.getByRole("switch").first()).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(panel.getByRole("switch").last()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(panel).toBeHidden();
    await expect(summary).toBeFocused();
  });
});

test("guest appearance stays anchored and closes on outside input or Escape", { tag: "@cross-browser" }, async ({ page }) => {
  await openAdmin(page);
  await page.context().clearCookies();
  await page.emulateMedia({ colorScheme: "dark", contrast: "more" });
  for (const [path, status] of [["/login/", 200], ["/account/recovery/", 200], ["/legal/impressum/", 403]]) {
    await page.setViewportSize({ width: 390, height: 844 });
    expect((await page.goto(path)).status()).toBe(status);
    await waitForPageFonts(page, path);
    const summary = page.locator(".appearance-popover > summary");
    const panel = page.locator(".appearance-popover__panel");
    await expect(summary).toHaveAttribute("data-nav-icon", "appearance");
    await summary.press("Enter");
    await expectMenuBounds(panel);
    await expect(panel.getByRole("switch")).toHaveCount(2);
    await summary.press("Tab");
    await expect(panel.getByRole("switch", { name: "Dunkles Farbschema" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(summary).toBeFocused();
    await expect(panel).toBeHidden();
    await summary.click();
    await expectMenuBounds(panel);
    await page.mouse.click(2, 2);
    await expect(panel).toBeHidden();
  }
});

async function expectReadableText(control) {
  const colors = await control.evaluate(async element => {
    element.getBoundingClientRect();
    await Promise.all(element.getAnimations().map(animation => animation.finished));
    let surface = element;
    while (getComputedStyle(surface).backgroundColor === "rgba(0, 0, 0, 0)") surface = surface.parentElement;
    return [getComputedStyle(element).color, getComputedStyle(surface).backgroundColor];
  });
  expectContrast(...colors, 4.5);
}

test("meal dates, archive, delete and price links stay readable through press", { tag: "@cross-browser" },
  async ({ page }, { workerIndex }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    const { camp, person } = await openCamp(page, workerIndex);
    const url = `/camps/${camp}/`;
    for (const colorScheme of ["light", "dark"]) {
      await page.emulateMedia({ colorScheme });
      for (const [path, selector] of [
        [url + "meals/", "button.button-link"],
        [url + "?bereich=teilnehmende&status=archiv", "button.button-link"],
        [`/participants/${person}/?section=bookings`, "button.button-link-danger"],
        [url + "prices/", "a.button-link"],
      ]) {
        await page.goto(path);
        await waitForPageFonts(page, path);
        const control = page.locator(selector + ":visible").first();
        await page.mouse.move(1, 1);
        await expectReadableText(control);
        await control.focus();
        await expect(control).toBeFocused();
        await expectReadableText(control);
        await control.hover();
        await expectReadableText(control);
        await page.mouse.down();
        await expectReadableText(control);
        await page.mouse.move(1, 1);
        await page.mouse.up();
        await expect(page).toHaveURL(path);
        if (selector.startsWith("button")) {
          await control.evaluate(button => { button.disabled = true; });
          await control.hover();
          await expect(control).toBeDisabled();
          await expect(control).toHaveCSS("cursor", "not-allowed");
          await expect(control).toHaveCSS("opacity", "1");
          await expectReadableText(control);
        }
      }
    }
  });

test.describe("Camp form switches", () => {
  test.use({ hasTouch: true });
  test("deferred switches show the form value on the first reduced-motion frame without saving", { tag: "@cross-browser" },
    async ({ page }) => {
      await openAdmin(page);
      await page.getByRole("link", { name: "Lager anlegen" }).click();
      await waitForPageFonts(page, "/camps/new/");
      const writes = [];
      page.on("request", request => { if (request.method() === "POST") writes.push(request.url()); });
      const control = page.getByRole("switch", { name: "Selbstregistrierung", exact: true });
      await expect(page.locator(".camp-feature-controls header")).toContainText("erst mit „Speichern“");
      await expect(page.locator(".camp-toggle-label .camp-toggle-state")).toHaveCount(15);
      await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
      await control.evaluate(input => {
        window.switchFrames = [];
        window.switchTransitions = [];
        input.addEventListener("transitionrun", event => window.switchTransitions.push(event.pseudoElement));
        input.addEventListener("change", () => requestAnimationFrame(() => {
          const thumb = getComputedStyle(input, "::before");
          const state = input.closest("label").querySelector(".camp-toggle-state");
          window.switchFrames.push({
            checked: input.checked,
            words: ["::before", "::after"]
              .map(part => getComputedStyle(state, part))
              .filter(style => style.visibility === "visible")
              .map(style => style.content),
            offset: new DOMMatrixReadOnly(thumb.transform === "none" ? undefined : thumb.transform).m41,
          });
        }));
      });
      for (const width of [1280, 390]) {
        await page.setViewportSize({ width, height: width === 390 ? 844 : 1024 });
        for (const checked of [false, true]) {
          if (width === 390) {
            await page.locator('label[for="id_feature_self_registration"] > span:first-child').tap();
          } else {
            await control.press("Space");
            await expect(control).toBeFocused();
          }
          await expect(control).toBeChecked({ checked });
          await expect.poll(() => page.evaluate(() => window.switchFrames.at(-1))).toEqual({
            checked, words: [checked ? '"An"' : '"Aus"'], offset: checked ? 16 : 0,
          });
        }
      }
      expect(await page.evaluate(() => window.switchFrames.length)).toBe(4);
      expect(await page.evaluate(() => window.switchTransitions)).toEqual([]);
      expect(writes).toEqual([]);
    });
});

test("tablet navigation keeps tasks and the current group on both sides of the rail breakpoint", { tag: "@cross-browser" },
  async ({ page }, { workerIndex }) => {
    await page.setViewportSize({ width: 1024, height: 768 });
    const { camp, person } = await openCamp(page, workerIndex);
    const sidebar = page.locator("#admin-sidebar");
    const more = page.locator("[data-admin-bottom-more]");
    const menu = page.locator("#admin-header-menu");
    const group = page.locator('[data-camp-nav-group="settings"]');
    await expect(page.getByRole("heading", { level: 1, name: "Übersicht" })).toBeInViewport({ ratio: 1 });
    await expect(page.locator('[data-kpi="people"]')).toBeInViewport({ ratio: 1 });
    await page.goto(`/participants/${person}/`);
    await waitForPageFonts(page, `/participants/${person}/`);
    await more.press("Enter");
    await group.locator("summary").press("Space");
    await expect(group).toHaveAttribute("open", "");
    await page.keyboard.press("Escape");
    await expect(more).toBeFocused();
    for (const width of [900, 901, 1100, 1101, 1440, 1024]) {
      await page.setViewportSize({ width, height: 768 });
      const compact = width < 1101;
      await expect(sidebar).toBeVisible({ visible: !compact });
      await expect(more).toBeVisible({ visible: compact });
      await expect(page.locator("#admin-sidebar-items")).toHaveCount(1);
      await expect((compact ? menu : sidebar).locator("#admin-sidebar-items")).toHaveCount(1);
      await expect(group).toHaveAttribute("open", "");
      await expect(page.getByRole("heading", { level: 1, name: "Kim Menütest" })).toBeInViewport({ ratio: 1 });
      await expect(page.getByText("Weitere Aktionen", { exact: true })).toBeInViewport({ ratio: 1 });
      if (compact) await more.press("Enter");
      const email = group.getByRole("link", { name: "E-Mail", exact: true });
      await expect(email).toHaveAttribute("href", `/settings/email/?lager=${camp}`);
      if (compact) {
        await email.press("Escape");
        await expect(more).toBeFocused();
      }
    }
    const breadcrumb = page.locator(".camp-context-nav").getByRole("link", { name: "Alle Lager" });
    await breadcrumb.focus();
    for (const width of [1101, 1100]) {
      await page.setViewportSize({ width, height: 768 });
      await expect(sidebar).toBeVisible({ visible: width === 1101 });
      await expect(breadcrumb).toBeFocused();
    }
  });

test("mobile More aligns permanent and collapsible groups and marks the current destination", { tag: "@cross-browser" },
  async ({ page }, { workerIndex }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openCamp(page, workerIndex);
    const footer = page.locator(".admin-bottom-nav");
    const more = footer.getByRole("button", { name: "Mehr" });
    for (const width of [320, 375, 390]) {
      await page.setViewportSize({ width, height: 844 });
      const labels = await footer.locator(":scope > *").evaluateAll(items => items.map(item => {
        const range = document.createRange();
        range.selectNodeContents(item);
        return [range.getClientRects().length, item.clientWidth >= 44, item.scrollWidth <= item.clientWidth];
      }));
      expect(labels, `navigation at ${width}px`).toEqual(Array(4).fill([1, true, true]));
    }
    const icons = await footer.locator(":scope > *").evaluateAll(items => items.map(item => {
      const icon = getComputedStyle(item, "::before");
      return [icon.maskImage.includes("image/svg+xml"), icon.width, icon.height];
    }));
    expect(icons).toEqual(Array(4).fill([true, "18px", "18px"]));
    const current = footer.getByRole("link", { name: "Übersicht" });
    await expect(current).toHaveAttribute("aria-current", "page");
    const menuIcon = () => more.evaluate(item => getComputedStyle(item, "::before").maskImage);
    const closedIcon = await menuIcon();
    await more.press("Enter");
    await expect(more).toHaveAttribute("aria-expanded", "true");
    await expect(current).toHaveCSS("box-shadow", /inset/);
    await expect(more).toHaveCSS("box-shadow", "none");
    expect(await menuIcon()).not.toBe(closedIcon);
    const menu = page.locator("#admin-header-menu");
    await expectMenuBounds(menu);
    const headings = await menu.locator("#admin-sidebar-items > details > summary, #admin-sidebar-items > section > h2, .appearance-controls > h2")
      .evaluateAll(items => items.map(item => {
        const r = item.getBoundingClientRect();
        const style = getComputedStyle(item);
        return [r.x + parseFloat(style.paddingLeft), r.height, style.fontFamily, style.fontSize, style.fontWeight, style.letterSpacing];
      }));
    expect(headings.length).toBeGreaterThanOrEqual(7);
    expect(headings[0][1]).toBeGreaterThanOrEqual(44);
    for (const heading of headings) expect(heading).toEqual(headings[0]);
    const section = menu.getByRole("heading", { name: "Kommunikation" }).locator("..");
    await expect(section.locator("summary")).toHaveCount(0);
    await expect(section.getByRole("link", { name: "Information versenden" })).toBeVisible();
    await page.setViewportSize({ width: 1024, height: 768 });
    const legal = menu.locator(".admin-legal-menu > summary");
    await legal.press("Enter");
    const imprint = menu.getByRole("link", { name: "Impressum" });
    await expect(imprint).toBeVisible();
    for (const item of await menu.locator(".nav-link:visible").all()) {
      expect((await item.boundingBox()).height, await item.innerText()).toBeGreaterThanOrEqual(44);
    }
    await imprint.press("Escape");
    await expect(imprint).toBeHidden();
    await expect(menu).toBeVisible();
    await expect(legal).toBeFocused();
    await menu.getByRole("switch", { name: "Hoher Kontrast" }).press("Space");
    await expect(page.locator("html")).toHaveAttribute("data-contrast", "high");
    await page.keyboard.press("Escape");
    await expect(more).toBeFocused();
    await expect(more).toHaveAttribute("aria-expanded", "false");
    expect(await menuIcon()).toBe(closedIcon);
    await more.press("Enter");
    await menu.getByRole("link", { name: "Betreiberbereich", exact: true }).press("Tab");
    const profile = page.locator(".admin-profile-menu");
    await expect(profile.locator("summary")).toBeFocused();
    await expect(menu).toBeHidden();
    await profile.locator("summary").press("Enter");
    await profile.getByRole("button", { name: "Abmelden" }).press("Tab");
    await expect(profile.locator(".admin-profile-menu__items")).toBeHidden();
    await expect(page.locator(":focus")).toBeInViewport();
    await page.emulateMedia({ forcedColors: "active" });
    await expect.poll(() => page.evaluate(() => matchMedia("(forced-colors: active)").matches)).toBe(true);
    const [ink, surface] = await more.evaluate(element => [
      getComputedStyle(element, "::before").backgroundColor,
      getComputedStyle(element.parentElement).backgroundColor,
    ]);
    expectContrast(ink, surface, 3);
  });

test("technical group filter explains selecting and removing permissions in German", { tag: "@cross-browser" }, async ({ page }) => {
  await openAdmin(page);
  await page.emulateMedia({ colorScheme: "dark" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/admin/auth/group/add/");
  const picker = page.locator(".selector");
  await expect(picker.locator("#id_permissions_choose_helptext")).toContainText("Berechtigungen hinzufügen");
  await expect(picker.locator("#id_permissions_remove_helptext")).toContainText("Berechtigungen entfernen");
  await expect(picker.locator("#id_permissions_add_all")).toHaveText("Alle Berechtigungen auswählen");
  await expect(picker.locator("#id_permissions_remove_all")).toHaveText("Alle Berechtigungen entfernen");
  await expectReadableText(picker.locator("#id_permissions_remove_helptext"));
  await expectReadableText(picker.locator(".selector-chosen-title label"));
  const arrows = picker.locator(".selector-chooser button");
  await expect(arrows).toHaveCount(2);
  for (const arrow of await arrows.all()) {
    const box = await arrow.boundingBox();
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);
    const title = await picker.locator(".selector-chosen-title").boundingBox();
    expect(box.y + box.height).toBeLessThanOrEqual(title.y);
  }
  const available = picker.locator("#id_permissions_from");
  const chosen = picker.locator("#id_permissions_to");
  const before = await available.locator("option").count();
  await picker.locator("#id_permissions_input").pressSequentially("Gruppe");
  await expect.poll(() => available.locator("option").count()).toBeLessThan(before);
  const [value] = await available.selectOption({ index: 0 });
  await picker.getByRole("button", { name: "Markierte Berechtigungen auswählen" }).click();
  await expect(chosen.locator("option")).toHaveCount(1);
  await chosen.selectOption(value);
  await picker.getByRole("button", { name: "Markierte Berechtigungen entfernen" }).click();
  await expect(chosen.locator("option")).toHaveCount(0);
  await expect(available.locator(`option[value="${value}"]`)).toHaveCount(1);
});

test("mobile page gutters and registration counts do not jump between tasks", { tag: "@cross-browser" },
  async ({ page }, { workerIndex }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    const { camp, person } = await openCamp(page, workerIndex);
    const url = `/camps/${camp}/`;
    for (const path of [url, url + "edit/", url + "features/", `/participants/${person}/`, url + "meals/", url + "registrations/"]) {
      await page.goto(path);
      await waitForPageFonts(page, path);
      const box = await page.locator(".admin-content").boundingBox();
      expect(box.x, path).toBe(16);
      expect(box.x + box.width, path).toBe(374);
    }
    const h1 = page.locator("#pending-registrations h1");
    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 844 });
      const size = await h1.evaluate(element => {
        const range = document.createRange();
        range.selectNodeContents(element.firstChild);
        const title = range.getBoundingClientRect();
        const count = element.querySelector(".section-count").getBoundingClientRect();
        return { lines: range.getClientRects().length, align: Math.abs((title.y + title.height / 2) - (count.y + count.height / 2)),
          over: element.scrollWidth - element.clientWidth };
      });
      expect(size.lines).toBe(1);
      expect(size.align).toBeLessThan(4);
      expect(size.over).toBeLessThanOrEqual(0);
    }
  });
