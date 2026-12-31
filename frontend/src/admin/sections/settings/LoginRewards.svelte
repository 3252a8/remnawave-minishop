<script lang="ts">
  import { untrack } from "svelte";
  import { Input } from "$components/ui/index.js";
  import { Switch } from "$components/ui/primitives.js";
  import { loginRewards, type LoginReward } from "$lib/admin/settingsLogin";
  import { settingsFieldAnchorKey, type AdminSettingField } from "$lib/admin/settingsSections";
  import MinorMoneyField from "./MinorMoneyField.svelte";
  import SettingRow from "./SettingRow.svelte";
  import { getSettingsPage } from "./settingsPage.svelte";

  // Rewards for the first link of a way to sign in: a row for each way, so they compare. The
  // amounts show for a reward that is on, or once the search leads to one of them.
  let { fields }: { fields: readonly AdminSettingField[] } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const rewards = $derived(loginRewards(fields));
  const timing = $derived(
    fields.find((field) => field.key === "LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION")
  );
  const columns = $derived(rewards[0]?.amounts ?? []);

  const shown = (reward: LoginReward) =>
    Boolean(tools.value(reward.toggle)) || page.isOpen(`reward-${reward.id}`);
  $effect(() => {
    const found = rewards.find(({ amounts }) =>
      amounts.some((field) => field.key === page.highlighted)
    );
    if (found) untrack(() => page.open(`reward-${found.id}`));
  });

  function empty({ toggle, amounts }: LoginReward): boolean {
    return (
      Boolean(tools.value(toggle)) &&
      !amounts.some(
        (field) =>
          (!field.key.endsWith("_BALANCE_MINOR") || tools.configured("USER_BALANCE_ENABLED")) &&
          Number(tools.value(field)) > 0
      )
    );
  }
</script>

{#if rewards.length}
  <section class="settings-card">
    <header class="settings-card-head">
      <h3>{at("settings_group_link_reward", {}, "First link reward")}</h3>
    </header>
    <p class="settings-card-note">{at("settings_group_link_reward_hint")}</p>
    <table class="settings-table rewards">
      <thead>
        <tr>
          <th scope="col">{at("settings_reward_method")}</th>
          <th scope="col">{at("enabled", {}, "Enabled")}</th>
          {#each columns as field (field.key)}<th scope="col">{tools.label(field)}</th>{/each}
        </tr>
      </thead>
      <tbody>
        {#each rewards as reward (reward.id)}
          {const name = $derived(at(`settings_subsection_${reward.id}`, {}, reward.id))}
          {const on = $derived(Boolean(tools.value(reward.toggle)))}
          {const filled = $derived(shown(reward))}
          <tr class={{ "is-off": !filled }}>
            <th scope="row">
              {name}
              {#if empty(reward)}<small role="status">{at("settings_link_reward_empty")}</small
                >{/if}
            </th>
            <td
              class="rewards-switch"
              data-settings-anchor={settingsFieldAnchorKey(reward.toggle.key)}
            >
              <Switch.Root
                class="admin-switch-root"
                aria-label={`${tools.label(reward.toggle)}: ${name}`}
                checked={on}
                onCheckedChange={(checked) => tools.setBool(reward.toggle, checked)}
                ><Switch.Thumb class="admin-switch-thumb" /></Switch.Root
              >
            </td>
            {#each reward.amounts as field (field.key)}
              {const label = $derived(tools.label(field))}
              <td class="rewards-amount" data-settings-anchor={settingsFieldAnchorKey(field.key)}>
                <span aria-hidden="true">{label}</span>
                {#if !filled}<i aria-hidden="true">—</i>
                {:else if field.money_minor}
                  <MinorMoneyField
                    value={tools.inputValue(field)}
                    currency={field.currency}
                    min={field.min}
                    max={field.max}
                    ariaLabel={`${label}: ${name}`}
                    placeholder="0"
                    onValueChange={(minor) => tools.set(field, minor)}
                  />
                {:else}
                  <Input
                    class="input"
                    type="number"
                    min={field.min ?? 0}
                    max={field.max ?? undefined}
                    step={field.type === "float" ? "0.1" : "1"}
                    aria-label={`${label}: ${name}`}
                    placeholder="0"
                    value={tools.inputValue(field)}
                    oninput={tools.input(field)}
                  />
                {/if}
              </td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  </section>
{/if}
{#if timing}
  <section class="settings-card" data-settings-block="rewards"
    ><SettingRow field={timing} /></section
  >
{/if}

<style>
  .rewards th small {
    display: block;
    color: var(--warning-text);
    font-weight: 400;
  }
  .rewards-amount > span {
    display: none;
  }
  .rewards i {
    color: var(--admin-dim);
    font-style: normal;
  }
  .rewards td {
    height: 53px;
  }
  @container settings-main (max-width: 620px) {
    .rewards thead {
      display: none;
    }
    .rewards tr {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px 12px;
      padding: 12px 18px;
      border-top: 1px solid var(--admin-border);
    }
    table.rewards tr > :is(td, th) {
      display: block;
      padding: 0;
      border: 0;
    }
    .rewards td {
      height: auto;
    }
    .rewards-switch {
      justify-self: end;
    }
    table.rewards .is-off > .rewards-amount {
      display: none;
    }
    .rewards-amount > span {
      display: block;
      margin-bottom: 4px;
      color: var(--admin-muted);
      font-size: 12px;
    }
  }
</style>
