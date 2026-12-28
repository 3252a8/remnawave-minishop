<script lang="ts">
  import { HomeView } from "$lib/webapp/homeView.svelte";
  import type { ServerStatusStore } from "$lib/webapp/stores/serverStatusStore.svelte";
  import { DEFAULT_HOME_ELEMENT_VISIBILITY } from "$lib/webapp/themeStyle.js";
  import type { SubscriptionView, Translate } from "$lib/webapp/types.js";
  import HomeAnnouncement from "../HomeAnnouncement.svelte";
  import HomeDevicesBlock from "../home/HomeDevicesBlock.svelte";
  import HomeTrafficBlock from "../home/HomeTrafficBlock.svelte";
  import HomeTrialBlock from "../home/HomeTrialBlock.svelte";
  import HomeLoginRewards from "../HomeLoginRewards.svelte";
  import ServerStatusCard from "../ServerStatusCard.svelte";
  import BlockSample from "./BlockSample.svelte";

  // The theme editor's preview of the home screen: a block the customer has nothing for now
  // (no trial with a subscription, no survey, a shop without the servers' status), drawn by
  // the block itself with a customer who has it. Its name says that it is an example.
  let {
    type,
    variant,
    name,
    home,
    language,
    t,
  }: {
    type: string;
    variant: string;
    /** The block's name in the editor, for one without an example of its own. */
    name: string;
    home: HomeView;
    language: string;
    t: Translate;
  } = $props();

  /** The names of the blocks: each says «example» after it. */
  const NAMES = [
    "wa_trial_offer_title",
    "wa_server_status_title",
    "wa_login_reward_offer_title",
    "wa_home_traffic_used",
    "wa_home_view_left",
    "wa_home_view_traffic",
    "wa_nav_devices",
    "wa_premium_traffic_title",
  ];
  const marked: Translate = (key, params, fallback) => {
    const text = t(key, params, fallback);
    return NAMES.includes(key) ? `${text} · ${t("wa_preview_example")}` : text;
  };
  const GB = 1024 ** 3;
  const subscription = $derived({
    ...home.subscription,
    active: type !== "trial",
    regular_unlimited_override: false,
    premium_unlimited_override: false,
    premium_traffic_limited: true,
    premium_is_limited: false,
    premium_title: "",
    traffic_limit_strategy: "MONTH",
    traffic_used_bytes: 62 * GB,
    traffic_limit_bytes: 150 * GB,
    premium_used_bytes: 6 * GB,
    premium_limit_bytes: 25 * GB,
  } as unknown as SubscriptionView);
  const settings = $derived(home.input.appSettings);
  const shown = new HomeView(() => ({
    ...home.input,
    appSettings: {
      ...settings,
      trial_enabled: true,
      trial_available: true,
      trial_duration_days: Number(settings?.trial_duration_days) || 3,
      trial_traffic_limit_gb: Number(settings?.trial_traffic_limit_gb) || 10,
    },
    homeElementVisibility: DEFAULT_HOME_ELEMENT_VISIBILITY,
    subscription,
    t: marked,
  }));
  const status = {
    data: { enabled: true, provider: "uptime-kuma", status: "operational", groups: [] },
  } as unknown as ServerStatusStore;
  const nothing = () => {};
</script>

{#if type === "trial"}
  <HomeTrialBlock
    home={shown}
    trialBusy={false}
    linkTelegramBusy={false}
    activateTrial={nothing}
    linkTelegramAndActivateTrial={nothing}
    goSecurity={nothing}
    t={marked}
  />
{:else if type === "server_status"}
  <ServerStatusCard statusStore={status} goStatus={nothing} openExternalLink={nothing} t={marked} />
{:else if type === "offers"}
  <HomeLoginRewards
    rewards={[{ method: "telegram", status: "available", days: 3 } as never]}
    link={{ start: nothing, needsBrowser: () => false, busy: false, status: "" }}
    dismissals={{ isVisible: () => true, dismiss: async () => {} }}
    {language}
    t={marked}
  />
{:else if type === "banners"}
  <HomeAnnouncement title="{name} · {t('wa_preview_example')}" body={t("wa_preview_banner")} />
{:else if type === "devices"}
  <HomeDevicesBlock
    home={shown}
    devicesData={{ current_devices: 2, max_devices: 5 }}
    {variant}
    t={marked}
  />
{:else if type === "traffic" || type === "premium_traffic"}
  <HomeTrafficBlock
    home={shown}
    compact={false}
    part={type === "traffic" ? "regular" : "premium"}
    figures
    {language}
    {variant}
    regularTrafficTopupBarClickable={false}
    premiumTrafficTopupBarClickable={false}
    openRegularTopupModal={nothing}
    openPremiumTopupModal={nothing}
    t={marked}
  />
{:else}
  <BlockSample {name} {t} />
{/if}
