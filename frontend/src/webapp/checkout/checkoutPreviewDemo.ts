/**
 * Docs demo only: `?checkout_preview=<template>&scenario=&device=&lang=` draws
 * the admin editor's live preview on its own, in a fixed box, for screenshots
 * and end-to-end checks of the preview component. Like `checkout_layout=`,
 * the template may be a JSON patch of a built-in:
 * `?checkout_preview={"based_on":"compact","scenarios":{...}}`.
 * `&focus=methods` points at a block, as the editor does.
 */
import { mount } from "svelte";
import {
  CHECKOUT_SCENARIOS,
  type CheckoutBlockType,
  type CheckoutLayout,
  type CheckoutScenario,
} from "$lib/checkout/layout.js";
import { demoCheckoutLayout } from "$lib/checkout/demoData.js";
import { demoPurchaseDescription } from "$lib/webapp/mockApi/settings";
import CheckoutLayoutPreview from "./CheckoutLayoutPreview.svelte";

function previewLayout(value: string, language: string): CheckoutLayout {
  const fallback = demoCheckoutLayout("showcase", language)!;
  if (!value.trim().startsWith("{")) return demoCheckoutLayout(value, language) || fallback;
  try {
    const patch = JSON.parse(value) as Record<string, unknown>;
    const base = demoCheckoutLayout(String(patch.based_on || "showcase"), language) || fallback;
    return { ...base, ...patch, key: String(patch.key || "demo") } as CheckoutLayout;
  } catch {
    return fallback;
  }
}

export function mountCheckoutPreviewDemo(target: HTMLElement, params: URLSearchParams): void {
  const language = String(params.get("lang") || "ru");
  const layout = previewLayout(String(params.get("checkout_preview") || "showcase"), language);
  const requested = String(params.get("scenario") || "first_purchase");
  const scenario = (CHECKOUT_SCENARIOS as readonly string[]).includes(requested)
    ? (requested as CheckoutScenario)
    : "first_purchase";
  const device = params.get("device") === "desktop" ? "desktop" : "phone";
  const focused = params.get("focus") as CheckoutBlockType | null;
  const box = document.createElement("div");
  box.className = "checkout-preview-demo-box";
  box.style.cssText = `position:relative;margin:24px auto;width:${device === "phone" ? 390 : 1280}px;height:${device === "phone" ? 844 : 800}px;border:1px solid var(--border);border-radius:16px;overflow:hidden`;
  target.append(box);
  mount(CheckoutLayoutPreview, {
    target: box,
    props: {
      layout,
      scenario,
      device,
      language,
      description: demoPurchaseDescription(language),
      focus: focused && { type: focused, stamp: 1 },
    },
  });
}
