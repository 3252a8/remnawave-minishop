/** Files of an appearance editor: what is exported and what comes back. */

export type JsonFile = { value: unknown } | { error: "not_json" };

/** Reads a file as JSON; what it must hold is for the editor (and the server) to say. */
export function readJsonFile(text: string): JsonFile {
  try {
    return { value: JSON.parse(text) as unknown };
  } catch {
    return { error: "not_json" };
  }
}

export function jsonFileText(value: unknown): string {
  return JSON.stringify(value, null, 2) + "\n";
}

/** Saves a JSON file in the browser. */
export function downloadJsonFile(value: unknown, fileName: string): void {
  const blob = new Blob([jsonFileText(value)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
