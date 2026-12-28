<script lang="ts">
  import AdminButton from "$components/patterns/admin/AdminButton.svelte";
  import {
    showToastSample,
    toastParts,
    TOAST_EDGES,
    TOAST_SIDES,
    withToastPlace,
    type ToastEdge,
    type ToastSide,
  } from "$lib/admin/themeDialogsEditor.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";

  // Where the short notices of the cabinet appear: one picture of a computer and a phone, a
  // place on it is a button, and the same by the edge and the side. Every choice shows a
  // notice in the preview; the side is a computer's, as a phone gives a notice its width.
  let {
    at,
    builder,
    baseLooks,
    ondevice,
    onshow,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    baseLooks: Record<string, string>;
    ondevice?: (device: "phone" | "desktop") => void;
    onshow?: () => void;
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const now = $derived(toastParts(builder, baseLooks));
  const edgeName = (edge: ToastEdge) => at(`theme_builder_dialogs_toasts_${edge}`);
  const sideName = (side: ToastSide) => at(`theme_builder_dialogs_toasts_${side}`);

  function place(edge: ToastEdge, side: ToastSide, device?: "phone" | "desktop") {
    onchange(withToastPlace(builder, edge, side));
    if (device) ondevice?.(device);
    showToastSample();
  }
</script>

<section class="cb-card" data-section="dialogs-toasts">
  <h3>{at("theme_builder_dialogs_toasts")}</h3>
  <div class="cb-card-body">
    <div class="toast-place" role="group" aria-label={at("theme_builder_dialogs_toasts_picture")}>
      <div class="toast-screen is-desktop">
        <span class="toast-rail" aria-hidden="true"></span>
        <span class="toast-page" aria-hidden="true"><i></i><i></i><i></i></span>
        {#each TOAST_EDGES as edge (edge)}
          {#each TOAST_SIDES as side (side)}
            <button
              type="button"
              class="toast-slot"
              data-edge={edge}
              data-side={side}
              aria-pressed={now.edge === edge && now.side === side}
              aria-label={`${edgeName(edge)}, ${sideName(side).toLowerCase()}`}
              title={`${edgeName(edge)}, ${sideName(side).toLowerCase()}`}
              onclick={() => place(edge, side, "desktop")}><span></span></button
            >
          {/each}
        {/each}
      </div>
      <div class="toast-screen is-phone">
        <span class="toast-page" aria-hidden="true"><i></i><i></i><i></i></span>
        {#each TOAST_EDGES as edge (edge)}
          <button
            type="button"
            class="toast-slot"
            data-edge={edge}
            aria-pressed={now.edge === edge}
            aria-label={at("theme_builder_dialogs_toasts_on_phone", { edge: edgeName(edge) })}
            title={at("theme_builder_dialogs_toasts_on_phone", { edge: edgeName(edge) })}
            onclick={() => place(edge, now.side, "phone")}><span></span></button
          >
        {/each}
      </div>
    </div>
    <BuilderSettingRow label={at("theme_builder_dialogs_toasts_edge")}>
      <BuilderSegmented
        label={at("theme_builder_dialogs_toasts_edge")}
        labelHidden
        value={now.edge}
        items={TOAST_EDGES.map((value) => ({ value, label: edgeName(value) }))}
        onchange={(value) => place(value as ToastEdge, now.side)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      label={at("theme_builder_dialogs_toasts_side")}
      hint={at("theme_builder_dialogs_toasts_side_hint")}
    >
      <BuilderSegmented
        label={at("theme_builder_dialogs_toasts_side")}
        labelHidden
        value={now.side}
        items={TOAST_SIDES.map((value) => ({ value, label: sideName(value) }))}
        onchange={(value) => place(now.edge, value as ToastSide, "desktop")}
      />
    </BuilderSettingRow>
    <div class="toast-show">
      <AdminButton
        data-toast-sample=""
        onclick={() => {
          showToastSample();
          onshow?.();
        }}>{at("theme_builder_dialogs_toasts_show")}</AdminButton
      >
    </div>
  </div>
</section>

<style>
  .toast-place {
    display: flex;
    align-items: flex-end;
    justify-content: center;
    gap: clamp(14px, 5%, 32px);
    padding: 20px 16px;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-bg);
  }
  .toast-screen {
    --ink: color-mix(in srgb, var(--admin-text) 9%, transparent);
    position: relative;
    display: grid;
    overflow: hidden;
    border: 1.5px solid color-mix(in srgb, var(--admin-text) 34%, transparent);
    background: color-mix(in srgb, var(--admin-text) 4%, var(--admin-bg));
  }
  .is-desktop {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    grid-template-rows: 1fr 1fr;
    flex: 0 1 320px;
    min-width: 0;
    height: 180px;
    padding-left: 13%;
    border-radius: 10px;
  }
  .is-phone {
    grid-template-rows: 1fr 1fr;
    flex: none;
    width: 84px;
    height: 164px;
    border-radius: 14px;
  }
  /* What stands on the screen: the menu at the left of a computer and a few cards. */
  .toast-rail {
    position: absolute;
    inset: 0 auto 0 0;
    width: 13%;
    background: var(--ink);
  }
  .toast-page {
    position: absolute;
    top: 50%;
    right: 26%;
    left: 39%;
    display: grid;
    gap: 5px;
    transform: translateY(-50%);
  }
  .is-phone .toast-page {
    right: 12px;
    left: 12px;
  }
  .toast-page i {
    height: 14px;
    border-radius: 4px;
    background: var(--ink);
  }
  .toast-page i:first-child {
    width: 60%;
    height: 7px;
  }
  .toast-slot {
    position: relative;
    display: flex;
    min-width: 0;
    padding: 8px;
    border: 0;
    background: transparent;
    cursor: pointer;
  }
  .toast-slot[data-edge="top"] {
    align-items: flex-start;
  }
  .toast-slot[data-edge="bottom"] {
    align-items: flex-end;
  }
  .toast-slot[data-side="center"] {
    justify-content: center;
  }
  .toast-slot[data-side="right"] {
    justify-content: flex-end;
  }
  .toast-slot span {
    width: min(100%, 72px);
    height: 20px;
    border: 1.5px dashed color-mix(in srgb, var(--admin-text) 30%, transparent);
    border-radius: 6px;
    transition:
      background-color 160ms ease,
      border-color 160ms ease;
  }
  .is-phone .toast-slot span {
    width: 100%;
  }
  .toast-slot:hover span {
    border-color: color-mix(in srgb, var(--admin-text) 62%, transparent);
    background: color-mix(in srgb, var(--admin-text) 8%, transparent);
  }
  /* The chosen place holds a notice: a filled plate with its line of words. */
  .toast-slot[aria-pressed="true"] span {
    border: 1.5px solid var(--accent);
    background:
      linear-gradient(var(--accent), var(--accent)) 8px center / 55% 3px no-repeat,
      color-mix(in srgb, var(--accent) 22%, var(--admin-surface));
  }
  .toast-slot:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -3px;
    border-radius: 10px;
  }
  .toast-show {
    display: flex;
    justify-content: flex-end;
  }
  @media (max-width: 540px) {
    .toast-place {
      gap: 12px;
      padding: 14px 10px;
    }
    .is-desktop {
      height: 150px;
    }
    .is-phone {
      width: 70px;
      height: 138px;
    }
    .toast-slot {
      padding: 6px 4px;
    }
  }
</style>
