import path from "node:path";
import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";
import { accordionLifecycleFix } from "./scripts/vite-accordion-lifecycle.mjs";
import { inlineCssMinify } from "./scripts/vite-inline-css-minify.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.resolve(__dirname, "src");
const templateDir = path.resolve(__dirname, "../backend/bot/app/web/templates");

// The build has one style sheet per bundle, loaded by everybody. The checkout
// template editor is opened by few, so its components carry their styles.
const ownStylesDir = path.resolve(srcDir, "admin/sections/appearance/checkout");

function firstPartyRunesOptions({ filename }) {
  if (filename && path.resolve(filename).startsWith(srcDir)) {
    return path.resolve(filename).startsWith(ownStylesDir)
      ? { runes: true, css: "injected" }
      : { runes: true };
  }
}

export default defineConfig(({ command, mode }) => {
  const isAdminBuild = mode === "admin";
  const isDocsDemoBuild = mode === "docs-demo";
  const nodeEnv = command === "build" ? "production" : "development";
  const outputBase = isAdminBuild
    ? "subscription_webapp_admin"
    : isDocsDemoBuild
      ? "subscription_webapp_docs_demo"
      : "subscription_webapp";
  const entry = isAdminBuild
    ? "src/adminEntry.ts"
    : isDocsDemoBuild
      ? "src/docsDemoEntry.ts"
      : "src/main.ts";

  return {
    experimental: {
      renderBuiltUrl(filename, { hostType }) {
        if (hostType === "js" && filename.startsWith(`${outputBase}.relationships-layout`)) {
          return { relative: true };
        }
      },
    },
    define: {
      "process.env.NODE_ENV": JSON.stringify(nodeEnv),
    },
    resolve: {
      alias: [
        { find: "$lib", replacement: path.resolve(__dirname, "src/lib") },
        { find: "$components", replacement: path.resolve(__dirname, "src/lib/components") },
        // Route both published plugin entry shapes through the explicit native
        // worker adapter; the bundled fake worker cannot run inside a worker.
        {
          find: /^elkjs(?:\/lib\/elk\.bundled\.js)?$/,
          replacement: path.resolve(__dirname, "src/admin/sections/users/relationshipElk.ts"),
        },
      ],
    },
    plugins: [
      accordionLifecycleFix(),
      inlineCssMinify(),
      tailwindcss(),
      svelte({
        dynamicCompileOptions: firstPartyRunesOptions,
      }),
    ],
    worker: {
      format: "es",
      rolldownOptions: {
        output: {
          // Workers use the same served, same-origin chunk namespace as the
          // admin module; no assets/ route or blob: CSP exception is needed.
          entryFileNames: `${outputBase}.relationships-layout.[hash].js`,
          chunkFileNames: `${outputBase}.relationships-layout-[name].[hash].js`,
        },
      },
    },
    build: {
      outDir: templateDir,
      emptyOutDir: false,
      minify: false,
      sourcemap: false,
      cssCodeSplit: false,
      lib: {
        entry: path.resolve(__dirname, entry),
        name: isAdminBuild ? "SubscriptionWebAppAdmin" : "SubscriptionWebApp",
        // Every bundle ships as an ES module so a screen the customer has not
        // opened yet can stay in its own chunk. The shells load it with
        // `<script type="module">`.
        formats: ["es"],
        fileName: () => `${outputBase}.js`,
        cssFileName: outputBase,
      },
      rolldownOptions: {
        checks: {
          pluginTimings: false,
        },
        output: {
          // `[name]` comes from the chunk's entry module, so `foo.svelte.ts`
          // would put a second dot in the file name — and every consumer
          // (the aiohttp route, the nginx copy, the docs demo) matches chunk
          // names segment by segment. Flattening it here keeps one dot before
          // the hash no matter what a source file is called.
          chunkFileNames: (chunkInfo) =>
            `${outputBase}.${String(chunkInfo.name || "chunk").replace(/[^A-Za-z0-9_-]+/g, "-")}.[hash].js`,
          manualChunks: (id) => {
            const normalizedId = id.split(path.sep).join("/");
            if (!normalizedId.includes("/node_modules/")) return;
            // Keep the editor out of both startup bundles. Support, messages
            // and document editing load these dependencies on demand.
            if (
              normalizedId.includes("/node_modules/@tiptap/") ||
              normalizedId.includes("/node_modules/prosemirror-") ||
              normalizedId.includes("/node_modules/orderedmap/") ||
              normalizedId.includes("/node_modules/w3c-keyname/") ||
              normalizedId.includes("/node_modules/rope-sequence/")
            ) {
              return "richtext";
            }
            if (!isAdminBuild) return;
            if (normalizedId.includes("/node_modules/cytoscape/")) return "admin-graph";
            if (normalizedId.includes("/node_modules/uplot/")) return "admin-chart";
            return "admin-vendor";
          },
          assetFileNames: (assetInfo) => {
            if (assetInfo.name && assetInfo.name.endsWith(".css")) {
              return `${outputBase}.css`;
            }
            return `${outputBase}.[name][extname]`;
          },
        },
      },
    },
  };
});
