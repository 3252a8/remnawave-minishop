import {
  test,
  expect,
  type FrameLocator,
  type Locator,
  type Page,
  type TestInfo,
} from "@playwright/test";
import { writeFileSync } from "node:fs";
import sharp from "sharp";

import registry from "../src/lib/theme/visibleEffects.json" with { type: "json" };
import builtins from "../src/lib/checkout/builtinLayouts.generated.json" with { type: "json" };
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import {
  ASCII_THEME,
  DEFAULT_DARK_THEME,
  WINDOWS_95_THEME,
} from "../src/lib/webapp/previewMock/themes";

// Every value of every setting of builder.json changes what its screen shows. One
// page holds the real Mini App in its builder preview, the same channel the theme editor
// uses; each value is one message and one picture, without a reload. A value is compared
// with the theme without the setting and with the other values of the field.

type Value = unknown;
type Check =
  | { kind: "pixels" }
  | { kind: "style"; selector: string; property: string }
  | { kind: "attribute"; selector: string; name: string }
  | { kind: "property"; selector: string; name: string }
  /** The number is a distance on the screen, and the frame shows that very distance. */
  | { kind: "measure"; what: "edge" | "gap" }
  /** The columns of six the block takes, as the value says for the device of the record. */
  | { kind: "measure"; what: "width"; block: string };
type Pending = { value: Value; base?: Base; stage: string; reason: string };
type Field = {
  screen: string;
  device?: "phone" | "desktop";
  /** The same as `device`; the newer name. */
  viewport?: "phone" | "desktop";
  /** What to do on the screen before the picture, by name (ACTIONS). */
  action?: string;
  region?: string;
  /** The demo data of the screen instead of its own (`?mock=`): a state of the customer. */
  mock?: string;
  /** Settings the field needs around it, for the base and every value alike. */
  with?: Record<string, Value>;
  /** A disclosure to open before the picture (it is opened only when closed). */
  open?: string;
  /** The sample window of the cabinet open over the screen (the editor's «Windows»). */
  sample?: boolean;
  /** What the demo's shop has nothing for, drawn as examples (the editor does it too). */
  examples?: boolean;
  check?: Check;
  bases?: Base[];
  values: Value[];
  same?: Partial<Record<Base, Value>>;
  threshold?: number;
  /** How far a channel must go to count as changed (24 of 255; less for a texture). */
  tone?: number;
  pending?: Pending[];
  /** The other places the setting names, each compared by itself. */
  claims?: (Partial<Field> & { what: string })[];
  /** The place of a claim, in the report. */
  what?: string;
  /** Records may carry keys a later stage reads; unknown ones are left alone. */
  [key: string]: unknown;
};
type Base = "dark" | "windows95" | "ascii";
type Shot = { kind: "pixels"; image: Buffer } | { kind: "value"; value: string };
type Finding = {
  field: string;
  base: Base;
  value: string;
  against: string;
  change: number;
  pending?: Pending;
};

const FIELDS = registry.fields as unknown as Record<string, Field>;
const THRESHOLD = registry.threshold;
const BASES = { dark: DEFAULT_DARK_THEME, windows95: WINDOWS_95_THEME, ascii: ASCII_THEME };
const SIZES = { phone: { width: 390, height: 844 }, desktop: { width: 1280, height: 800 } };
const HOST = "/demo/runtime/visible-effects-host.html";
const APP = "/demo/runtime/";
/** The demo data a screen needs to show its settings at all (devices to list, …). */
const MASK = (registry as { mask?: string[] }).mask || [];
const SCREEN_QUERY = (registry as { screens?: Record<string, string> }).screens || {};
const KEY = "visible-effects";
const CHECKOUT = (builtins as Record<string, unknown>).showcase;

const label = (value: Value) => JSON.stringify(value);
const deviceOf = (field: Field) => field.viewport || field.device || "phone";

/**
 * What a record's `action` does on the screen before the picture. A new kind of record
 * adds its own entry here; an unknown name fails, so a typo is not a silent pass.
 */
