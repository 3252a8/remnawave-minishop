/**
 * The uploaded pictures of the shop, shared by every place of the template editor that
 * offers them. The list of the server is the truth: a picture it does not name is
 * missing, whatever the browser still keeps of it.
 */
import type { CheckoutLayout } from "$lib/checkout/layout";
import {
  deleteCheckoutPicture,
  listCheckoutPictures,
  uploadCheckoutLayoutAsset,
  type AdminApi,
  type CheckoutPicture,
} from "./checkoutLayoutsApi";
import { uploadedPictures } from "./checkoutPictureFields";
import { preparePicture } from "./checkoutPictureFile";

const UPLOADED = "/api/checkout-layouts/assets/";

export function createCheckoutPictures(api: AdminApi) {
  // Null until the list has come: nothing is called missing before that.
  let items = $state.raw<CheckoutPicture[] | null>(null);
  let asked = 0;

  async function load(): Promise<void> {
    const mine = ++asked;
    try {
      const pictures = await listCheckoutPictures(api);
      if (mine === asked) items = pictures;
    } catch {
      // The set is there without it; the next opening asks again.
    }
  }

  return {
    get items() {
      return items;
    },
    load,
    /** The uploaded pictures of a template that this shop does not have. */
    missing(layout: CheckoutLayout): ReadonlySet<string> {
      if (!items) return new Set();
      const here = new Set(items.map((item) => item.url));
      return new Set(
        [...uploadedPictures(layout)].filter((url) => url.startsWith(UPLOADED) && !here.has(url))
      );
    },
    /** Shrinks a file where it has to, sends it and returns its address. */
    async upload(file: File): Promise<string> {
      const { url } = await uploadCheckoutLayoutAsset(api, await preparePicture(file));
      await load();
      return url;
    },
    /** `confirmed`: the templates the owner agreed to change. */
    async remove(picture: CheckoutPicture, confirmed: readonly string[]): Promise<void> {
      await deleteCheckoutPicture(api, picture, confirmed);
      items = items?.filter((item) => item.url !== picture.url) ?? null;
      void load();
    },
  };
}

export type CheckoutPictures = ReturnType<typeof createCheckoutPictures>;
