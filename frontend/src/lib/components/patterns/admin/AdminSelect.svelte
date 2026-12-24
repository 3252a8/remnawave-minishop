<script lang="ts">
  import { Check, ChevronDown, LockKeyhole } from "$components/ui/icons.js";
  import { Select } from "$components/ui/primitives.js";
  import { controlSizeClass, type ControlSize } from "$components/ui/controlSize";
  import { cn } from "$lib/utils.js";
  import { dynamicComponent } from "$lib/../admin/adminLazyComponents";
  import type { Snippet } from "svelte";
  import { SELECT_ITEM_ICONS, type SelectItemIcon } from "./selectItemIcons";

  type SelectItem = {
    value: string;
    label: string;
    disabled?: boolean;
    locked?: boolean;
    swatch?: string;
    group?: string;
    /** Neutral icon name; an unknown name simply renders no glyph. */
    icon?: SelectItemIcon | string;
  };
  type Props = {
    value?: string;
    multipleValues?: string[];
    onMultipleValuesChange?: (values: string[]) => void;
    items?: SelectItem[];
    ariaLabel?: string;
    placeholder?: string;
    triggerIcon?: Snippet;
    disabled?: boolean;
    side?: "bottom" | "left" | "right" | "top";
    align?: "center" | "end" | "start";
    sideOffset?: number;
    collisionPadding?: number;
    onValueChange?: (value: string) => void;
    onOpen?: () => void;
    class?: string;
    contentClass?: string;
    controlSize?: ControlSize;
  };

  let {
    value = $bindable(""),
    multipleValues,
    onMultipleValuesChange,
    items = [],
    ariaLabel = "",
    placeholder = "",
    triggerIcon,
    disabled = false,
    side = "bottom",
    align = "start",
    sideOffset = 6,
    collisionPadding = 12,
    onValueChange = () => {},
    onOpen,
    class: className = "",
    contentClass = "",
    controlSize,
  }: Props = $props();

  const selected = $derived(items.find((item) => item.value === value));

  function iconFor(name: string | undefined): unknown {
    return name ? SELECT_ITEM_ICONS[name] : undefined;
  }

  const selectedIcon = $derived(multipleValues ? undefined : iconFor(selected?.icon));
  const triggerLabel = $derived(
    (multipleValues
      ? multipleValues
          .map((entry) => items.find((item) => item.value === entry)?.label || entry)
          .join(", ")
      : selected?.label) || placeholder
  );
  let safeAreaPadding = $state<{
    top: number;
    right: number;
    bottom: number;
    left: number;
  } | null>(null);
  const effectiveCollisionPadding = $derived(
    safeAreaPadding
      ? {
          top: collisionPadding + safeAreaPadding.top,
          right: collisionPadding + safeAreaPadding.right,
          bottom: collisionPadding + safeAreaPadding.bottom,
          left: collisionPadding + safeAreaPadding.left,
        }
      : collisionPadding
  );

  function updateCollisionPadding(open: boolean) {
    if (!open) return;
    onOpen?.();
    const screen = document.querySelector<HTMLElement>(".admin-screen-wrap");
    if (!screen) return;
    const style = getComputedStyle(screen);
    safeAreaPadding = {
      top: Number.parseFloat(style.paddingTop || "0"),
      right: Number.parseFloat(style.paddingRight || "0"),
      bottom: Number.parseFloat(style.paddingBottom || "0"),
      left: Number.parseFloat(style.paddingLeft || "0"),
    };
  }

  function handleValueChange(next: string) {
    value = next;
    onValueChange(next);
  }
</script>

