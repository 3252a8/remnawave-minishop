<script lang="ts">
  import type { CheckoutBlockType, CheckoutLayout, CheckoutScenario } from "$lib/checkout/layout";
  import { glassView } from "$lib/appearance/art/glass";
  import { builtinGlassName, builtinPictureName, pictureView } from "$lib/appearance/art/pictures";
  import { resolveCheckoutScenario } from "$lib/checkout/resolve";

  // A miniature of a checkout window drawn from the template's own settings:
  // window kind and the light behind it, steps, the main blocks of the screen,
  // the pay button and the first tariff accent. No screenshot to go stale.
  let {
    layout,
    scenario = "first_purchase",
  }: { layout: CheckoutLayout; scenario?: CheckoutScenario } = $props();

  const resolved = $derived(resolveCheckoutScenario(layout, scenario));
  const block = (type: CheckoutBlockType) => resolved.blocks.find((item) => item.type === type);
  const view = (type: CheckoutBlockType) => block(type)?.view || "";
  const windowKind = $derived(resolved.window.phone);
  // A renewal keeps its tariff: the choice shows only when the tariff is gone.
  const current = $derived(scenario === "renewal" ? block("tariffs")?.current || "none" : "none");
  const tariffs = $derived(scenario === "renewal" ? "" : view("tariffs"));
  const periods = $derived(view("periods"));
  const addons = $derived(scenario === "addon" ? view("addons") : "");
  const amount = $derived(view("amount"));
  // Where little else is drawn, the payment methods tell the templates apart.
  const methods = $derived(
    scenario === "addon" || scenario === "balance_topup" ? view("methods") : ""
  );
  const figures = $derived(Boolean(block("tariffs")?.figures));
  const ribbon = $derived(scenario === "gift" && Boolean(block("tariffs")?.ribbon));
  // The picture behind the window: the screen's, a tariff's, or the first of the set.
  const picture = $derived.by(() => {
    if (resolved.backdrop !== "picture") return "";
    const looks = Object.values(layout.tariffs || {}).map((look) => look.image);
    const name = [resolved.picture, ...looks, "builtin:wave"].find((item) =>
      builtinPictureName(item)
    );
    const view = pictureView(name, "dark");
    return view ? `url("${view.url}"), url("${view.tiny}")` : "";
  });
  // The object on the stage: the screen's, a tariff's, or the first of the figures.
  const object = $derived.by(() => {
    if (resolved.backdrop !== "object") return "";
    const looks = Object.values(layout.tariffs || {}).map((look) => look.image);
    const name = [resolved.picture, ...looks, "builtin:crystal"]
      .map(builtinGlassName)
      .find(Boolean);
    return name ? glassView(name, { tone: "dark" }).small : "";
  });
  const accent = $derived(
    Object.values(layout.tariffs || {}).find((look) => look.accent)?.accent || ""
  );
</script>

