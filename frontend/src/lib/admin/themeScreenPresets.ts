/**
 * The starting layouts of the cabinet's screens:
 * a different arrangement of a screen, not a reshuffle. «Start from a layout» puts one in
 * a single change; every block then moves, changes its width and view as on the home
 * screen. The first one of each screen is the core's own; the core's «Support» puts the
 * requests over the help only while one is open.
 */
import type { ComposedScreen } from "$lib/theme/screensComposition";
import type { ScreenPreset } from "./themeScreenEditor";

export const SCREEN_PRESETS: Record<ComposedScreen, readonly ScreenPreset[]> = {
  devices: [
    { id: "cards", blocks: [{ type: "summary" }, { type: "topup" }, { type: "list" }] },
    {
      // The figure on the card of the places, every device drawn large under it.
      id: "stage",
      blocks: [
        { type: "summary", variant: "stage" },
        { type: "topup" },
        { type: "list", variant: "shelf" },
      ],
    },
    {
      id: "number",
      blocks: [
        { type: "summary", variant: "number" },
        { type: "topup" },
        { type: "list", variant: "list" },
      ],
    },
    {
      id: "focus",
      blocks: [
        { type: "summary", variant: "line" },
        { type: "topup" },
        { type: "list", variant: "focus" },
      ],
    },
  ],
  bonuses: [
    { id: "core", blocks: [{ type: "gifts" }, { type: "codes" }, { type: "referrals" }] },
    {
      // What a friend gives comes first, the rest in lines; on a computer side by side.
      id: "offer",
      blocks: [
        { type: "referrals", variant: "offer" },
        { type: "gifts", variant: "line" },
        { type: "codes", variant: "line" },
      ],
      desktop: [
        { type: "referrals", variant: "offer" },
        { type: "gifts", variant: "line", width: 3 },
        { type: "codes", variant: "line", width: 3 },
      ],
    },
    {
      id: "road",
      blocks: [
        { type: "gifts", variant: "box" },
        { type: "codes", variant: "ticket" },
        { type: "referrals", variant: "road" },
      ],
    },
    {
      id: "invite",
      blocks: [
        { type: "referrals", variant: "invite" },
        { type: "codes", variant: "ticket" },
        { type: "gifts", variant: "line" },
      ],
      desktop: [
        { type: "referrals", variant: "invite" },
        { type: "codes", variant: "line", width: 3 },
        { type: "gifts", variant: "line", width: 3 },
      ],
    },
  ],
  settings: [
    {
      id: "list",
      blocks: [
        { type: "profile" },
        { type: "account" },
        { type: "codes" },
        { type: "general" },
        { type: "look" },
        { type: "menu" },
      ],
    },
    {
      // Tiles of their own size, each with its state; the mode as pictures.
      id: "panel",
      blocks: [
        { type: "profile", variant: "line" },
        { type: "account", variant: "panel" },
        { type: "look", variant: "scenes" },
        { type: "menu", variant: "showcase" },
        { type: "codes", variant: "line" },
        { type: "general", variant: "foot" },
      ],
      desktop: [
        { type: "profile", variant: "line" },
        { type: "account", variant: "panel" },
        // Without the buttons of the shop the pictures take the whole row.
        { type: "look", variant: "scenes", width: 3 },
        { type: "menu", variant: "showcase", width: 3 },
        { type: "codes", variant: "line" },
        { type: "general", variant: "foot" },
      ],
    },
    {
      // A badge, and rows with what is set now; on a computer side by side.
      id: "pass",
      blocks: [
        { type: "profile", variant: "pass" },
        { type: "account", variant: "values" },
        { type: "look", variant: "switches" },
        { type: "codes", variant: "ticket" },
        { type: "menu", variant: "chips" },
        { type: "general", variant: "foot" },
      ],
      desktop: [
        { type: "profile", variant: "pass", width: 2 },
        { type: "account", variant: "values", width: 4 },
        { type: "look", variant: "switches", width: 3 },
        { type: "codes", variant: "ticket", width: 3 },
        { type: "menu", variant: "chips" },
        { type: "general", variant: "foot" },
      ],
    },
    {
      // Telegram and the email side by side: the sign-in and the notifications of each.
      id: "channels",
      blocks: [
        { type: "profile", variant: "line" },
        { type: "account", variant: "channels" },
        { type: "look", variant: "switches" },
        { type: "menu", variant: "chips" },
        { type: "codes", variant: "line" },
        { type: "general", variant: "foot" },
      ],
      desktop: [
        { type: "profile", variant: "line" },
        { type: "account", variant: "channels" },
        { type: "look", variant: "switches", width: 3 },
        { type: "codes", variant: "ticket", width: 3 },
        { type: "menu", variant: "chips" },
        { type: "general", variant: "foot" },
      ],
    },
  ],
  support: [
    { id: "tickets", blocks: [{ type: "start" }, { type: "list" }, { type: "help" }] },
    {
      // The latest request open as a conversation; on a computer beside the list.
      id: "chat",
      blocks: [{ type: "chat" }, { type: "start" }, { type: "list" }, { type: "help" }],
      desktop: [
        { type: "start" },
        { type: "list", width: 2 },
        { type: "chat", width: 4 },
        { type: "help" },
      ],
    },
    {
      // Without a published article the requests alone stay.
      id: "help",
      blocks: [{ type: "help" }, { type: "list" }, { type: "start" }],
    },
  ],
};
