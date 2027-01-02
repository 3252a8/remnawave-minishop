import { installTargetSearch } from "./installTargets.js";
import { miniAppPathFromStartParam } from "./miniAppStartRoute.js";
import { withRoutePrefix } from "./routes.js";
import type { MenuButtonView, OpenLinkAction, VoidAction } from "./types.js";

type MenuButtonActions = {
  routePrefix: string;
  openExternalLink: OpenLinkAction;
  /** Checkout is a window over the home screen, not a screen. */
  openPlans: VoidAction;
  goHome: VoidAction;
  goInstall: VoidAction;
  sections: Readonly<Record<string, VoidAction>>;
};

function open(path: string): void {
  const url = new URL(window.location.href);
  url.pathname = path;
  window.history.pushState(null, "", url);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** What a button of the shop's own menu does: a screen, a page of the shop or a link. */
export function menuButtonOpener(
  current: () => MenuButtonActions
): (button: MenuButtonView) => void {
  return (button) => {
    const { routePrefix, openExternalLink, openPlans, goHome, goInstall, sections } = current();
    const target = String(button.target || "");
    if (button.kind === "page") return void openExternalLink(withRoutePrefix(target, routePrefix));
    if (button.kind !== "webapp") return void openExternalLink(target);
    if (target === "plans") return void openPlans();
    if (target === "install") {
      goInstall();
      const search = installTargetSearch(window.location.search, {
        platform: String(button.platform || ""),
        app: String(button.app || ""),
      });
      const { pathname, hash } = window.location;
      window.history.replaceState(null, "", `${pathname}${search}${hash}`);
      window.dispatchEvent(new PopStateEvent("popstate"));
      return;
    }
    const section = Object.hasOwn(sections, target) ? sections[target] : undefined;
    if (section) return void section();
    const path = miniAppPathFromStartParam(`page_${target}`);
    if (path) open(withRoutePrefix(path, routePrefix));
    else goHome();
  };
}