const ACTIONS: Record<string, (app: FrameLocator, field: Field) => Promise<void>> = {
  /** Opens the disclosure `open` names, if it is closed. */
  disclose: async (app, field) => {
    if (typeof field.open !== "string") throw new Error("action «disclose» needs `open`");
    const toggle = app.locator(field.open).first();
    if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
  },
  /** The sample notice the message asked for, once the one before is gone. */
  toast: async (app) => {
    await expect(app.locator("[data-sonner-toast]")).toHaveCount(1, { timeout: 8000 });
    await app.locator("[data-sonner-toast]").first().page().waitForTimeout(500);
  },
};
let shotCount = 0;
let toastCount = 0;

/** `path` as in the registry; `name[]` is the first item of a list. */
function put(builder: Record<string, unknown>, path: string, value: Value) {
  const keys = path.replaceAll("[]", ".0").split(".");
  let node = builder;
  keys.slice(0, -1).forEach((key, index) => {
    node[key] ??= keys[index + 1] === "0" ? [] : {};
    node = node[key] as Record<string, unknown>;
  });
  node[keys[keys.length - 1]] = structuredClone(value);
}

function withSetting(field: Field, path: string, value: Value, base: Base) {
  const builder: Record<string, unknown> = { schema_version: 1, theme_api: 2, based_on: base };
  for (const [around, aroundValue] of Object.entries(field.with || {}))
    put(builder, around, aroundValue);
  if (value !== undefined) put(builder, path, value);
  return builder;
}

/** What the editor would send for this theme: the catalogue, the scheme and the screen. */
function message(field: Field, builder: Record<string, unknown>, base: Base) {
  const entry = builderThemeEntry(KEY, builder as never, BASES[base]) as {
    active_variant?: string;
  };
  const device = deviceOf(field);
  return {
    type: "minishop:builder-preview",
    key: KEY,
    catalog: {
      default_theme: KEY,
      themes: [DEFAULT_DARK_THEME, WINDOWS_95_THEME, ASCII_THEME, entry],
    },
    css: "",
    variant: entry.active_variant === "light" ? "light" : "dark",
    screen: field.screen === "checkout" ? "home" : field.screen,
    dialog_sample: field.sample === true,
    toast_sample: field.action === "toast" ? (toastCount += 1) : 0,
    examples: field.examples === true,
    checkout:
      field.screen === "checkout"
        ? { layout: CHECKOUT, scenario: "first_purchase", device, language: "ru" }
        : null,
  };
}

