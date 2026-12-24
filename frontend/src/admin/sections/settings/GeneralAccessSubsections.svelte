<script lang="ts">
  import AdministratorsSubsection from "./AdministratorsSubsection.svelte";
  import ApiTokensSubsection from "./ApiTokensSubsection.svelte";
  import { API_TOKENS_SETTINGS_SUBSECTION } from "$lib/admin/apiTokenApi";

  let {
    at,
    contentId,
    isOpen,
    onToggle,
  }: {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    contentId: (subsectionId: string) => string;
    isOpen: (subsectionId: string) => boolean;
    onToggle: (subsectionId: string) => void;
  } = $props();
</script>

<AdministratorsSubsection
  {at}
  contentId={contentId("administrators")}
  onToggle={() => onToggle("administrators")}
  open={isOpen("administrators")}
/>
<ApiTokensSubsection
  {at}
  contentId={contentId(API_TOKENS_SETTINGS_SUBSECTION)}
  onToggle={() => onToggle(API_TOKENS_SETTINGS_SUBSECTION)}
  open={isOpen(API_TOKENS_SETTINGS_SUBSECTION)}
/>
