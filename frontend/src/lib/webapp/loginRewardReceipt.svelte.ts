import type { LoginMethodReward } from "./rewardPresentation";

/** What of the customer the receipts need. */
type Customer = {
  id?: unknown;
  account_id?: unknown;
  login_method_rewards?: LoginMethodReward[] | null;
};

/**
 * The receipt of a reward for linking a login method. Linking leaves the page, so the
 * method is remembered in the session and its receipt opens after the return.
 */
export function createLoginRewardReceipt(getCustomer: () => Customer) {
  let opened = $state<LoginMethodReward | null>(null);
  const attemptKey = $derived.by(() => {
    const customer = getCustomer();
    const account = customer.account_id || customer.id;
    return account ? `minishop:link-reward:${account}` : "";
  });

  $effect(() => {
    const rewards = getCustomer().login_method_rewards;
    if (!attemptKey || !rewards?.length) return;
    try {
      const method = sessionStorage.getItem(attemptKey);
      const receipt = rewards.find(
        (reward) => reward.method === method && reward.status !== "available"
      );
      if (receipt) {
        sessionStorage.removeItem(attemptKey);
        opened = receipt;
      }
    } catch {
      // Receipts remain available in Security when browser storage is unavailable.
    }
  });

  return {
    get opened() {
      return opened;
    },
    open(reward: LoginMethodReward | null) {
      opened = reward;
    },
    /** Before the customer is sent away to link `method`. */
    remember(method: string) {
      if (
        !attemptKey ||
        !getCustomer().login_method_rewards?.some(
          (reward) => reward.method === method && reward.status === "available"
        )
      )
        return;
      try {
        sessionStorage.setItem(attemptKey, method);
      } catch {
        // Receipts remain available in Security when browser storage is unavailable.
      }
    },
  };
}
