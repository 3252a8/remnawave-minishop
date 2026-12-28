<script lang="ts">
  import { onMount, untrack } from "svelte";
  import {
    EyeOff,
    Monitor,
    MoveHorizontal,
    MoveVertical,
    Sliders,
    Smartphone,
  } from "$components/ui/icons.js";
  import { Input } from "$components/ui";
  import Button from "$components/ui/button.svelte";
  import type { Translate } from "$lib/webapp/types";
  import {
    logoChannel,
    logoLimit,
    type LogoSession,
    type LogoMode,
    type LogoSize,
  } from "$lib/webapp/logoEditor";
  let { session, mark, t }: { session: LogoSession; mark: HTMLElement | undefined; t: Translate } =
    $props();
  let sizes = $state(untrack(() => structuredClone(session.sizes)));
  let mode = $state<LogoMode>(
    window.matchMedia("(min-width: 1024px)").matches ? "desktop" : "mobile"
  );
  let expanded = $state(true),
    saveState = $state<"idle" | "saving" | "done" | "unavailable">("idle");
  let rect = $state({ x: 0, y: 0, w: 0, h: 0 });
  let channel: BroadcastChannel;
  let timer: ReturnType<typeof setTimeout>;
  let drag: { axis: keyof LogoSize; position: number; size: number; value: number } | null = null;
  function measure() {
    const box = mark?.querySelector(".brand-mark")?.getBoundingClientRect();
    if (box) rect = { x: box.x, y: box.y, w: box.width, h: box.height };
  }
  onMount(() => {
    channel = new BroadcastChannel(logoChannel(session.id));
    channel.onmessage = ({ data }) => {
      if (data?.type === "applied") {
        clearTimeout(timer);
        saveState = "done";
      }
    };
    return () => {
      channel.close();
      clearTimeout(timer);
    };
  });
  $effect(() => {
    if (!mark) return;
    const target = mark;
    // The large logo of a theme's home is half as large again (theme-composition.css).
    const factor = target.closest('[data-logo="big"]') ? 1.5 : 1;
    const share = (percent: number) => String((percent / 100) * factor);
    target.style.setProperty("--home-logo-scale-effective", share(sizes[mode].height));
    target.style.setProperty("--home-logo-width-effective", share(sizes[mode].width));
    const observer = new ResizeObserver(measure);
    observer.observe(target);
    const glyph = target.querySelector(".brand-mark");
    if (glyph) observer.observe(glyph);
    measure();
    return () => {
      observer.disconnect();
      target.style.removeProperty("--home-logo-scale-effective");
      target.style.removeProperty("--home-logo-width-effective");
    };
  });
  function change(axis: keyof LogoSize, value: number) {
    if (!Number.isFinite(value)) return;
    sizes[mode][axis] = logoLimit(value);
    saveState = "idle";
  }
  function start(event: PointerEvent, axis: keyof LogoSize) {
    event.preventDefault();
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    drag = {
      axis,
      position: axis === "width" ? event.clientX : event.clientY,
      size: axis === "width" ? rect.w : rect.h,
      value: sizes[mode][axis],
    };
  }
  function move(event: PointerEvent) {
    if (!drag || !drag.size) return;
    const pos = drag.axis === "width" ? event.clientX : event.clientY;
    change(drag.axis, drag.value * (1 + (2 * (pos - drag.position)) / drag.size));
  }
  function step(event: KeyboardEvent, axis: keyof LogoSize) {
    if (!["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft"].includes(event.key)) return;
    event.preventDefault();
    change(axis, sizes[mode][axis] + (["ArrowDown", "ArrowRight"].includes(event.key) ? 5 : -5));
  }
  function apply() {
    saveState = "saving";
    channel.postMessage({ type: "apply", sizes: $state.snapshot(sizes) });
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (saveState === "saving") saveState = "unavailable";
    }, 2000);
  }
</script>

