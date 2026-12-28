import { supportViewFromPath, supportViewPath, type SupportView } from "./routes.js";

const HOME: SupportView = { name: "home" };

/**
 * What the support section shows, kept in the address: every view can be reloaded and
 * shared, and the browser's own "back" walks through them.
 */
export function createSupportNavigation(
  getRoutePrefix: () => string,
  /** Where the page stands once a view was opened: at its top, unless the screen knows better. */
  settle: () => void = () => window.scrollTo(0, 0)
) {
  let view = $state.raw<SupportView>(HOME);
  const usesHistory = () => window.location.protocol !== "file:";
  const depth = () => Number(window.history.state?.minishopSupportDepth) || 0;

  /** Follows an address that was changed elsewhere: "back", a menu item, a reload. */
  function sync() {
    if (!usesHistory()) return;
    const next = supportViewFromPath(window.location.pathname, getRoutePrefix());
    if (supportViewPath(next) !== supportViewPath(view)) view = next;
  }

  function show(next: SupportView, write: "pushState" | "replaceState", nextDepth: number) {
    view = next;
    const target = supportViewPath(next, getRoutePrefix());
    if (usesHistory() && window.location.pathname !== target) {
      window.history[write](
        { minishopSupportDepth: nextDepth },
        "",
        `${target}${window.location.search}${window.location.hash}`
      );
    }
    settle();
  }

  const open = (next: SupportView) => show(next, "pushState", depth() + 1);

  /**
   * Back to where the customer came from, or to `parent` when the view was opened by a link.
   * The parent takes the place of the view: after it, back would lead down again.
   */
  function back(parent: SupportView = HOME) {
    if (usesHistory() && depth() > 0) window.history.back();
    else show(parent, "replaceState", 0);
  }

  /** The address has moved on to a ticket opened beside: only the view follows. */
  function leave() {
    view = HOME;
  }

  return {
    get view() {
      return view;
    },
    sync,
    open,
    back,
    leave,
  };
}
