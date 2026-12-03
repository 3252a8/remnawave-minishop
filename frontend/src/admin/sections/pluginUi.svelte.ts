/**
 * Host UI kit for runtime plugin views (`props.ui`). Plugin bundles render their own
 * DOM and cannot import Core components; these factories mount the real ones, so
 * a plugin's selects and messages look and behave like the rest of the admin.
 */

import { mount, unmount } from "svelte";
import AdminSelect from "$components/patterns/admin/AdminSelect.svelte";
import { adminToast } from "../adminToast";

export type PluginSelectItem = { value: string; label: string; disabled?: boolean };

export type PluginSelectOptions = {
  value: string;
  items: PluginSelectItem[];
  ariaLabel?: string;
  placeholder?: string;
  disabled?: boolean;
  onChange?: (value: string) => void;
};

export type PluginControl<Options> = {
  update(options: Partial<Options>): void;
  destroy(): void;
};

export interface PluginUi {
  version: 1;
  /** Mount a Core select into `target` (the element must stay in the view). */
  select(target: HTMLElement, options: PluginSelectOptions): PluginControl<PluginSelectOptions>;
  /** Show a short admin toast. */
  toast(message: string): void;
}

/** One kit per mounted view; `dispose` removes controls the plugin forgot to destroy. */
export function createPluginUi(): { ui: PluginUi; dispose: () => void } {
  const controls = new Set<PluginControl<PluginSelectOptions>>();

  function select(
    target: HTMLElement,
    options: PluginSelectOptions
  ): PluginControl<PluginSelectOptions> {
    let onChange = options.onChange;
    const props = $state({
      value: options.value,
      items: options.items,
      ariaLabel: options.ariaLabel ?? "",
      placeholder: options.placeholder ?? "",
      disabled: options.disabled ?? false,
      controlSize: "md" as const,
      onValueChange: (value: string) => {
        props.value = value;
        onChange?.(value);
      },
    });
    let instance: ReturnType<typeof mount> | null = mount(AdminSelect, { target, props });
    const control: PluginControl<PluginSelectOptions> = {
      update(next) {
        if ("onChange" in next) onChange = next.onChange;
        if (next.value !== undefined) props.value = next.value;
        if (next.items !== undefined) props.items = next.items;
        if (next.ariaLabel !== undefined) props.ariaLabel = next.ariaLabel;
        if (next.placeholder !== undefined) props.placeholder = next.placeholder;
        if (next.disabled !== undefined) props.disabled = next.disabled;
      },
      destroy() {
        if (!instance) return;
        void unmount(instance);
        instance = null;
        controls.delete(control);
      },
    };
    controls.add(control);
    return control;
  }

  return {
    ui: { version: 1, select, toast: adminToast },
    dispose() {
      for (const control of [...controls]) control.destroy();
    },
  };
}
