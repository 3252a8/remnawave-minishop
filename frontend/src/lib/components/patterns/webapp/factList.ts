import type { Component } from "svelte";

/** One thing to know, with the icon that tells it from the others. */
export type Fact = {
  icon: Component<{ size?: number }>;
  text: string;
  /** Before the text and stronger than it: «11 years», until…. */
  strong?: string;
  /** For a screen reader, where the icon says what the number is of. */
  label?: string;
  tone?: "warn" | "bad";
  /** The colour of the icon, where it is a mark of something drawn in that colour. */
  color?: string;
};
