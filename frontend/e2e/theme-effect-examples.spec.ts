import { execFile } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { promisify } from "node:util";
import { expect, test } from "@playwright/test";

// `scripts/build_theme_effect_examples.mjs`: an author's own effect beside the example.
const run = promisify(execFile);
const script = path.resolve("../scripts/build_theme_effect_examples.mjs");
let root = "";

test.afterAll(async () => {
  if (root) await rm(root, { recursive: true, force: true });
});

test("builds every effect of the sources folder", async () => {
  root = await mkdtemp(path.join(tmpdir(), "theme-effects-"));
  const sources = path.join(root, "examples/theme-effects-src");
  await mkdir(sources, { recursive: true });
  await writeFile(path.join(sources, "glow.ts"), "export const mount = (): number => 1;\n");
  const build = () => run(process.execPath, [script, "--root", root]);
  await expect(build()).rejects.toThrow("No package for glow.ts");
  const folder = path.join(root, "examples/theme-effects/glow");
  await mkdir(folder, { recursive: true });
  await writeFile(path.join(folder, "theme.json"), '{"key":"glow"}');
  await build();
  expect(await readFile(path.join(folder, "effects/main.js"), "utf8")).toContain("mount");
  await run(process.execPath, [script, "--root", root, "--check"]);
});
