/**
 * The files the cabinet cannot start without: the entry and all it imports, step by step.
 * The browser learns of each only from the file before it, so on a slow network every one
 * more delays the first screen. The bundler gives a file of its own to a module that both
 * the start and a screen opened later use: a new lazy view may add ten of them, and no
 * other check notices. The `startup` group of vite.config.mjs keeps them in one file.
 */

/** The entry, the `startup` group and the bundler's own runtime. */
export const STARTUP_FILES_LIMIT = 3;

/** The names of the entry and of every file it imports at its start, in a Vite bundle. */
export function startupFiles(bundle) {
  const entry = Object.values(bundle).find((file) => file.type === "chunk" && file.isEntry);
  const names = entry ? [entry.fileName] : [];
  // The list grows while it is read: what a file imports is read in its turn.
  for (const name of names)
    for (const next of bundle[name]?.imports ?? [])
      if (bundle[next] && !names.includes(next)) names.push(next);
  return names;
}

/** Fails the build that would start the cabinet with more files than `limit`. */
export function startupFilesLimit(limit = STARTUP_FILES_LIMIT) {
  return {
    name: "minishop:startup-files",
    apply: "build",
    generateBundle(_options, bundle) {
      const names = startupFiles(bundle);
      if (names.length <= limit) return;
      this.error(
        `The cabinet starts with ${names.length} files, ${limit} are allowed ` +
          `(frontend/scripts/vite-startup-files.mjs):\n${names.join("\n")}`
      );
    },
  };
}
