<script lang="ts">
  import { LanguageSelect } from "$components/patterns/webapp/index.js";
  import Card from "$components/ui/card.svelte";
  import { Check, Globe2, Moon, Paintbrush, Sun, SunMoon } from "$components/ui/icons.js";
  import type { ThemeOption } from "$lib/webapp/themePreference.js";
  import type { ThemeEntry } from "$lib/webapp/themeStyle.js";
  import type { LanguageOption, StringAction, Translate } from "$lib/webapp/types.js";
  import { radioGroupKeys } from "../parts/radioGroupKeys";
  import { schemeColors } from "./schemeColors";

  // The language and the mode chosen on the screen itself: «Scenes» — the cabinet drawn small
  // in each mode, in the colours of the theme; «Switches» — a row for each. More than two
  // languages are the core's list.
  let {
    variant,
    theme,
    primary,
    themeOptions,
    themePreference,
    themeSwitcherVisible,
    setThemePreference,
    language,
    languageOptions,
    currentLanguageOption,
    userLanguage,
    languageBusy,
    languageClickGuard,
    languageClickGuardArmed,
    languageMenuOpen = $bindable(false),
    setLanguageMenuOpen,
    updateAccountLanguage,
    t,
  }: {
    variant: "scenes" | "switches";
    theme: ThemeEntry | null;
    /** The accent of the shop, for a theme without its own. */
    primary?: string;
    themeOptions: readonly ThemeOption[];
    themePreference: string;
    themeSwitcherVisible: boolean;
    setThemePreference: StringAction;
    language: string;
    languageOptions: LanguageOption[];
    currentLanguageOption: LanguageOption | null;
    userLanguage: string;
    languageBusy: boolean;
    languageClickGuard: boolean;
    languageClickGuardArmed: boolean;
    languageMenuOpen?: boolean;
    setLanguageMenuOpen: (open: boolean) => void;
    updateAccountLanguage: StringAction;
    t: Translate;
  } = $props();

  const ICONS = { dark: Moon, light: Sun, auto: SunMoon };
  const MODES = ["dark", "light", "auto"] as const;
  const modes = $derived(
    MODES.flatMap((value) => {
      const option = themeOptions.find((item) => item.value === value);
      return option ? [{ value, label: option.label, Icon: ICONS[value] }] : [];
    })
  );
  const colors = $derived({
    light: schemeColors(theme, "light", primary),
    dark: schemeColors(theme, "dark", primary),
  });
  const short = $derived(languageOptions.length === 2);
  function pickLanguage(value: string) {
    if (!languageBusy && value !== language) updateAccountLanguage(value);
  }
</script>

{#snippet picture(scheme: "light" | "dark")}
  <span class="settings-scene" style={colors[scheme]}><i></i><i></i><i></i></span>
{/snippet}
{#snippet languages()}
  <div
    class="settings-segments"
    role="radiogroup"
    aria-label={t("wa_settings_language")}
    aria-busy={languageBusy || undefined}
    {@attach radioGroupKeys}
  >
    {#each languageOptions as option (option.value)}
      <button
        type="button"
        role="radio"
        aria-checked={option.value === language}
        data-webapp-action={`language-${option.value}`}
        onclick={() => pickLanguage(String(option.value))}>{option.label}</button
      >
    {/each}
  </div>
{/snippet}
{#snippet languageList()}
  <LanguageSelect
    bind:open={languageMenuOpen}
    value={language}
    currentOption={currentLanguageOption}
    {userLanguage}
    options={languageOptions}
    disabled={languageBusy}
    clickGuard={languageClickGuard}
    clickGuardArmed={languageClickGuardArmed}
    closeLabel={t("wa_close")}
    label={t("wa_settings_language")}
    onOpenChange={setLanguageMenuOpen}
    onValueChange={updateAccountLanguage}
  />
{/snippet}

{#if variant === "scenes"}
  <Card data-part="settings.group" class="settings-look">
    {#if themeSwitcherVisible}
      <div
        class="settings-scenes"
        role="radiogroup"
        aria-label={t("wa_settings_theme")}
        {@attach radioGroupKeys}
      >
        {#each modes as mode (mode.value)}
          <button
            type="button"
            role="radio"
            aria-checked={mode.value === themePreference}
            data-webapp-action={`theme-mode-${mode.value}`}
            onclick={() => setThemePreference(mode.value)}
          >
            <span class="settings-scene-frame" data-mode={mode.value} aria-hidden="true">
              {@render picture(mode.value === "light" ? "light" : "dark")}
              {#if mode.value === "auto"}{@render picture("light")}{/if}
              {#if mode.value === themePreference}<b><Check size={13} strokeWidth={3} /></b>{/if}
            </span>
            {mode.label}
          </button>
        {/each}
      </div>
    {/if}
    {#if short}{@render languages()}{:else}{@render languageList()}{/if}
  </Card>
{:else}
  <Card data-part="settings.group" class="settings-values settings-switches">
    {#if short}
      <div class="settings-value-row">
        <span class="settings-value-icon" aria-hidden="true"><Globe2 size={21} /></span>
        <strong aria-hidden="true">{t("wa_settings_language_short")}</strong>
        {@render languages()}
      </div>
    {:else}{@render languageList()}{/if}
    {#if themeSwitcherVisible}
      <div class="settings-value-row">
        <span class="settings-value-icon" aria-hidden="true"><Paintbrush size={21} /></span>
        <strong aria-hidden="true">{t("wa_settings_theme")}</strong>
        <div
          class="settings-segments settings-segments--icons"
          role="radiogroup"
          aria-label={t("wa_settings_theme")}
          {@attach radioGroupKeys}
        >
          {#each modes as { value, label, Icon } (value)}
            <button
              type="button"
              role="radio"
              aria-checked={value === themePreference}
              aria-label={label}
              title={label}
              data-webapp-action={`theme-mode-${value}`}
              onclick={() => setThemePreference(value)}><Icon size={18} /></button
            >
          {/each}
        </div>
      </div>
    {/if}
  </Card>
{/if}
