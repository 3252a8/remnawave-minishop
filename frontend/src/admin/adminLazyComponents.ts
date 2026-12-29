import type { Component } from "svelte";

import type { AdminSectionDescriptor } from "./sections/registry";

// Only extension descriptors arrive without concrete props. Keep static imports typed.
export type DynamicComponent = Component<Record<string, unknown>>;

export function dynamicComponent(component: unknown): DynamicComponent {
  return component as DynamicComponent;
}

export function componentFromModule(value: unknown): DynamicComponent | null {
  const component =
    value && typeof value === "object" && "default" in value ? value.default : value;
  return typeof component === "function" ? dynamicComponent(component) : null;
}

export function createAdminSectionComponentLoader() {
  const loadedSectionComponents = new Map<string, DynamicComponent>();

  async function load(section: AdminSectionDescriptor): Promise<DynamicComponent> {
    const cached = loadedSectionComponents.get(section.id);
    if (cached) return cached;
    const component = componentFromModule(section.component ?? (await section.loadComponent?.()));
    if (!component) throw new Error(`admin_section_component_missing:${section.id}`);
    loadedSectionComponents.set(section.id, component);
    return component;
  }

  function warm(section: AdminSectionDescriptor): void {
    if (loadedSectionComponents.has(section.id) || section.component) return;
    void load(section).catch(() => {});
  }

  return { load, warm };
}

export function loadDynamicComponent<T>(
  current: T | null,
  importer: () => Promise<{ default: T }>,
  assign: (component: T) => void
): void {
  if (current) return;
  void importer().then((module) => assign(module.default));
}
