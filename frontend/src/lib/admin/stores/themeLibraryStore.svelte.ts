import type { components } from "../../api/openapi.generated";
import {
  buildThemeImportPath,
  buildThemeEffectsPath,
  buildThemeInstallPath,
  buildThemeLibraryItemPath,
  buildThemeRollbackPath,
  buildThemePreviewPath,
  buildThemePreviewUploadPath,
} from "../../webapp/themeApiPaths";
import type { ApiClient } from "../../webapp/publicApi";
import { adminErrorMessage } from "../errors";
import { changedElsewhere } from "../themeBuilderApi";
import {
  normalizeThemeImportFailure,
  refusedThemeFiles,
  type ThemeImportFailure,
} from "../themeImportReport.js";

export type ThemeInstallation = components["schemas"]["ThemeInstallation"];
export type ThemeImport = components["schemas"]["ImportRecord"];
export type ThemeCandidate = components["schemas"]["Candidate"];
type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

export function createThemeLibraryStore(options: {
  api: ApiClient["api"];
  apiBlob?: ApiClient["apiBlob"];
  onChanged: () => Promise<void>;
  at: Translate;
  flash: (text: string) => void;
}) {
  const { api, apiBlob, onChanged, at, flash } = options;
  let installations = $state<ThemeInstallation[]>([]);
  let generation = $state(0);
  let writable = $state(true);
  let busy = $state(false);
  let error = $state("");
  /** Why the library itself could not be read; goes with the next reading. */
  let unread = $state("");
  let failure = $state<ThemeImportFailure | null>(null);
  let operation = $state<ThemeImport | null>(null);
  let idempotencyKey = "";
  let pollController: AbortController | null = null;

  function message(value: unknown): string {
    return adminErrorMessage(
      value,
      at,
      at("appearance_operation_failed", {}, "Theme operation failed.")
    );
  }
  async function load() {
    try {
      const result = await api("/admin/themes/library");
      if (!result?.ok) throw result;
      installations = result.installations || [];
      generation = result.generation;
      writable = result.writable;
      unread = "";
    } catch (cause) {
      unread = message(cause);
    }
  }
  /** Reads the library again; what could not be read is said on the page, not thrown. */
  async function refresh() {
    try {
      await onChanged();
    } catch (cause) {
      unread = message(cause);
      return;
    }
    await load();
  }
  async function run(action: () => Promise<void>) {
    if (busy) return;
    busy = true;
    error = "";
    failure = null;
    try {
      await action();
    } catch (cause) {
      if (!(cause instanceof DOMException && cause.name === "AbortError")) {
        failure = normalizeThemeImportFailure(cause);
        error = message(cause);
        flash(error);
        // Another tab changed the library: it is read again, so the same step can be repeated.
        if (changedElsewhere(cause)) await refresh();
      }
    } finally {
      busy = false;
    }
  }
  async function inspect(source: File | { url: string; ref: string; subdir: string }) {
    await run(async () => {
      operation = null;
      idempotencyKey = crypto.randomUUID();
      let body: FormData | string;
      if (source instanceof File) {
        if (!source.name.toLowerCase().endsWith(".zip")) throw { error: "zip_required" };
        if (source.size > 20 * 1024 * 1024) throw { error: "archive_too_large" };
        body = new FormData();
        body.append("file", source);
      } else {
        body = JSON.stringify({ source_type: "repository", ...source });
      }
      pollController?.abort();
      const controller = new AbortController();
      pollController = controller;
      let result = await api("/admin/themes/imports", {
        method: "POST",
        body,
        signal: controller.signal,
      });
      if (!result?.ok) throw result;
      operation = result.operation;
      const deadline = Date.now() + 120_000;
      while (operation && ["downloading", "validating"].includes(operation.state || "")) {
        await new Promise<void>((resolve, reject) => {
          const abort = () => {
            clearTimeout(timer);
            reject(new DOMException("Aborted", "AbortError"));
          };
          const timer = setTimeout(() => {
            controller.signal.removeEventListener("abort", abort);
            resolve();
          }, 1500);
          if (controller.signal.aborted) abort();
          else controller.signal.addEventListener("abort", abort, { once: true });
        });
        if (Date.now() > deadline) throw { error: "import_interrupted" };
        result = await api(buildThemeImportPath(operation.id), { signal: controller.signal });
        if (!result?.ok) throw result;
        operation = result.operation;
      }
      if (operation?.state === "failed") {
        throw { error: operation.error, detail: operation.detail };
      }
      await load();
    });
  }
  async function cancel() {
    pollController?.abort();
    const left = operation;
    operation = null;
    error = "";
    failure = null;
    // The window closes without an answer too: the server drops an import nobody finished.
    if (left && left.state !== "installed")
      await api(buildThemeImportPath(left.id), { method: "DELETE" }).catch(() => undefined);
  }
  async function install(choices: components["schemas"]["InstallChoice"][]) {
    let success = false;
    await run(async () => {
      if (!operation) return;
      const result = await api(buildThemeInstallPath(operation.id), {
        method: "POST",
        body: JSON.stringify({
          choices,
          expected_generation: generation,
          idempotency_key: idempotencyKey,
        }),
      });
      if (!result?.ok) throw result;
      operation = { ...operation, state: "installed", installed: result.keys };
      await refresh();
      const refused = refusedThemeFiles(result);
      flash(
        refused.count
          ? refused.templates
            ? at(
                "theme_templates_refused_notice",
                { files: refused.templates },
                "The theme is installed, but some of its purchase templates were not taken. {files}"
              )
            : at(
                "theme_files_refused_notice",
                { count: refused.count },
                "The theme is installed; the media library did not take {count} of its pictures, so they are missing."
              )
          : at(
              "appearance_demo_installed_notice",
              { count: result.keys?.length || 0 },
              "Themes installed: {count}."
            )
      );
      success = true;
    });
    return success;
  }
  async function mutate(key: string, action: "remove" | "rollback") {
    let success = false;
    const send = () =>
      action === "remove"
        ? api(buildThemeLibraryItemPath(key), {
            method: "DELETE",
            body: JSON.stringify({ expected_generation: generation }),
          })
        : api(buildThemeRollbackPath(key), {
            method: "POST",
            body: JSON.stringify({ expected_generation: generation }),
          });
    /** The version of the theme the owner decided about. */
    const version = () => {
      const item = installations.find((entry) => entry.key === key);
      return `${item?.digest} ${item?.metadata?.version}`;
    };
    await run(async () => {
      const seen = version();
      let result = await send();
      if (!result?.ok && changedElsewhere(result)) {
        // The library changed, not this theme (a new picture of its card, another theme made
        // active): the step is what the owner meant, and goes again.
        await refresh();
        if (version() !== seen) throw result;
        result = await send();
      }
      if (!result?.ok) throw result;
      await refresh();
      success = true;
    });
    return success;
  }
  async function exportThemes(keys: string[], includeOverrides = false, newKey?: string) {
    await run(async () => {
      if (!apiBlob) throw { error: "theme_export_unavailable" };
      const exportKey = keys.length === 1 && newKey === keys[0] ? undefined : newKey;
      const blob = await apiBlob("/admin/themes/export", {
        method: "POST",
        body: JSON.stringify({
          keys,
          include_overrides: includeOverrides,
          new_key: exportKey || null,
        }),
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      const only = keys.length === 1 ? newKey || keys[0] : "";
      const version = installations.find((item) => item.key === keys[0])?.version;
      anchor.download = only
        ? [only, version].filter(Boolean).join("-") + ".zip"
        : "minishop-themes.zip";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
    });
  }
  async function setEffects(item: ThemeInstallation, enabled: boolean) {
    await run(async () => {
      const result = await api(buildThemeEffectsPath(item.key), {
        method: "PUT",
        body: JSON.stringify({
          expected_generation: generation,
          enabled,
          effects_digest: item.effects_digest,
          effects_policy: item.effects_policy,
        }),
      });
      if (!result?.ok) throw result;
      await refresh();
    });
  }
  async function preview(key: string, variant: "light" | "dark", importId?: string) {
    if (!apiBlob) throw { error: "theme_preview_unavailable" };
    const blob = await apiBlob(buildThemePreviewPath(key, variant, importId));
    return URL.createObjectURL(blob);
  }
  async function previewEffects(key: string, importId?: string) {
    if (!apiBlob) throw { error: "theme_preview_unavailable" };
    const path = importId
      ? `/admin/themes/imports/${encodeURIComponent(importId)}/effects-preview/${encodeURIComponent(key)}`
      : `/admin/themes/library/${encodeURIComponent(key)}/effects-preview`;
    return (await apiBlob(path)).text();
  }
  async function uploadPreview(key: string, file: Blob): Promise<string> {
    const body = new FormData();
    body.append("file", file, "preview.webp");
    const result = await api(buildThemePreviewUploadPath(key), { method: "POST", body });
    if (!result?.ok) throw result;
    const previewUrl = result.preview_url;
    if (typeof previewUrl !== "string") throw { error: "theme_preview_invalid" };
    // The picture made a new state of the library: the catalogue is read with it, or the next
    // step (making the theme active) would be sent against the old state and refused.
    await refresh();
    return previewUrl;
  }
  return {
    get installations() {
      return installations;
    },
    get generation() {
      return generation;
    },
    get writable() {
      return writable;
    },
    get busy() {
      return busy;
    },
    get error() {
      return error || unread;
    },
    get failure() {
      return failure;
    },
    get operation() {
      return operation;
    },
    syncGeneration(value: number) {
      generation = value;
    },
    load,
    refresh,
    inspect,
    cancel,
    install,
    setEffects,
    mutate,
    exportThemes,
    preview,
    previewEffects,
    uploadPreview,
    message,
    notify: flash,
  };
}
export type ThemeLibraryStore = ReturnType<typeof createThemeLibraryStore>;
