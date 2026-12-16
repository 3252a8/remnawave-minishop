import type { TranslateFn } from "$components/patterns/admin/types";

/**
 * Where a user came from, in the order the dashboard lists them. A user with several
 * sources counts under the first that applies: a partner, an invitation, an ad.
 */
export const USER_SOURCES = ["self", "invited", "ad", "partner"] as const;
export type UserSource = (typeof USER_SOURCES)[number];

export function isUserSource(value: unknown): value is UserSource {
  return USER_SOURCES.includes(value as UserSource);
}

export function userSourceLabel(at: TranslateFn, source: UserSource): string {
  switch (source) {
    case "self":
      return at("users_source_self", {}, "Came on their own");
    case "invited":
      return at("users_source_invited", {}, "Invited");
    case "ad":
      return at("users_source_ad", {}, "From ads");
    case "partner":
      return at("users_source_partner", {}, "Through a partner");
  }
}

export function userSourceOptions(at: TranslateFn): { value: UserSource; label: string }[] {
  return USER_SOURCES.map((value) => ({ value, label: userSourceLabel(at, value) }));
}