{#snippet cells(kind: string, count: number)}
  <span class={`cb-thumb-${kind}`}
    >{#each { length: count }, index (index)}<i class={{ "is-on": index === 0 }}></i>{/each}</span
  >
{/snippet}

<div
  class="cb-thumb"
  data-window={windowKind}
  data-backdrop={resolved.backdrop}
  data-tariffs={tariffs}
  data-periods={periods}
  data-summary={view("summary")}
  data-edges={resolved.surface.edges}
  data-lead={resolved.surface.lead}
  data-tiles={resolved.surface.tiles}
  style:--cb-thumb-card={accent || null}
  style:--cb-thumb-picture={picture || null}
  aria-hidden="true"
>
  {#if windowKind !== "page"}<i class="cb-thumb-backdrop"></i>{/if}
  {#if object}<img class="cb-thumb-object" src={object} alt="" loading="lazy" />{/if}
  <div class="cb-thumb-panel">
    {#if windowKind === "sheet"}<i class="cb-thumb-grip"></i>{/if}
    {#if resolved.flow === "steps"}
      <span class="cb-thumb-steps"><i class="is-on"></i><i class="is-on"></i><i></i></span>
    {/if}
    <i class="cb-thumb-title" data-view={view("header")}></i>
    {#if current === "poster" || tariffs === "poster" || amount === "strip" || addons === "strip"}
      <span class="cb-thumb-poster"><b></b><i></i></span>
    {:else if current !== "none"}
      <span class="cb-thumb-current" data-view={current}><b></b><i></i><i class="is-on"></i></span>
    {/if}
    {#if tariffs === "carousel"}
      <span class={["cb-thumb-carousel", { "has-figures": figures, "has-ribbon": ribbon }]}
        ><i></i><i class="is-on"><b></b></i><i></i></span
      >
    {:else if tariffs === "grid"}
      {@render cells("grid", 4)}
    {:else if tariffs === "pair"}
      <span class="cb-thumb-pair"><i><b></b></i><i class="is-on"><b></b></i></span>
    {:else if tariffs === "tabs"}
      {@render cells("tabs", 4)}
      <i class="cb-thumb-card"></i>
    {:else if tariffs && tariffs !== "poster"}
      {@render cells("list", scenario === "tariff_change" ? 2 : 3)}
    {/if}
    {#if view("compare") === "changes"}
      <span class="cb-thumb-changes"><i></i><b></b><i></i><b></b></span>
    {/if}
    {#if periods === "strip"}
      {@render cells("strip", 4)}
    {:else if periods === "switch" || periods === "row"}
      {@render cells("switch", 4)}
    {:else if periods === "featured"}
      <span class="cb-thumb-featured"><i></i><i></i><i></i><i class="is-on"></i></span>
    {:else if periods === "list"}
      {@render cells("list is-small", 2)}
    {:else if periods}
      {@render cells("grid is-small", 4)}
    {/if}
    {#if addons && addons !== "strip" && block("addons")?.result}
      <span class="cb-thumb-changes"><i></i><b></b></span>
    {/if}
    {#if addons === "stepper"}
      <span class="cb-thumb-stepper"><i></i><b></b><b></b></span>
    {:else if addons === "strip"}
      {@render cells("strip", 3)}
    {:else if addons === "cards"}
      {@render cells("tiles", 3)}
    {:else if addons}
      {@render cells("list", 2)}
    {/if}
    {#if scenario === "tariff_change" && view("strategy") === "strip"}
      {@render cells("strip", 2)}
    {:else if scenario === "tariff_change"}
      {@render cells(view("strategy") === "tiles" ? "grid is-small" : "list is-small", 2)}
    {:else if amount === "strip"}
      {@render cells("strip", 4)}
    {:else if amount}
      <i class="cb-thumb-amount" data-view={amount}></i>
      {@render cells("switch", 4)}
    {:else if view("delivery") === "strip"}
      {@render cells("strip", 2)}
    {:else if view("delivery") === "tiles"}
      {@render cells("grid is-small", 2)}
    {/if}
    {#if methods === "tiles" || methods === "grid"}
      {@render cells("tiles is-small", 3)}
    {:else if methods === "list"}
      {@render cells("list is-small", 2)}
    {:else if methods}
      <i class="cb-thumb-line"></i>
    {/if}
    {#if view("summary") === "bar"}
      <span class="cb-thumb-bar"><i></i><i></i><b class="cb-thumb-pay"></b></span>
    {:else}
      <i class="cb-thumb-pay"></i>
    {/if}
  </div>
</div>

<style>
  .cb-thumb {
    /* Miniatures show the template palette independently of the admin theme. */
    --cb-paper: #040606;
    --cb-studio: #08060f;
    --cb-glow: #5b45b8;
    --cb-iris: #b18cff;
    --cb-ink: #eaf6ff;
    --cb-muted: #93a7b4;
    --cb-thumb-line: var(--admin-border);
    --cb-thumb-fill: var(--admin-surface-2);
    position: relative;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    width: 132px;
    height: 168px;
    box-sizing: border-box;
    overflow: hidden;
    border: 1px solid var(--admin-border-strong);
    border-bottom: 0;
    border-radius: 12px 12px 0 0;
    background: color-mix(in srgb, var(--admin-bg) 75%, black);
  }
  .cb-thumb i,
  .cb-thumb b {
    display: block;
  }
  .cb-thumb-backdrop {
    position: absolute;
    inset: 8px 8px auto;
    height: 22px;
    border-radius: 4px;
    background: var(--cb-thumb-fill);
    opacity: 0.5;
  }
  .cb-thumb-panel {
    position: relative;
    display: flex;
    flex-direction: column;
    gap: 5px;
    padding: 8px 9px;
    background: var(--admin-surface);
  }
  /* The light in the tariff's colour reaches down to the first choice. */
  .cb-thumb[data-backdrop="tariff"] .cb-thumb-panel {
    background:
      radial-gradient(
        95% 78px at 50% 30px,
        color-mix(in srgb, var(--cb-thumb-card, var(--accent)) 42%, transparent),
        transparent
      ),
      var(--admin-surface);
  }
  .cb-thumb[data-window="sheet"] .cb-thumb-panel {
    padding-top: 6px;
    border-top: 1px solid var(--admin-border-strong);
    border-radius: 10px 10px 0 0;
  }
  .cb-thumb[data-window="center"] .cb-thumb-panel {
    margin: 0 7px 20px;
    border: 1px solid var(--admin-border-strong);
    border-radius: 8px;
  }
  .cb-thumb[data-window="page"] .cb-thumb-panel {
    flex: 1;
    padding-top: 10px;
  }
  .cb-thumb[data-window="page"] .cb-thumb-panel > :last-child {
    margin-top: auto;
  }
  .cb-thumb-grip {
    align-self: center;
    width: 18px;
    height: 2px;
    border-radius: 1px;
    background: var(--admin-border-strong);
  }
  .cb-thumb-steps {
    display: flex;
    gap: 4px;
  }
  .cb-thumb-steps i {
    flex: 1;
    height: 3px;
    border-radius: 2px;
    background: var(--cb-thumb-line);
  }
  .cb-thumb-steps i.is-on {
    background: var(--accent);
  }
  .cb-thumb-title {
    width: 55%;
    height: 5px;
    border-radius: 3px;
    background: var(--admin-border-strong);
  }
  .cb-thumb-title[data-view="caption"] {
    width: 34%;
    height: 3px;
  }
  /* The picture fills the top of the window and trails off behind the name. */
  .cb-thumb[data-backdrop="picture"] .cb-thumb-panel {
    background: linear-gradient(transparent 46%, var(--cb-paper) 74%);
  }
  .cb-thumb[data-backdrop="picture"] {
    background: var(--cb-thumb-picture) 50% 0 / 100% auto no-repeat var(--cb-paper);
  }
  .cb-thumb[data-backdrop="picture"] {
    --cb-thumb-line: #cfe8ff50;
  }
  /* A glass object in the dark, with the name on a plate under it. */
  .cb-thumb[data-backdrop="object"] {
    --cb-thumb-line: #ffffff2e;
    background:
      radial-gradient(
        60% 34% at 50% 33%,
        color-mix(in srgb, var(--cb-glow) 40%, transparent),
        transparent
      ),
      var(--cb-studio);
  }
  .cb-thumb[data-backdrop="object"] .cb-thumb-panel {
    background: none;
  }
  .cb-thumb-object {
    position: absolute;
    top: 14px;
    left: 50%;
    width: 72px;
    height: 72px;
    object-fit: contain;
    transform: translateX(-50%);
  }
  .cb-thumb[data-lead="plate"] .cb-thumb-poster {
    margin-top: 62px;
    padding: 6px 7px;
    border: 1px solid var(--cb-thumb-line);
    border-radius: 5px;
  }
  .cb-thumb[data-tiles="glass"] .cb-thumb-strip {
    gap: 3px;
    border: 0;
  }
  .cb-thumb[data-tiles="glass"] .cb-thumb-strip i,
  .cb-thumb[data-tiles="glass"] .cb-thumb-strip i:first-child {
    border: 1px solid var(--cb-thumb-line);
    border-radius: 4px;
  }
  .cb-thumb[data-tiles="glass"] .cb-thumb-strip i.is-on {
    border-color: var(--cb-iris);
    background: color-mix(in srgb, var(--cb-glow) 30%, transparent);
  }
  .cb-thumb-poster {
    display: grid;
    gap: 4px;
    padding-top: 46px;
  }
  .cb-thumb-poster b {
    width: 58%;
    height: 9px;
    border-radius: 2px;
    background: var(--cb-ink);
  }
  .cb-thumb:not([data-backdrop="picture"], [data-backdrop="object"]) .cb-thumb-poster b {
    background: var(--admin-text);
  }
  .cb-thumb-poster i {
    width: 42%;
    height: 4px;
    border-radius: 2px;
    background: var(--cb-muted);
  }
  .cb-thumb-strip {
    display: grid;
    grid-auto-columns: minmax(0, 1fr);
    grid-auto-flow: column;
    border-block: 1px solid var(--cb-thumb-line);
  }
  .cb-thumb-strip i {
    height: 14px;
    border-left: 1px solid var(--cb-thumb-line);
  }
  .cb-thumb-strip i:first-child {
    border-left: 0;
  }
  .cb-thumb-strip i.is-on {
    background: var(--admin-border-strong);
  }
  .cb-thumb[data-backdrop="picture"] .cb-thumb-strip i.is-on {
    background: color-mix(in srgb, var(--cb-ink) 25%, transparent);
  }
  .cb-thumb[data-edges="lines"] .cb-thumb-changes {
    border-radius: 0;
    background: transparent;
  }
  .cb-thumb[data-edges="lines"] .cb-thumb-pay {
    border-radius: 0;
    background: var(--cb-ink);
  }
  .cb-thumb-title[data-view="hero"] {
    width: 60%;
    height: 8px;
    background: var(--admin-text);
  }
  .cb-thumb-title[data-view="center"] {
    align-self: center;
    width: 36%;
    background: var(--admin-text);
  }
  .cb-thumb-list,
  .cb-thumb-grid,
  .cb-thumb-tiles,
  .cb-thumb-featured,
  .cb-thumb-tabs,
  .cb-thumb-switch {
    display: grid;
    gap: 3px;
  }
  .cb-thumb-list i,
  .cb-thumb-grid i,
  .cb-thumb-tiles i,
  .cb-thumb-featured i {
    box-sizing: border-box;
    height: 13px;
    border-radius: 4px;
    border: 1px solid var(--cb-thumb-line);
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-list.is-small i {
    height: 9px;
  }
  .cb-thumb-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .cb-thumb-grid i {
    height: 20px;
  }
  .cb-thumb-grid.is-small i {
    height: 12px;
  }
  .cb-thumb-tiles,
  .cb-thumb-featured {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .cb-thumb-tiles i {
    height: 34px;
  }
  .cb-thumb-tiles.is-small i {
    height: 18px;
  }
  .cb-thumb-featured i {
    height: 11px;
  }
  .cb-thumb-featured i.is-on {
    grid-column: 1 / -1;
    height: 14px;
  }
  .cb-thumb-list i.is-on,
  .cb-thumb-grid i.is-on,
  .cb-thumb-tiles i.is-on,
  .cb-thumb-featured i.is-on {
    border-color: var(--cb-thumb-card, var(--accent));
    background: color-mix(in srgb, var(--cb-thumb-card, var(--accent)) 16%, var(--admin-surface));
  }
  .cb-thumb-tabs,
  .cb-thumb-switch {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    padding: 2px;
    border: 1px solid var(--cb-thumb-line);
    border-radius: 5px;
    background: var(--admin-bg);
  }
  .cb-thumb-tabs i,
  .cb-thumb-switch i {
    height: 9px;
    border-radius: 3px;
  }
  .cb-thumb-tabs i.is-on,
  .cb-thumb-switch i.is-on {
    background: var(--accent);
  }
  .cb-thumb-card {
    height: 30px;
    border-radius: 5px;
    border: 1px solid var(--cb-thumb-card, var(--cb-thumb-line));
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-line {
    height: 9px;
    border-radius: 4px;
    background: var(--cb-thumb-fill);
  }
  /* The customer's own tariff: its picture and how long it lasts now and then. */
  .cb-thumb-current {
    display: grid;
    grid-template-columns: 14px minmax(0, 1fr);
    align-items: center;
    gap: 5px 6px;
    padding: 6px;
    border: 1px solid var(--cb-thumb-line);
    border-radius: 5px;
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-current b {
    height: 14px;
    border-radius: 4px;
    background: color-mix(in srgb, var(--cb-thumb-card, var(--accent)) 45%, transparent);
  }
  .cb-thumb-current i {
    width: 65%;
    height: 5px;
    border-radius: 3px;
    background: var(--admin-border-strong);
  }
  .cb-thumb-current i.is-on {
    grid-column: 1 / -1;
    width: 100%;
    height: 3px;
    background: var(--cb-thumb-card, var(--accent));
  }
  .cb-thumb-current[data-view="card"] {
    grid-template-columns: minmax(0, 1fr);
    justify-items: center;
    border-color: var(--cb-thumb-card, var(--accent));
  }
  .cb-thumb-current[data-view="card"] b {
    width: 34px;
    height: 34px;
    border-radius: 999px;
  }
  /* From and to, as in the comparison and above the packages. */
  .cb-thumb-changes {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 24px;
    gap: 4px;
    padding: 5px 6px;
    border-radius: 5px;
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-changes i,
  .cb-thumb-changes b {
    height: 4px;
    border-radius: 2px;
    background: var(--cb-thumb-card, var(--accent));
  }
  .cb-thumb-changes i {
    width: 60%;
    background: var(--admin-border-strong);
  }
  .cb-thumb-pair {
    display: grid;
    grid-template-columns: 5fr 8fr;
    align-items: end;
    gap: 6px;
  }
  .cb-thumb-pair i {
    box-sizing: border-box;
    height: 36px;
    padding: 4px;
    border: 1px solid var(--cb-thumb-line);
    border-radius: 6px;
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-pair i.is-on {
    height: 50px;
    border-color: var(--cb-thumb-card, var(--accent));
    background: var(--admin-surface);
  }
  .cb-thumb-pair b {
    height: 50%;
    border-radius: 4px;
    background: color-mix(in srgb, var(--cb-thumb-card, var(--accent)) 30%, transparent);
  }
  .cb-thumb-amount {
    align-self: center;
    width: 64px;
    height: 16px;
    margin: 10px 0 6px;
    border-radius: 4px;
    background: var(--admin-text);
  }
  .cb-thumb-amount[data-view="field"] {
    align-self: stretch;
    box-sizing: border-box;
    width: auto;
    margin: 0;
    border: 1px solid var(--cb-thumb-line);
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-carousel {
    position: relative;
    display: flex;
    justify-content: center;
    height: 70px;
  }
  .cb-thumb-carousel i {
    position: absolute;
    top: 8px;
    left: 50%;
    width: 38px;
    height: 58px;
    border-radius: 6px;
    background: var(--cb-thumb-fill);
    opacity: 0.55;
  }
  .cb-thumb-carousel i:first-child {
    transform: translateX(calc(-50% - 28px)) rotate(-7deg);
  }
  .cb-thumb-carousel i:last-child {
    transform: translateX(calc(-50% + 28px)) rotate(7deg);
  }
  .cb-thumb-carousel i.is-on {
    z-index: 1;
    top: 0;
    width: 46px;
    height: 68px;
    box-sizing: border-box;
    padding: 4px;
    border: 1px solid var(--cb-thumb-card, var(--accent));
    background: var(--admin-surface);
    opacity: 1;
    transform: translateX(-50%);
  }
  .cb-thumb-carousel b {
    height: 30px;
    border-radius: 4px;
    background: color-mix(in srgb, var(--cb-thumb-card, var(--accent)) 18%, transparent);
  }
  .cb-thumb-carousel.has-figures i.is-on::before {
    content: "";
    position: absolute;
    inset: auto 7px 15px;
    height: 4px;
    background: linear-gradient(
      90deg,
      var(--admin-text) 42%,
      transparent 42% 58%,
      var(--admin-text) 58%
    );
  }
  .cb-thumb-carousel.has-ribbon i.is-on::after {
    --cb-thumb-ribbon: linear-gradient(
      var(--cb-thumb-card, var(--accent)),
      var(--cb-thumb-card, var(--accent))
    );
    content: "";
    position: absolute;
    inset: 0;
    background:
      var(--cb-thumb-ribbon) 50% 0 / 4px 100% no-repeat,
      var(--cb-thumb-ribbon) 0 62% / 100% 4px no-repeat;
  }
  .cb-thumb-stepper {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 14px 14px;
    align-items: center;
    gap: 4px;
    padding: 6px;
    border-radius: 5px;
    background: var(--cb-thumb-fill);
  }
  .cb-thumb-stepper i {
    width: 70%;
    height: 5px;
    border-radius: 3px;
    background: var(--admin-border-strong);
  }
  .cb-thumb-stepper b {
    height: 14px;
    border-radius: 4px;
    background: var(--admin-bg);
  }
  .cb-thumb-pay {
    height: 14px;
    border-radius: 4px;
    background: var(--accent);
  }
  /* The total on the left, the button on the right, across the whole window. */
  .cb-thumb-bar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 52px;
    align-items: center;
    gap: 3px 8px;
    margin: 1px -9px 0;
    padding: 6px 9px 0;
    border-top: 1px solid var(--cb-thumb-line);
  }
  .cb-thumb-bar i {
    width: 80%;
    height: 4px;
    border-radius: 2px;
    background: var(--admin-border-strong);
  }
  .cb-thumb-bar i:first-child {
    background: var(--admin-text);
  }
  .cb-thumb-bar b {
    grid-area: 1 / 2 / 3;
  }
</style>
