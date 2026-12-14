<script lang="ts">
  import { Input, Textarea } from "$components/ui/index.js";
  import type { LocalizedText } from "$lib/checkout/layout";
  import { localizedValue, setLocalizedValue } from "$lib/admin/checkoutLayoutEditor";
  import type { Translate } from "$lib/webapp/types";

  // The same words in both languages of the shop, side by side: nobody has to
  // remember which language is switched on.
  let {
    at,
    name,
    value,
    limit,
    rows = 0,
    placeholder = "",
    disabled = false,
    onchange,
  }: {
    at: Translate;
    /** The accessible name gets the language added to it. */
    name: string;
    value: LocalizedText | undefined;
    limit: number;
    /** More than one line of text. */
    rows?: number;
    placeholder?: string;
    disabled?: boolean;
    onchange: (value: LocalizedText | undefined) => void;
  } = $props();

  const LANGUAGES = ["ru", "en"] as const;
  const id = $props.id();
  function write(language: string, event: Event & { currentTarget: { value: string } }) {
    onchange(setLocalizedValue(value, language, event.currentTarget.value, limit));
  }
</script>

<div class="cb-languages">
  {#each LANGUAGES as language (language)}
    <label for={`${id}-${language}`}>
      <span>{at(language === "ru" ? "banners_ru" : "banners_en")}</span>
      {#if rows}
        <Textarea
          id={`${id}-${language}`}
          {rows}
          value={localizedValue(value, language)}
          maxlength={limit}
          ariaLabel={`${name} (${language.toUpperCase()})`}
          {placeholder}
          {disabled}
          oninput={(event) => write(language, event)}
        />
      {:else}
        <Input
          controlSize="md"
          id={`${id}-${language}`}
          value={localizedValue(value, language)}
          maxlength={limit}
          aria-label={`${name} (${language.toUpperCase()})`}
          {placeholder}
          {disabled}
          oninput={(event) => write(language, event)}
        />
      {/if}
    </label>
  {/each}
</div>

<style>
  .cb-languages {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    min-width: 0;
  }
  .cb-languages label {
    display: grid;
    align-content: start;
    gap: 6px;
    min-width: 0;
  }
  .cb-languages span {
    color: var(--admin-muted);
    font-size: 12.5px;
  }
  @container cb-mid (max-width: 560px) {
    .cb-languages {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
