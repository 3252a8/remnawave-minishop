/**
 * The shop's uploaded pictures, one library for the whole admin: the theme editor, the
 * template editor and «Tariffs» see an upload or a removal of any of them at once.
 */
import type { CheckoutLayout } from "$lib/checkout/layout";
import { createPictureLibrary } from "$lib/appearance/media/pictures.svelte";
import {
  deleteCheckoutPicture,
  listCheckoutPictures,
  uploadCheckoutLayoutAsset,
  type AdminApi,
  type CheckoutPicture,
} from "./checkoutLayoutsApi";
import { uploadedPictures } from "./checkoutPictureFields";

function pictureLibrary(api: AdminApi) {
  return createPictureLibrary<CheckoutPicture, CheckoutLayout>({
    list: () => listCheckoutPictures(api),
    upload: (file) => uploadCheckoutLayoutAsset(api, file),
    remove: (picture, confirmed) => deleteCheckoutPicture(api, picture, confirmed),
    uploaded: uploadedPictures,
    prefix: "/api/checkout-layouts/assets/",
  });
}

export type CheckoutPictures = ReturnType<typeof pictureLibrary>;

const shared = new WeakMap<AdminApi, CheckoutPictures>();

/** The library of the admin's API client: the same one for every place that asks. */
export function createCheckoutPictures(api: AdminApi): CheckoutPictures {
  let library = shared.get(api);
  if (!library) {
    library = pictureLibrary(api);
    shared.set(api, library);
  }
  return library;
}
