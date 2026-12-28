type WebappRecord = Record<string, unknown>;

export type InstallGuideEligibilityInput = {
  installGuidesEnabled?: boolean;
  settings?: WebappRecord | null;
  subscription?: WebappRecord | null;
};

export function connectLinkFromSubscription(subscription: WebappRecord | null | undefined) {
  return String(subscription?.connect_url || subscription?.config_link || "").trim();
}

export function canUseSubscriptionInstallGuides({
  installGuidesEnabled,
  settings,
  subscription,
}: InstallGuideEligibilityInput) {
  const enabled =
    typeof installGuidesEnabled === "boolean"
      ? installGuidesEnabled
      : Boolean(settings?.subscription_guides_enabled);
  return Boolean(enabled && subscription?.active);
}

/** Whether the customer has a guide or a link to connect one more device with. */
export function canConnectDevice(
  settings: WebappRecord | null | undefined,
  subscription: WebappRecord | null | undefined
): boolean {
  return (
    canUseSubscriptionInstallGuides({ settings, subscription }) ||
    Boolean(subscription?.active && connectLinkFromSubscription(subscription))
  );
}

export function trialConnectLink(
  trialActivationResult: WebappRecord | null | undefined,
  subscription: WebappRecord | null | undefined
) {
  return (
    connectLinkFromSubscription(trialActivationResult) || connectLinkFromSubscription(subscription)
  );
}

export function activationConnectLink(
  subscription: WebappRecord | null | undefined,
  trialActivationResult: WebappRecord | null | undefined
) {
  return (
    connectLinkFromSubscription(subscription) || connectLinkFromSubscription(trialActivationResult)
  );
}
