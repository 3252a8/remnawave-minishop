import { describe, expect, it, vi } from "vitest";

import { startupFiles, startupFilesLimit } from "../../../scripts/vite-startup-files.mjs";

const chunk = (fileName: string, imports: string[] = [], isEntry = false) => ({
  type: "chunk",
  fileName,
  imports,
  isEntry,
});
const bundle = (...files: ReturnType<typeof chunk>[]) => ({
  ...Object.fromEntries(files.map((file) => [file.fileName, file])),
  "main.css": { type: "asset", fileName: "main.css" },
});

describe("the files the cabinet starts with", () => {
  const files = bundle(
    chunk("main.js", ["startup.js", "outside"], true),
    chunk("startup.js", ["runtime.js"]),
    chunk("runtime.js", ["startup.js"]),
    chunk("HomeStageView.js", ["startup.js", "facts.js"]),
    chunk("facts.js")
  );

  it("are the entry and all it imports, not what a screen opens later", () => {
    expect(startupFiles(files)).toEqual(["main.js", "startup.js", "runtime.js"]);
  });

  it("over the limit stop the build and are named", () => {
    const build = (limit: number) => {
      const error = vi.fn();
      startupFilesLimit(limit).generateBundle.call({ error }, {}, files);
      return error;
    };
    expect(build(3)).not.toHaveBeenCalled();
    expect(build(2)).toHaveBeenCalledOnce();
    expect(build(2).mock.calls[0][0]).toMatch(/starts with 3 files, 2 are allowed[^]*runtime\.js/);
  });
});