{#if multipleValues !== undefined}
  <Select.Root
    type="multiple"
    value={multipleValues}
    {items}
    {disabled}
    onOpenChange={updateCollisionPadding}
    onValueChange={onMultipleValuesChange}
  >
    {@render selectParts()}
  </Select.Root>
{:else}
  <Select.Root
    type="single"
    {value}
    {items}
    {disabled}
    onOpenChange={updateCollisionPadding}
    onValueChange={handleValueChange}
  >
    {@render selectParts()}
  </Select.Root>
{/if}

{#snippet selectParts()}
  <Select.Trigger
    class={cn("admin-select-trigger", controlSizeClass(controlSize), className)}
    data-control-size={controlSize}
    aria-label={ariaLabel || placeholder}
    title={triggerIcon ? [ariaLabel, triggerLabel].filter(Boolean).join(" — ") : undefined}
  >
    {#if triggerIcon}
      <span class="admin-select-trigger-icon" aria-hidden="true">{@render triggerIcon()}</span>
    {:else}
      {#if !multipleValues && selected?.swatch}<span
          class="select-swatch"
          style:background={selected.swatch}
          aria-hidden="true"
        ></span>{/if}
      {#if selectedIcon}
        {const SelectedIcon = $derived(dynamicComponent(selectedIcon))}
        <SelectedIcon size={14} class="admin-select-item-icon" />
      {/if}
      <span class="admin-select-value" title={multipleValues ? triggerLabel : undefined}
        >{triggerLabel}</span
      >
      <ChevronDown size={14} class="admin-select-icon" />
    {/if}
  </Select.Trigger>
  <Select.Portal>
    <Select.Content
      class={cn("admin-select-content", contentClass)}
      {side}
      {align}
      {sideOffset}
      collisionPadding={effectiveCollisionPadding}
    >
      <Select.Viewport class="admin-select-viewport">
        {#each items as item, index (item.value)}
          {#if item.group && item.group !== items[index - 1]?.group}
            <div class="admin-select-group-label" aria-hidden="true">{item.group}</div>
          {/if}
          {const itemIcon = $derived(iconFor(item.icon))}
          <Select.Item
            value={item.value}
            label={item.label}
            disabled={item.disabled}
            class="admin-select-item"
          >
            {#if item.swatch}<span
                class="select-swatch"
                style:background={item.swatch}
                aria-hidden="true"
              ></span>{/if}
            {#if itemIcon}
              {const ItemIcon = $derived(dynamicComponent(itemIcon))}
              <ItemIcon size={14} class="admin-select-item-icon" />
            {/if}
            <span>{item.label}</span>
            {#if item.locked}
              <LockKeyhole size={14} class="admin-select-item-lock" />
            {/if}
            <Check size={14} class="admin-select-item-check" />
          </Select.Item>
        {/each}
      </Select.Viewport>
    </Select.Content>
  </Select.Portal>
{/snippet}

<style>
  :global(.admin-select-trigger):has(> .admin-select-trigger-icon) {
    width: 36px;
    flex: 0 0 36px;
    justify-content: center;
    padding: 0;
  }
  .admin-select-trigger-icon {
    display: inline-flex;
  }
  /* The label takes the free space, so a swatch or an icon before it does not
     push it to the middle of the trigger. */
  .admin-select-value {
    flex: 1 1 auto;
    text-align: left;
  }
  .select-swatch {
    display: inline-block;
    width: 0.8rem;
    height: 0.8rem;
    flex: none;
    border-radius: 50%;
    box-shadow: inset 0 0 0 1px currentColor;
  }
  /* A group reads as a section: the caption is paired with a hairline that
     runs to the edge, and every group after the first is separated from the
     items above it. */
  .admin-select-group-label {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--admin-muted, currentColor);
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 0.5rem 0.625rem 0.3rem;
  }

  .admin-select-group-label::after {
    content: "";
    flex: 1 1 auto;
    height: 1px;
    background: var(--admin-border, currentColor);
  }

  .admin-select-group-label:not(:first-child) {
    margin-top: 4px;
    border-top: 1px solid var(--admin-border, currentColor);
    padding-top: 0.6rem;
  }

  :global(.admin-select-item-lock) {
    margin-left: auto;
    opacity: 0.7;
  }

  :global(.admin-select-item-icon) {
    flex: 0 0 auto;
    opacity: 0.85;
  }
</style>
