import { createGravatarCache, userAvatarUrl } from "./users";

type AvatarUser = {
  avatar_url?: string | null;
  telegram_photo_url?: string | null;
  email?: string | null;
};

/**
 * Avatar order of the users table: cached Telegram photo, Telegram photo URL, then
 * Gravatar for the email. Reading `url()` in markup re-renders once a Gravatar hash
 * resolves, so every admin list shows the same picture for the same person.
 */
export class UserAvatars {
  #ready = $state(0);
  #gravatars = createGravatarCache(() => {
    this.#ready += 1;
  });

  url = (user: AvatarUser | null | undefined): string => {
    void this.#ready;
    if (!user) return "";
    return userAvatarUrl(user) || (user.email ? this.#gravatars.gravatarUrl(user.email) : "");
  };
}

/** One cache for every list, so a photo does not blink back to initials on scroll. */
export const adminAvatars = new UserAvatars();
