<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Textarea } from "$components/ui/index.js";
  import { ShieldCheck } from "$components/ui/icons.js";
  import type { AdminApi } from "$lib/admin/checkoutLayoutsApi";
  import { atPlural } from "$lib/admin/plural";
  import { themeBuilderErrorCode } from "$lib/admin/themeBuilderApi";
  import {
    checkThemeCss,
    cssIssueGroups,
    lineRange,
    type ThemeCssCheck,
  } from "$lib/admin/themeCssCheck";
  import type { Translate } from "$lib/webapp/types";

  // A sheet of the theme with «Check»: the server reads the text as it is, saved or not,
  // and names what to mend by its line; a press on the line shows it in the text.
  let {
    at,
    api,
    themeKey,
    label,
    value,
    placeholder = "",
    moved = false,
    onchange,
  }: {
    at: Translate;
    api: AdminApi;
    themeKey: string;
    label: string;
    value: string;
    placeholder?: string;
    /** The sheet a theme of the older format brought: it lies under the settings. */
    moved?: boolean;
    onchange: (css: string) => void;
  } = $props();

  const MORE_LINES = 12;
  let field = $state<HTMLElement | null>(null);
  let result = $state.raw<ThemeCssCheck | null>(null);
  let checked = $state("");
  let busy = $state(false);
  let failure = $state("");
  // One message for every line it stands at: a class used in ten rules is one remark.
  const issues = $derived(cssIssueGroups(at, result?.issues ?? [], moved));
  const stale = $derived(Boolean(result) && checked !== value);

  async function check() {
    if (busy) return;
    busy = true;
    failure = "";
    const text = value;
    try {
      result = await checkThemeCss(api, themeKey, text);
      checked = text;
    } catch (cause) {
      result = null;
      failure = at(
        themeBuilderErrorCode(cause) === "theme_check_unavailable"
          ? "theme_css_check_demo"
          : "theme_css_check_failed"
      );
    } finally {
      busy = false;
    }
  }
  function show(line: number) {
    const area = field?.querySelector("textarea");
    if (!area) return;
    const [start, end] = lineRange(area.value, line);
    // The browser scrolls to the caret when the field takes the focus.
    area.blur();
    area.setSelectionRange(start, start);
    area.focus();
    area.setSelectionRange(start, end);
  }
</script>

<div class="theme-css-field" bind:this={field}>
  <Textarea
    class="theme-css"
    {value}
    rows={14}
    ariaLabel={label}
    {placeholder}
    oninput={(event) => onchange(event.currentTarget.value)}
  />
</div>
<div class="theme-css-check">
  <AdminButton size="sm" disabled={busy || !value.trim()} data-css-check onclick={check}
    ><ShieldCheck size={14} />{busy ? at("theme_css_checking") : at("theme_css_check")}</AdminButton
  >
  <span class="cb-note" role="status" data-css-result>
    {#if failure}{failure}
    {:else if stale}{at("theme_css_check_stale")}
    {:else if result && !issues.length && !result.partial}{at("theme_css_check_fine", {
        count: result.rules ?? 0,
      })}
    {:else if issues.length}{atPlural(at, "theme_css_check_found", issues.length)}{/if}
    {#if result?.truncated && !stale}{at("theme_css_check_truncated")}{/if}
    {#if result?.partial && !stale}<span data-css-partial>{at("theme_css_check_partial")}</span
      >{/if}
  </span>
</div>
{#if issues.length}
  <ul class="theme-css-issues" data-css-issues>
    {#each issues as issue (issue.text)}
      {const [first, ...rest] = $derived(issue.lines)}
      <li data-issue={issue.kind} class={{ "is-error": issue.error }}>
        <button type="button" onclick={() => show(first)}
          >{at("theme_css_line", { line: first })}</button
        >
        <span
          >{issue.text}
          {#if rest.length}<span class="theme-css-more"
              >{at("theme_css_more_lines")}
              {#each rest.slice(0, MORE_LINES) as line (line)}<button
                  type="button"
                  aria-label={at("theme_css_line", { line })}
                  onclick={() => show(line)}>{line}</button
                >{" "}{/each}{#if rest.length > MORE_LINES}…{/if}</span
            >{/if}</span
        >
      </li>
    {/each}
  </ul>
{/if}

<style>
  .theme-css-field :global(textarea.theme-css.theme-css) {
    font-family: var(--font-mono, monospace);
    font-size: 12.5px;
  }
  .theme-css-check {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    margin-top: 10px;
  }
  .theme-css-issues {
    display: grid;
    max-height: 320px;
    margin: 12px 0 0;
    padding: 0;
    overflow: auto;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    list-style: none;
  }
  .theme-css-issues li {
    display: grid;
    grid-template-columns: 92px minmax(0, 1fr);
    gap: 10px;
    align-items: baseline;
    padding: 8px 12px;
    font-size: 13px;
    line-height: 1.45;
    overflow-wrap: anywhere;
  }
  .theme-css-issues li + li {
    border-top: 1px solid var(--admin-border);
  }
  .theme-css-issues button {
    justify-self: start;
    padding: 0;
    border: 0;
    background: none;
    color: var(--warning-text, var(--warning));
    font: inherit;
    font-weight: 600;
    text-align: start;
    white-space: nowrap;
    cursor: pointer;
  }
  .theme-css-issues .is-error button {
    color: var(--danger-text, var(--danger));
  }
  .theme-css-more {
    display: block;
    color: var(--admin-muted);
  }
  .theme-css-more button {
    min-width: 24px;
    padding: 2px 4px;
    text-align: center;
  }
  .theme-css-issues button:hover {
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .theme-css-issues button:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 2px;
  }
  @container cb-mid (max-width: 560px) {
    .theme-css-issues li {
      grid-template-columns: minmax(0, 1fr);
      gap: 2px;
    }
  }
</style>
