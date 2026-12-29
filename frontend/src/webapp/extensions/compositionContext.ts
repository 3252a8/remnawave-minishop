import { createContext } from "svelte";
import type { ApiClient } from "$lib/webapp/publicApi";
import type { UserExtensionPlugin } from "$lib/webapp/extensionHost";
import type { Translate } from "$lib/webapp/types";

export interface UserCompositionContext {
  readonly plugins: readonly UserExtensionPlugin[];
  readonly client: ApiClient | undefined;
  readonly t: Translate;
  readonly language: string;
  readonly routePrefix: string;
  readonly context: Record<string, unknown>;
  /** The signed-in account, for what extension points remember on this device. */
  readonly account: string;
  /** True until the first plugin list for the account has arrived. */
  readonly loading: boolean;
  /** True when the current plugin list was confirmed by the server. */
  readonly confirmed: boolean;
  /** The blocks the theme's list draws on this screen: their points leave them out. */
  readonly arranged: ReadonlySet<string>;
  /** The points on the screen now: a block the theme moved shows while its own point would. */
  readonly points: Set<{ readonly target: string }>;
}

const [read, provideUserComposition, has] = createContext<UserCompositionContext>();
export { provideUserComposition };

export function getUserComposition(): UserCompositionContext | undefined {
  return has() ? read() : undefined;
}
