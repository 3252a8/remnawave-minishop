/**
 * The demo answers as the server does: the same walk through the editor, held against the
 * look of the server's own answers (tests/contracts/test_theme_demo_answers.py writes it).
 * The settings of a theme (`builder`) are compared as they are, the rest by its types.
 */
import { strToU8, zipSync } from "fflate";
import { describe, expect, it } from "vitest";
import SERVER from "./themeAnswers.generated.json";

type Answer = Record<string, unknown>;

const SETTINGS = { based_on: "dark", name: "Night", style: { spacing: { inner: 3 } } };
const PACKAGE = {
  "aurora/theme.json": { key: "aurora", names: { en: "Aurora" } },
  "aurora/builder.json": { based_on: "dark", name: "Aurora" },
  "aurora/theme-package.json": {
    schema_version: 1,
    version: "1.0.0",
    description: { en: "Lights" },
    compatibility: { theme_api: 2 },
  },
};
// Told by the theme and not by the answer: only that they are there.
const OPEN = new Set([
  "tokens",
  "variants",
  "names",
  "looks",
  "layout",
  "description",
  "catalog",
  "metadata",
  "theme",
]);
/** What only the demo says: it has no server to name a theme's files. */
const OWN = new Set(["asset_urls"]);

function look(value: unknown, name = ""): unknown {
  if (name === "builder") return value;
  if (Array.isArray(value)) return value.length ? [look(value[0])] : [];
  if (value === null || value === undefined) return "null";
  if (typeof value !== "object") return typeof value;
  if (OPEN.has(name)) return "object";
  return Object.fromEntries(
    Object.entries(value)
      .filter(([key, item]) => item !== undefined && !OWN.has(key))
      .map(([key, item]) => [key, look(item, key)])
  );
}

/** A browser cannot check a package: its report is `null` in the demo, as the API allows. */
function allowed(server: unknown, demo: unknown): unknown {
  if (Array.isArray(server)) return server.map((item, at) => allowed(item, (demo as [])?.[at]));
  if (!server || typeof server !== "object") return server;
  return Object.fromEntries(
    Object.entries(server).map(([key, item]) => {
      const own = (demo as Answer | null)?.[key];
      return [key, key === "compat" && own === null ? "null" : allowed(item, own)];
    })
  );
}

describe("the demo's answers about themes", () => {
  it("have the look of the server's", async () => {
    const { themePackageResponse } = await import("./themePackages");
    const { DEV_MOCK } = await import("../previewMock");
    const theme = (key: string) => ({ key, names: { en: key }, tokens: { bg: "#000" } });
    DEV_MOCK.config.themesCatalog = {
      default_theme: "dark",
      themes: ["dark", "ascii", "windows95"].map(theme),
    } as never;
    const ask = async (method: string, path: string, body?: unknown) =>
      (await themePackageResponse(`/admin/themes${path}`, {
        method,
        body: body instanceof FormData ? body : body && JSON.stringify(body),
      } as RequestInit)) as Answer;
    const generation = async () => (await ask("GET", "/library")).generation;

    const said: Record<string, Answer> = {};
    said["builtin"] = await ask("GET", "/builder/ascii");
    const first = { based_on: "dark", name: "Night", expected_generation: await generation() };
    said["created"] = await ask("POST", "/builder", first);
    said["opened"] = await ask("GET", "/builder/night");
    said["draft"] = await ask("PUT", "/builder/night/draft", { builder: SETTINGS });
    said["opened with a draft"] = await ask("GET", "/builder/night");
    said["saved"] = await ask("PUT", "/builder/night", {
      builder: SETTINGS,
      custom_css: "p {}",
      expected_generation: await generation(),
    });
    said["opened again"] = await ask("GET", "/builder/night");
    said["report"] = await ask("GET", "/library/ascii/compat");
    const files = Object.entries(PACKAGE).map(([name, file]) => [
      name,
      strToU8(JSON.stringify(file)),
    ]);
    const form = new FormData();
    form.append("file", new File([zipSync(Object.fromEntries(files))], "aurora.zip"));
    said["imported"] = await ask("POST", "/imports", form);
    const operation = (said["imported"].operation as { id: string }).id;
    said["installed"] = await ask("POST", `/imports/${operation}/install`, {
      choices: [{ key: "aurora" }],
      expected_generation: await generation(),
      idempotency_key: operation,
    });
    const { installations, ...library } = await ask("GET", "/library");
    for (const item of installations as { key: string }[]) said[`library: ${item.key}`] = item;
    said["library"] = library;
    said["themes"] = await ask("GET", "");

    for (const [name, answer] of Object.entries(SERVER))
      expect.soft(look(said[name]), name).toEqual(allowed(answer, said[name]));
  });
});
