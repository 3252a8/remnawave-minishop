/**
 * The uploaded pictures of the shop, shared by every place of an editor that offers
 * them. The list of the server is the truth: a picture it does not name is missing,
 * whatever the browser still keeps of it.
 */
import { preparePicture } from "./pictureFile";

/** Where the pictures live: the server's list, upload and removal. */
export type PictureSource<Picture extends { url: string }, Draft> = {
  list(): Promise<Picture[]>;
  upload(file: File): Promise<{ url: string }>;
  remove(picture: Picture, confirmed: readonly string[]): Promise<void>;
  /** The uploaded pictures a draft puts somewhere. */
  uploaded(draft: Draft): ReadonlySet<string>;
  /** The addresses of uploaded pictures start with it. */
  prefix: string;
};

export function createPictureLibrary<Picture extends { url: string }, Draft>(
  source: PictureSource<Picture, Draft>
) {
  // Null until the list has come: nothing is called missing before that.
  let items = $state.raw<Picture[] | null>(null);
  let asked = 0;
  // Editors that keep a draft follow a removal made from any place.
  const removed = new Set<(picture: Picture) => void>();

  async function load(): Promise<void> {
    const mine = ++asked;
    try {
      const pictures = await source.list();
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
    /** The uploaded pictures of a draft that this shop does not have. */
    missing(draft: Draft): ReadonlySet<string> {
      if (!items) return new Set();
      const here = new Set(items.map((item) => item.url));
      return new Set(
        [...source.uploaded(draft)].filter((url) => url.startsWith(source.prefix) && !here.has(url))
      );
    },
    /** Shrinks a file where it has to, sends it and returns its address. */
    async upload(file: File): Promise<string> {
      const { url } = await source.upload(await preparePicture(file));
      await load();
      return url;
    },
    /** `confirmed`: what the owner agreed to change (the templates that show it). */
    async remove(picture: Picture, confirmed: readonly string[]): Promise<void> {
      await source.remove(picture, confirmed);
      items = items?.filter((item) => item.url !== picture.url) ?? null;
      for (const listener of removed) listener(picture);
      void load();
    },
    /** Calls `listener` after each removal; returns what stops it. */
    onremoved(listener: (picture: Picture) => void): () => void {
      removed.add(listener);
      return () => removed.delete(listener);
    },
  };
}
