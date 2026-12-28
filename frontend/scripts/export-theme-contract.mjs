/**
 * Writes `backend/config/theme_packages/contract/theme-contract.json` from the part registry
 * (`src/lib/theme/parts.ts`):
 *
 *   npm --prefix frontend run generate:theme-contract
 *   npm --prefix frontend run generate:theme-contract -- --check
 *
 * The registry is TypeScript, so it is bundled with esbuild in memory first;
 * nothing is written next to the sources. `--check` fails when the file is
 * stale. Vitest runs the same comparison (`src/lib/theme/contract.test.ts`).
 */
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const frontendRoot = path.resolve(fileURLToPath(new URL("..", import.meta.url)));
const repoRoot = path.resolve(frontendRoot, "..");
const entry = path.join(frontendRoot, "src", "lib", "theme", "contract.ts");

/** `import text from "./x.ts?raw"`, as Vite reads it. */
const raw = {
  name: "raw",
  setup(context) {
    context.onResolve({ filter: /\?raw$/ }, ({ path: name, resolveDir }) => ({
      path: path.join(resolveDir, name.replace(/\?raw$/, "")),
      namespace: "raw",
    }));
    context.onLoad({ filter: /.*/, namespace: "raw" }, async ({ path: file }) => ({
      contents: (await readFile(file, "utf8")).replaceAll("\r\n", "\n"),
      loader: "text",
    }));
  },
};
const bundle = await build({
  entryPoints: [entry],
  plugins: [raw],
  alias: { $lib: path.join(frontendRoot, "src", "lib") },
  bundle: true,
  format: "esm",
  platform: "node",
  write: false,
  logLevel: "silent",
});
const code = Buffer.from(bundle.outputFiles[0].contents).toString("base64");
const contract = await import(`data:text/javascript;base64,${code}`);
const output = path.join(repoRoot, contract.THEME_CONTRACT_PATH);
const text = contract.serializeThemeContract();

if (process.argv.includes("--check")) {
  const current = await readFile(output, "utf8").catch(() => "");
  if (current.replaceAll("\r\n", "\n") !== text) {
    console.error(
      `${contract.THEME_CONTRACT_PATH} is stale: run npm --prefix frontend run generate:theme-contract`
    );
    process.exit(1);
  }
} else {
  await writeFile(output, text);
  console.log(`Wrote ${contract.THEME_CONTRACT_PATH}`);
}
