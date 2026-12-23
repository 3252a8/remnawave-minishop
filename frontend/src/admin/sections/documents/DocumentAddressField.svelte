<script lang="ts">
  import { AdminField } from "$components/patterns/admin/index.js";
  import { Input } from "$components/ui/index.js";
  import { normalizedSlug } from "$lib/admin/documentForm.js";
  import { documentHref } from "$lib/webapp/informationPages.js";
  import { withRoutePrefix } from "$lib/webapp/routes.js";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    at,
    slug = $bindable(""),
    edited = $bindable(false),
    routePrefix = "",
    error = "",
  }: {
    at: Translate;
    slug?: string;
    /** The address was typed by hand and no longer follows the name. */
    edited?: boolean;
    routePrefix?: string;
    error?: string;
  } = $props();

  const address = $derived.by(() => {
    const value = normalizedSlug(slug);
    return value
      ? `${window.location.origin}${withRoutePrefix(decodeURI(documentHref(value)), routePrefix)}`
      : "";
  });
</script>

<div class="document-address" data-field="slug">
  <AdminField label={at("documents_address")} error={error ? at(error) : ""}>
    <Input
      value={slug}
      maxlength={256}
      autocomplete="off"
      autocapitalize="none"
      spellcheck={false}
      placeholder={at("documents_address_placeholder")}
      oninput={(event) => {
        slug = (event.currentTarget as HTMLInputElement).value.toLowerCase();
        edited = true;
      }}
    />
  </AdminField>
  {#if address}<output data-document-address>{address}</output>{/if}
</div>

<style>
  .document-address {
    display: grid;
    gap: 6px;
    min-width: 0;
  }
  output {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.4;
    overflow-wrap: anywhere;
  }
</style>
