import { errorPlace } from "$lib/admin/checkoutScreens";
import type { Translate } from "$lib/webapp/types";
import type { CheckoutLabels } from "./checkoutLabels";

/** Why the server refused a template, with the place of the refused field in the editor. */
export function checkoutFailureMessage(
  at: Translate,
  labels: CheckoutLabels,
  { code, path, detail }: { code: string; path: string; detail: string }
): string {
  if (code === "checkout_layout_builtin") return at("checkout_layout_builtin_readonly");
  if (code === "checkout_layout_partly_read") return at("checkout_layout_partly_read");
  if (code !== "checkout_layout_invalid") return at("checkout_layout_save_failed");
  const place = errorPlace(path);
  if (!place) return at("checkout_layout_invalid", { field: path || detail || "—" });
  if (place.step === "template") {
    const section =
      place.section === "looks" ? at("checkout_layout_section_looks") : at("checkout_layout_name");
    return at("checkout_layout_invalid_section", { section, field: path });
  }
  if (place.step === "style")
    return at("checkout_layout_invalid_section", {
      section: at("checkout_layout_step_style"),
      field: path,
    });
  const name = labels.scenarios[place.step].label;
  return place.tab
    ? at("checkout_layout_invalid_screen", {
        screen: name,
        section: labels.tabs[place.tab],
        field: path,
      })
    : at("checkout_layout_invalid_screen_only", { screen: name, field: path });
}
