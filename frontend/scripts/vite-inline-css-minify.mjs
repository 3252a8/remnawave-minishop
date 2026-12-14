import { transform } from "esbuild";

/**
 * A style sheet imported as text (`?inline`) ends up inside a chunk, where the
 * build's own CSS step never sees it. Minify it the way that step does.
 */
export function inlineCssMinify() {
  return {
    name: "minishop-inline-css-minify",
    enforce: "pre",
    apply: "build",
    async transform(code, id) {
      if (!/\.css\?inline$/.test(id)) return;
      const result = await transform(code, { legalComments: "none", loader: "css", minify: true });
      return { code: result.code, map: null };
    },
  };
}
