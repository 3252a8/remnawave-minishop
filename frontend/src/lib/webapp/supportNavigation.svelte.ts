import { supportViewFromPath, supportViewPath, type SupportView } from "./routes.js";

const HOME: SupportView = { name: "home" };

/**
 * What the support section shows, kept in the address: every view can be reloaded and
 * shared, and the browser's own "back" walks through them.
 */
export function createSupportNavigation(getRoutePrefix: () => string) {
  let view = $state.raw<SupportView>(HOME);
  const usesHistory = () => window.location.protocol !== "file:";
  const depth = () => Number(window.history.state?.minishopSupportDepth) || 0;

  /** Follows an address that was changed elsewhere: "back", a menu item, a reload. */
  function sync() {
    if (!usesHistory()) return;
    const next = supportViewFromPath(window.location.pathname, getRoutePrefix());
    if (supportViewPath(next) !== supportViewPath(view)) view = next;
  }

  function open(next: SupportView) {
    view = next;
    const target = supportViewPath(next, getRoutePrefix());
    if (usesHistory() && window.location.pathname !== target) {
      window.history.pushState(
        { minishopSupportDepth: depth() + 1 },
        "",
        `${target}${window.location.search}${window.location.hash}`
      );
    }
    window.scrollTo(0, 0);
  }

  /** Back to where the customer came from, or to `parent` when the view was opened by a link. */
  function back(parent: SupportView = HOME) {
    if (usesHistory() && depth() > 0) window.history.back();
    else open(parent);
  }

  return {
    get view() {
      return view;
    },
    sync,
    open,
    back,
  };
}
