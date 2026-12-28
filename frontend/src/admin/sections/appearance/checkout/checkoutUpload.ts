import { checkoutLayoutErrorCode } from "$lib/admin/checkoutLayoutsApi";
import { PictureFileError } from "$lib/appearance/media/pictureFile";
import type { Translate } from "$lib/webapp/types";

/** Why a picture was not taken: what it is, its size, or no answer at all. */
export function uploadFailure(at: Translate, cause: unknown, file?: File): string {
  if (cause instanceof PictureFileError) {
    if (cause.problem === "input") return at("checkout_layout_image_input_too_large");
    if (cause.problem === "animated") return at("checkout_layout_image_animated_too_large");
    if (cause.problem === "svg") return at("checkout_layout_image_too_large");
    return at("checkout_layout_image_unreadable");
  }
  const code = checkoutLayoutErrorCode(cause);
  if (code === "checkout_asset_too_large") return at("checkout_layout_image_too_large");
  // An SVG with styles or scripts is an SVG all the same: «SVG is needed» would say nothing.
  if (code === "checkout_asset_invalid" && /\.svg$/i.test(file?.name || ""))
    return at("checkout_layout_image_svg_refused");
  return code ? at("checkout_layout_image_failed") : at("checkout_layout_image_network");
}