<svelte:window onresize={measure} onscroll={measure} />
{#if expanded && rect.w > 0}
  <div
    class="logo-editor-outline"
    style:left={rect.x + "px"}
    style:top={rect.y + "px"}
    style:width={rect.w + "px"}
    style:height={rect.h + "px"}
  >
    {#each ["width", "height"] as axis (axis)}
      <button
        type="button"
        class={["logo-grip", { vertical: axis === "height" }]}
        aria-label={axis === "width" ? t("wa_logo_editor_width") : t("wa_logo_editor_height")}
        onpointerdown={(event) => start(event, axis === "width" ? "width" : "height")}
        onpointermove={move}
        onlostpointercapture={() => (drag = null)}
        onkeydown={(event) => step(event, axis === "width" ? "width" : "height")}
        >{#if axis === "width"}<MoveHorizontal size={16} />{:else}<MoveVertical
            size={16}
          />{/if}</button
      >
    {/each}
  </div>
{/if}
<aside class={["logo-editor-panel", { collapsed: !expanded }]} aria-label={t("wa_logo_editor")}>
  {#if expanded}
    <header
      ><strong>{t("wa_logo_editor")}</strong><button
        type="button"
        class="toggle"
        aria-label={t("wa_logo_editor_hide")}
        onclick={() => (expanded = false)}><EyeOff size={18} /></button
      ></header
    >
    <div class="device-modes">
      <button type="button" aria-pressed={mode === "desktop"} onclick={() => (mode = "desktop")}
        ><Monitor size={15} />{t("wa_logo_editor_desktop")}</button
      >
      <button type="button" aria-pressed={mode === "mobile"} onclick={() => (mode = "mobile")}
        ><Smartphone size={15} />{t("wa_logo_editor_mobile")}</button
      >
    </div>
    <div class="sizes">
      {#each ["width", "height"] as axis (axis)}
        <label
          ><span>{axis === "width" ? t("wa_logo_editor_width") : t("wa_logo_editor_height")}</span>
          <span class="number"
            ><Input
              type="number"
              min="50"
              max="300"
              step="5"
              value={sizes[mode][axis === "width" ? "width" : "height"]}
              onchange={(event) =>
                change(
                  axis === "width" ? "width" : "height",
                  Number((event.currentTarget as HTMLInputElement).value)
                )}
            /><span>%</span></span
          ></label
        >
      {/each}
    </div>
    <Button class="primary" disabled={saveState === "saving"} onclick={apply}
      >{t("wa_logo_editor_apply")}</Button
    >
    {#if saveState === "done" || saveState === "unavailable"}<small role="status"
        >{saveState === "done" ? t("wa_logo_editor_done") : t("wa_logo_editor_unavailable")}</small
      >{/if}
  {:else}
    <button
      type="button"
      class="reopen"
      aria-label={t("wa_logo_editor")}
      title={t("wa_logo_editor")}
      onclick={() => (expanded = true)}
      ><Sliders size={18} /><span>{t("wa_logo_editor")}</span></button
    >
  {/if}
</aside>

<style>
  .logo-editor-panel {
    position: fixed;
    z-index: 40;
    right: max(16px, var(--safe-inline));
    bottom: calc(var(--bottom-nav-clearance) + 12px);
    width: min(286px, calc(100% - 32px));
    padding: 14px;
    display: grid;
    gap: 12px;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    background: var(--panel);
    box-shadow: var(--shadow-popover);
    color: var(--text);
  }
  .logo-editor-panel.collapsed {
    width: max-content;
    padding: 0;
  }
  header,
  .number,
  .reopen,
  .toggle {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  header {
    justify-content: space-between;
  }
  .toggle,
  .reopen,
  .device-modes button {
    background: transparent;
    color: var(--text);
    border: 0;
  }
  .toggle,
  .reopen {
    min-height: 36px;
    padding: 5px 10px;
  }
  .device-modes,
  .sizes {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .device-modes {
    border-radius: var(--radius);
    background: var(--panel-2);
    padding: 3px;
  }
  .device-modes button {
    padding: 5px;
    border-radius: var(--radius);
  }
  .device-modes button[aria-pressed="true"] {
    background: var(--panel);
    outline: 1px solid var(--border);
  }
  label {
    display: grid;
    gap: 3px;
    font-size: 12px;
  }
  .number :global(input) {
    min-width: 0;
  }
  small {
    color: var(--muted);
  }
  .logo-editor-outline {
    position: fixed;
    z-index: 35;
    pointer-events: none;
    outline: 1px dashed var(--accent);
  }
  .device-modes button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
  }
  .logo-grip {
    display: grid;
    place-items: center;
    padding: 0;
    position: absolute;
    right: 0;
    top: 50%;
    transform: translate(50%, -50%);
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--accent);
    border-radius: 50%;
    width: 28px;
    height: 28px;
    pointer-events: auto;
    touch-action: none;
    cursor: ew-resize;
  }
  .logo-grip.vertical {
    top: auto;
    bottom: 0;
    right: 50%;
    transform: translate(50%, 50%);
    cursor: ns-resize;
  }
  @media (max-width: 1023px) {
    .logo-editor-panel.collapsed {
      top: calc(var(--content-safe-area-top) + 52px);
      bottom: auto;
    }
    .reopen {
      width: 44px;
      height: 44px;
      justify-content: center;
    }
    .reopen span {
      display: none;
    }
  }
  @media (min-width: 1024px) {
    .logo-editor-panel {
      top: max(24px, var(--content-safe-area-top));
      bottom: auto;
      right: 24px;
    }
  }
</style>
