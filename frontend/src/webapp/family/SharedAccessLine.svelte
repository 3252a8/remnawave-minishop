<script lang="ts">
  import { ArrowRight } from "$components/ui/icons.js";
  import type { SharedAccessState, Translate } from "$lib/webapp/types.js";
  import FamilyFace from "./FamilyFace.svelte";

  // Above the subscription of a person who uses somebody else's: whose it is, and when it
  // comes back after a stop. The card below stays the core's own and offers a plan.
  let { access, onopen, t }: { access: SharedAccessState; onopen: () => void; t: Translate } =
    $props();
  const name = $derived(access.owner_name);
</script>

<button type="button" class="shared-access" onclick={onopen}>
  <FamilyFace name={name || "?"} avatar={access.owner_avatar_url ?? ""} index={0} size={32} />
  <span>
    <strong>{name ? t("wa_family_access_from", { name }) : t("wa_family_access")}</strong>
    <small>{t(access.paused ? "wa_family_paused_hint" : "wa_family_renews_itself")}</small>
  </span>
  <ArrowRight size={17} aria-hidden="true" />
</button>

<style>
  .shared-access {
    display: flex;
    align-items: center;
    box-sizing: border-box;
    width: 100%;
    min-height: 54px;
    padding: 9px 14px;
    gap: 12px;
    border: 1px solid var(--border);
    border-radius: var(--radius-card, 16px);
    background: var(--panel);
    color: inherit;
    font: inherit;
    text-align: left;
  }
  button {
    cursor: pointer;
  }
  button:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  span {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 2px;
  }
  strong {
    font-size: 14px;
    line-height: 1.35;
    overflow-wrap: anywhere;
  }
  small {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.4;
  }
</style>
