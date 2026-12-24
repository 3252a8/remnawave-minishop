<script lang="ts">
  import { ArrowRight } from "$components/ui/icons.js";
  import AnimatedNumber from "$components/patterns/webapp/AnimatedNumber.svelte";
  import { formatCompactNumber, formatTrafficGb } from "$lib/webapp/formatters.js";
  import { trafficUnitLabel } from "$lib/webapp/trafficUnit.svelte.js";
  import type { CheckoutAddonKind, TariffLimitFact } from "$lib/webapp/tariffs.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { tariffFactText } from "../checkoutTariffs.js";
  import { limitChange, type LimitChange, type LimitSide } from "../limitChange.js";

  type Side = {
    title: string;
    facts: TariffLimitFact[];
    /** The store's own name of premium traffic. */
    premiumTitle?: string;
  };

  let {
    view = "table",
    current,
    target,
    kinds = null,
    caption = "",
    animated = false,
    lang = "ru",
    t,
  }: {
    view?: string;
    current: Side | null;
    target: Side | null;
    /** changes: the rows to show for every target, so that picking another one moves nothing. */
    kinds?: readonly CheckoutAddonKind[] | null;
    /** changes: the caption above the rows; empty when the template has its own. */
    caption?: string;
    /** changes: new values roll. */
    animated?: boolean;
    lang?: string;
    t: Translate;
  } = $props();

  const KINDS = ["devices", "traffic", "premium_traffic"] as const;
  const LABELS: Record<(typeof KINDS)[number], string> = {
    devices: "wa_co_compare_devices",
    traffic: "wa_co_compare_traffic",
    premium_traffic: "wa_co_compare_premium",
  };

  function value(side: Side | null, kind: string): string {
    const fact = side?.facts.find((item) => item.kind === kind);
    if (!fact || !fact.known || fact.unavailable) return t("wa_co_compare_none");
    return tariffFactText(fact, t, lang);
  }

  function label(kind: (typeof KINDS)[number]): string {
    const own = kind === "premium_traffic" && (target?.premiumTitle || current?.premiumTitle);
    return own || t(LABELS[kind]);
  }

  const rows = $derived(
    KINDS.filter(
      (kind) =>
        value(current, kind) !== t("wa_co_compare_none") ||
        value(target, kind) !== t("wa_co_compare_none")
    )
  );
  const changes = $derived(
    view === "changes" && current && target
      ? (kinds || rows).map((kind) => limitChange(kind, current.facts, target.facts))
      : []
  );

  function changeLabel(change: LimitChange): string {
    return (change.kind !== "premium_traffic" && change.label) || label(change.kind);
  }

  /** The old value next to a new one in the same unit needs no unit of its own. */
  function amount(change: LimitChange, side: LimitSide): string {
    if (side.state === "range") return side.text;
    if (change.kind === "devices") return String(side.units);
    const bare = side === change.from && change.to.state === "limited" && change.tone !== "unclear";
    return bare ? formatCompactNumber(side.units) : formatTrafficGb(side.units);
  }
</script>

{#snippet limit(change: LimitChange, side: LimitSide)}
  {#if side.state === "unlimited"}
    <span class="co-change-infinity" aria-hidden="true">∞</span>
    <small>{t("wa_co_unlimited")}</small>
  {:else if side.state === "none"}
    {t("wa_co_compare_absent")}
  {:else if side.state === "unknown"}
    {t("wa_co_compare_none")}
  {:else if side === change.to && side.state === "limited"}
    <AnimatedNumber
      value={side.units}
      suffix={change.kind === "devices" ? "" : ` ${trafficUnitLabel()}`}
      ariaLabel={amount(change, side)}
      locales="en"
      format={{ maximumFractionDigits: 2, useGrouping: false }}
      {animated}
    />
  {:else}
    {amount(change, side)}
  {/if}
{/snippet}

{#if current && target && view === "changes" && changes.length}
  {#if caption}<span class="checkout-block-caption">{caption}</span>{/if}
  <dl class="co-changes">
    {#each changes as change (change.kind)}
      <div class="co-change" data-limit={change.kind} data-tone={change.tone}>
        <dt>{changeLabel(change)}</dt>
        <dd>
          <span class="co-change-from">
            <span class="co-visually-hidden">{t("wa_co_change_was")}</span>
            {@render limit(change, change.from)}
          </span>
          <ArrowRight size={16} aria-hidden="true" />
          <b class="co-change-to">
            <span class="co-visually-hidden">{t("wa_co_change_becomes")}</span>
            {@render limit(change, change.to)}
          </b>
        </dd>
      </div>
    {/each}
  </dl>
{:else if current && target && view !== "changes" && rows.length}
  {#if view === "inline"}
    <div class="co-compare-inline">
      {#each rows as kind (kind)}
        <span class="co-compare-chip">
          <small>{label(kind)}</small>
          <span>{value(current, kind)}</span>
          <span aria-hidden="true">→</span>
          <b>{value(target, kind)}</b>
        </span>
      {/each}
    </div>
  {:else}
    <table class="co-compare-table">
      <thead>
        <tr>
          <th scope="col"><span class="co-visually-hidden">{t("wa_co_compare_param")}</span></th>
          <th scope="col">{current.title}</th>
          <th scope="col" class="is-target">{target.title}</th>
        </tr>
      </thead>
      <tbody>
        {#each rows as kind (kind)}
          <tr>
            <th scope="row">{label(kind)}</th>
            <td>{value(current, kind)}</td>
            <td class="is-target">{value(target, kind)}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
{/if}
