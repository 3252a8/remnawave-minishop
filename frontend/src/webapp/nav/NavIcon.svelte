<script lang="ts">
  import {
    Gift,
    Handshake,
    Home,
    LifeBuoy,
    Settings as SettingsIcon,
    Shield,
    Smartphone,
    Star,
  } from "$components/ui/icons.js";
  import type { NavIconName } from "$lib/webapp/navItems";

  let { name, size = 21 }: { name: NavIconName; size?: number } = $props();

  const ICONS = {
    home: Home,
    gift: Gift,
    handshake: Handshake,
    device: Smartphone,
    support: LifeBuoy,
    settings: SettingsIcon,
    star: Star,
    shield: Shield,
  } as const;
  const Icon = $derived(ICONS[name] || Star);
</script>

<Icon {size} />
