/** What device the preview draws and how much of the editor it takes: a column or all of it. */
import { tick } from "svelte";
import { MediaQuery } from "svelte/reactivity";

export function createPreviewSize(pane: () => HTMLElement | null, room = "min-width: 900px") {
  let device = $state<"phone" | "desktop">("phone");
  // The preview stays beside the settings while there is room (an editor — down to tablets);
  // below it opens over them.
  const beside = new MediaQuery(room, true);
  /** A computer needs room to be seen: the settings make way for it. */
  const wide = $derived(device === "desktop" && beside.current);
  let large = $state(false);

  function toggle() {
    large = !large;
    void tick().then(() => pane()?.querySelector<HTMLElement>("[data-preview-large]")?.focus());
  }

  return {
    get device() {
      return device;
    },
    set device(next) {
      device = next;
    },
    get beside() {
      return beside.current;
    },
    get wide() {
      return wide;
    },
    get large() {
      return large;
    },
    toggle,
    reset() {
      large = false;
      device = "phone";
    },
    /** Escape leaves the large preview, not the editor. */
    closeLarge(event: KeyboardEvent) {
      if (event.key !== "Escape" || !large || !beside.current) return;
      // An open list of the window in the preview is closed first.
      if (pane()?.querySelector('[aria-haspopup][aria-expanded="true"]')) return;
      event.preventDefault();
      event.stopPropagation();
      toggle();
    },
  };
}