async function openHost(page: Page, device: "phone" | "desktop", screen: string, mock = "") {
  const { width, height } = SIZES[device];
  // A screen's own address and demo data (`devices?mock=devices`), in the builder preview.
  const address = mock ? `app/?mock=${mock}` : SCREEN_QUERY[screen] || "app/?";
  const src = `${APP}${address}${address.endsWith("?") ? "" : "&"}preview=builder`;
  await page.setViewportSize({ width: width + 20, height: height + 20 });
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0;background:#888">
<iframe src="${src}" style="border:0;width:${width}px;height:${height}px;display:block"></iframe>
<script>
  window.ready = false;
  addEventListener("message", (event) => {
    if (event.data && event.data.type === "minishop:builder-preview-ready") window.ready = true;
  });
</script></body></html>`,
    })
  );
  await page.goto(HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
}

async function send(page: Page, payload: unknown) {
  await page.evaluate((data) => {
    const frame = document.querySelector("iframe")!.contentWindow!;
    frame.postMessage(data, location.origin);
  }, payload);
}

function same(a: Buffer, b: Buffer) {
  return a.length === b.length && a.equals(b);
}

/** A picture once the frame has stopped changing: two in a row alike. */
async function settled(target: Locator, mask: Locator[], centred: boolean): Promise<Buffer> {
  const options = { animations: "disabled" as const, mask, maskColor: "#ff00ff" };
  // A region stands in the middle of its screen in every shot, again while it still grows
  // (a list just opened): wherever the last value left the scroll, the menu would cover
  // another part of it and count as a change.
  const shot = async () => {
    if (centred)
      await target.evaluate((node) =>
        node.scrollIntoView({ block: "center", behavior: "instant" })
      );
    // The whole screen is shown from its top: it may be longer than the frame (the blocks
    // of plugins), and an action or a value before may have left it scrolled.
    else
      await target.evaluate((node) => {
        const { document } = (node as HTMLIFrameElement).contentWindow!;
        for (const item of document.querySelectorAll("*")) if (item.scrollTop) item.scrollTop = 0;
      });
    return target.screenshot(options);
  };
  let last = await shot();
  for (let attempt = 0; attempt < 8; attempt += 1) {
    await target.page().waitForTimeout(120);
    const next = await shot();
    if (same(last, next)) return next;
    last = next;
  }
  return last;
}

async function shoot(page: Page, field: Field): Promise<Shot> {
  const app = page.frameLocator("iframe");
  await expect(app.locator(".app-shell")).toBeVisible();
  await expect(app.locator("html[data-look-pending]")).toHaveCount(0);
  if (field.screen === "checkout")
    await expect(app.locator(".checkout-preview-overlay .checkout").first()).toBeVisible();
  // `open` alone is the disclosure action, as the first records wrote it.
  const action = field.action ?? (field.open ? "disclose" : "");
  if (action) {
    const run = ACTIONS[action];
    if (!run) throw new Error(`unknown action «${action}» in visibleEffects.json`);
    await run(app, field);
  }
  await page.evaluate(() => document.querySelector("iframe")!.contentDocument!.fonts.ready);
  const check = field.check || { kind: "pixels" };
  if (check.kind === "pixels") {
    // The home screen stands at its top, as it opens: a region measured before may have
    // scrolled it or a box around it, and the whole picture would count as a change.
    if (field.screen === "home" && !field.region)
      await app.locator(".home-layout").evaluate((layout) => {
        for (let node: Element | null = layout; node; node = node.parentElement) node.scrollTop = 0;
      });
    const target = field.region ? app.locator(field.region).first() : page.locator("iframe");
    // What moves by itself (the demo's animated mark) is covered, not compared.
    const mask = MASK.map((selector) => app.locator(selector));
    await expect(target, `${field.region ?? "the screen"} is drawn`).toBeVisible();
    const image = await settled(target, mask, Boolean(field.region));
    if (process.env.VISIBLE_SHOTS) {
      const shot = test.info().outputPath(`${field.screen}-${++shotCount}.png`);
      writeFileSync(shot, image);
    }
    return { kind: "pixels", image };
  }
  if (check.kind === "measure") {
    const distance = () =>
      check.what === "width"
        ? app.locator("body").evaluate(columns, check.block)
        : app.locator("body").evaluate(distances, check.what);
    // The theme sent just now takes the place of the last one, measured before.
    if (check.what === "width") await page.waitForTimeout(250);
    let last = await distance();
    // The blocks come with their data and grow into their places.
    await expect
      .poll(async () => {
        const before = last;
        last = await distance();
        return last !== "" && last === before;
      })
      .toBe(true);
    return { kind: "value", value: last };
  }
  const node = app.locator(check.selector).first();
  await expect(node).toBeAttached();
  await page.waitForTimeout(200);
  const value = await node.evaluate((element, spec) => {
    if (spec.kind === "style") return getComputedStyle(element).getPropertyValue(spec.property);
    if (spec.kind === "attribute") return element.getAttribute(spec.name) ?? "";
    return JSON.stringify((element as unknown as Record<string, unknown>)[spec.name]);
  }, check);
  return { kind: "value", value: String(value) };
}

/**
 * The distances of the blocks drawn now, each once: from the sides of the screen (`edge`)
 * or from a block to the next one under it (`gap`). A block is what has a border or a fill
 * of its own: a card, a button of the group, the page of a plugin. Two joined into one
 * line are at 0.
 */
function distances(body: HTMLElement, what: "edge" | "gap"): string {
  const blocks: DOMRect[] = [];
  const walk = (node: Element, depth: number) => {
    for (const child of node.children) {
      if (!child.checkVisibility() || child.getBoundingClientRect().height < 3) continue;
      const style = getComputedStyle(child);
      const filled =
        style.backgroundImage !== "none" || !/(, 0\)|\/ 0\))$/.test(style.backgroundColor);
      if (filled || parseFloat(style.borderTopWidth) > 0)
        blocks.push(child.getBoundingClientRect());
      else if (depth < 6) walk(child, depth + 1);
    }
  };
  const cells = body.querySelectorAll(".home-cell, .screen-cell");
  // The screen of the core itself has no cells: known once its cards are there.
  if (!cells.length)
    return body.querySelector('main [data-part-base="card"]') ? "the core's own" : "";
  for (const cell of cells) walk(cell, 0);
  const found = new Set<number>();
  for (const block of blocks) {
    if (what === "edge") {
      found.add(Math.round(block.left)).add(Math.round(innerWidth - block.right));
      continue;
    }
    const under = blocks
      .filter((other) => other.top >= block.bottom - 3 && other !== block)
      .filter((other) => other.left < block.right - 4 && other.right > block.left + 4)
      .map((other) => other.top - block.bottom);
    if (under.length) found.add(Math.max(0, Math.round(Math.min(...under))));
  }
  return [...found].sort((a, b) => a - b).join(", ");
}

/** The columns of six a block takes of its row; "" until it is drawn. */
function columns(body: HTMLElement, block: string): string {
  // The screen of the core itself has no cells: known once its cards are there.
  if (!body.querySelector(".home-cell, .screen-cell"))
    return body.querySelector('main [data-part-base="card"]') ? "the core's own" : "";
  const cell = body.querySelector(`:is(.home-cell, .screen-cell)[data-block="${block}"]`);
  const row = cell?.parentElement?.getBoundingClientRect().width ?? 0;
  const own = cell?.getBoundingClientRect().width ?? 0;
  return row && own ? String(Math.round((own / row) * 6)) : "";
}

/** What a record that is measured must show for a value. */
function measured(field: Field, value: Value): string {
  const check = field.check;
  if (check?.kind !== "measure" || check.what !== "width") return String(value);
  type Block = { type: string; width?: number; phone_width?: number };
  const own = (value as Block[]).find(({ type }) => type === check.block);
  return String((deviceOf(field) === "phone" ? own?.phone_width : own?.width) ?? 6);
}

/** The share of the picture that changed (0…1); for a value, 1 when it differs. */
async function change(a: Shot, b: Shot, tone = 24): Promise<number> {
  if (a.kind === "value" || b.kind === "value")
    return a.kind === "value" && b.kind === "value" && a.value === b.value ? 0 : 1;
  const [x, y] = await Promise.all(
    [a.image, b.image].map((image) => sharp(image).raw().toBuffer({ resolveWithObject: true }))
  );
  if (x.info.width !== y.info.width || x.info.height !== y.info.height) return 1;
  const channels = x.info.channels;
  let changed = 0;
  for (let at = 0; at < x.data.length; at += channels) {
    for (let channel = 0; channel < 3; channel += 1) {
      if (Math.abs(x.data[at + channel] - y.data[at + channel]) > tone) {
        changed += 1;
        break;
      }
    }
  }
  return changed / (x.info.width * x.info.height);
}

function pendingFor(field: Field, base: Base, value: Value): Pending | undefined {
  return field.pending?.find(
    (item) => label(item.value) === label(value) && (item.base || "dark") === base
  );
}

const noises: { field: string; base: Base; noise: number }[] = [];

async function measure(page: Page, name: string, field: Field): Promise<Finding[]> {
  const findings: Finding[] = [];
  const shown = field.what ? `${name}: ${field.what}` : name;
  for (const base of field.bases || ["dark"]) {
    const shots = new Map<string, Shot>();
    for (const value of [undefined, ...field.values]) {
      await send(page, message(field, withSetting(field, name, value, base), base));
      shots.set(label(value), await shoot(page, field));
    }
    // The base once more: what changes by itself is not an effect.
    await send(page, message(field, withSetting(field, name, undefined, base), base));
    const again = await shoot(page, field);
    const noise = await change(shots.get(label(undefined))!, again, field.tone);
    noises.push({ field: name, base, noise });
    const first = shots.get(label(undefined))!;
    if (noise > 0 && first.kind === "pixels" && again.kind === "pixels") {
      const file = test.info().outputPath(`noise-${name}-${base}`);
      writeFileSync(`${file}-1.png`, first.image);
      writeFileSync(`${file}-2.png`, again.image);
    }
    if (field.check?.kind === "measure") {
      for (const value of field.values) {
        const shot = shots.get(label(value))!;
        if (shot.kind === "value" && shot.value === measured(field, value)) continue;
        const against = shot.kind === "value" ? `what is drawn, ${shot.value}` : "";
        findings.push({ field: shown, base, value: label(value), against, change: 0 });
      }
      continue;
    }
    const limit = Math.max(field.threshold ?? THRESHOLD, noise * 4);
    const baseline = shots.get(label(undefined))!;
    for (const [index, value] of field.values.entries()) {
      const shot = shots.get(label(value))!;
      // The value the base already has may look as the base; every other must not.
      const against = [
        ...(label(field.same?.[base]) === label(value) ? [] : [[undefined, baseline] as const]),
        ...field.values.slice(index + 1).map((other) => [other, shots.get(label(other))!] as const),
      ];
      for (const [other, shotOther] of against) {
        const amount = await change(shot, shotOther, field.tone);
        if (amount > limit) continue;
        findings.push({
          field: shown,
          base,
          value: label(value),
          against: other === undefined ? "base" : label(other),
          change: amount,
          pending: pendingFor(field, base, value) ?? pendingFor(field, base, other),
        });
      }
    }
  }
  return findings;
}

function report(testInfo: TestInfo, findings: Finding[]) {
  const rows = findings.map(
    (item) =>
      `| ${item.field} | ${item.base} | ${item.value} | ${item.against} | ${(item.change * 100).toFixed(3)}% | ${item.pending ? `${item.pending.stage}: ${item.pending.reason}` : "—"} |`
  );
  return testInfo.attach("visible-effects.md", {
    contentType: "text/markdown",
    body: [
      "| Поле | Основа | Значение | Против | Изменение | Ожидает |",
      "|---|---|---|---|---|---|",
      ...rows,
    ].join("\n"),
  });
}

const groups = new Map<string, [string, Field][]>();
const records = Object.entries(FIELDS).flatMap(([name, field]) => [
  [name, field] as const,
  // A claim is the field in another place: its own marks of the base do not go with it.
  ...(field.claims || []).map(
    (claim) => [name, { ...field, pending: undefined, region: undefined, ...claim }] as const
  ),
]);
for (const [name, field] of records) {
  // One part of a long group: VISIBLE_FIELDS="^style\\.nav" (a pattern of the names).
  if (process.env.VISIBLE_FIELDS && !new RegExp(process.env.VISIBLE_FIELDS).test(name)) continue;
  const group = `${field.screen}${field.mock ? ` (${field.mock})` : ""} · ${deviceOf(field)}`;
  groups.set(group, [...(groups.get(group) || []), [name, field]]);
}

test.describe.configure({ mode: "parallel" });

for (const [group, fields] of groups) {
  test(`every setting shows on ${group}`, async ({ page }, testInfo) => {
    test.setTimeout(600_000);
    await openHost(page, deviceOf(fields[0][1]), fields[0][1].screen, fields[0][1].mock);
    const findings: Finding[] = [];
    for (const [name, field] of fields) findings.push(...(await measure(page, name, field)));
    await report(testInfo, findings);
    const unexpected = findings.filter((item) => !item.pending);
    expect(unexpected, "values that change nothing on their screen").toEqual([]);
    // A pending value that shows by now leaves the list.
    const pending = fields.flatMap(([name, field]) =>
      (field.pending || []).map((item) => `${name} ${item.base || "dark"} ${label(item.value)}`)
    );
    const stillPending = new Set(
      findings
        .filter((item) => item.pending)
        .map((item) => `${item.field} ${item.base} ${label(item.pending!.value)}`)
    );
    expect(
      pending.filter((item) => !stillPending.has(item)),
      "pending values that show now"
    ).toEqual([]);
  });
}

test("glass leaves the main button of a purchase template as the template draws it", async ({
  page,
}) => {
  const field: Field = { screen: "checkout", values: [] };
  await openHost(page, "phone", "checkout");
  const button = page
    .frameLocator("iframe")
    .locator('.checkout-preview-overlay [data-part-base="button"].btn-primary')
    .last();
  for (const variant of ["dark", "light"]) {
    const looks: string[] = [];
    for (const kind of [undefined, "glass", "crystal"]) {
      const builder = withSetting(field, "style.material.kind", kind, "dark");
      await send(page, { ...message(field, builder, "dark"), variant });
      const shell = page.frameLocator("iframe").locator(`.app-shell.theme-${variant}`);
      await expect(shell).toBeVisible();
      if (kind)
        await expect(
          page.frameLocator("iframe").locator(`[data-material="${kind}"]`).first()
        ).toBeAttached();
      await expect(button).toBeVisible();
      // A change of the scheme passes over to the button's colours in a moment.
      await button.evaluate((node) =>
        Promise.all(node.getAnimations().map((motion) => motion.finished.catch(() => {})))
      );
      looks.push(
        await button.evaluate((node) => {
          const style = getComputedStyle(node);
          return [style.backgroundImage, style.backgroundColor, style.color].join(" | ");
        })
      );
    }
    // Its fill and its text: neither is lost, nor taken from the shell's accent. By day the
    // core fills it with one dark colour and writes in white, as in the cabinet.
    if (variant === "dark") expect(looks[0]).toContain("gradient");
    else
      expect(looks[0]).toMatch(
        /^none \| (?!.*(?:rgba\(0, 0, 0, 0\)|\/ 0\))).+ \| rgb\(255, 255, 255\)$/
      );
    expect(looks, variant).toEqual([looks[0], looks[0], looks[0]]);
  }
});

test("the text over the accent of the light scheme shows on the button the theme has", async ({
  page,
}) => {
  await openHost(page, "phone", "home");
  const button = page
    .frameLocator("iframe")
    .locator('[data-part="home.actions"] .btn-primary')
    .first();
  const drawn = async (base: Base, ink?: string) => {
    const tokens = { accent: "#15130f", ...(ink ? { accent_contrast: ink } : {}) };
    const builder = withSetting(
      { screen: "home", values: [] },
      "style.variants.light.tokens",
      tokens,
      base
    );
    const sent = message({ screen: "home", values: [] }, builder, base);
    await send(page, { ...sent, variant: "light" });
    await expect(page.frameLocator("iframe").locator(".app-shell.theme-light")).toBeVisible();
    await page.waitForTimeout(400);
    return button.evaluate((node) => {
      const style = getComputedStyle(node);
      return {
        fill: `${style.backgroundImage} ${style.backgroundColor} ${style.borderTopColor}`,
        text: style.color,
      };
    });
  };
  for (const base of ["dark", "windows95"] as const) {
    const plain = await drawn(base);
    const own = await drawn(base, "#ece8de");
    // The fill is chosen only by the owner; the text is the one named.
    expect(own.fill, base).toBe(plain.fill);
    expect(own.text, base).toBe("rgb(236, 232, 222)");
    expect(plain.text, base).toBe("rgb(255, 255, 255)");
  }
});
