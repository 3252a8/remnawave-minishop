<script lang="ts">
  import type { Snippet } from "svelte";
  import type { components } from "$lib/api/openapi.generated";
  import { adminAvatars } from "$lib/admin/userAvatars.svelte";
  import { userDisplayName, userInitials, userSecondaryName } from "$lib/admin/users";
  import AdminUserCell from "./AdminUserCell.svelte";

  type Props = {
    /** The person as the server sends them with a row; missing for a deleted account. */
    user?: components["schemas"]["AdminUserBriefOut"] | null;
    /** What the row still knows about a person who did not come with it. */
    fallbackName?: string;
    fallbackId?: string | null;
    title?: string;
    /** Nobody yet: `fallbackName` says so and the rest of the cell is a placeholder. */
    vacant?: boolean;
    /** Takes the place of the second line, e.g. an id with a copy button. */
    details?: Snippet;
    onopen?: () => void;
  };

  let {
    user = null,
    fallbackName = "",
    fallbackId = "",
    title = "",
    vacant = false,
    details,
    onopen,
  }: Props = $props();

  const idText = $derived(user?.minishop_id || fallbackId || "");
  const name = $derived(user ? userDisplayName(user) : fallbackName || idText || "—");
  const nick = $derived(details ? "" : userSecondaryName(user));
</script>

<!-- One look for a person in every admin list: photo, name, then the nick or else the id. -->
<AdminUserCell
  {name}
  secondary={nick}
  idText={details || nick || idText === name ? "" : idText}
  initials={user ? userInitials(user) : userInitials({ first_name: name })}
  avatarUrl={adminAvatars.url(user)}
  {title}
  {vacant}
  {details}
  {onopen}
/>
