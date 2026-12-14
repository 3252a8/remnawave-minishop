/**
 * A one-time request to open the active template's editor: payment settings
 * lead to the checkout settings that moved into it. Read once by the template
 * library when the Appearance section opens.
 */
let requested = false;

export function requestCheckoutEditor(): void {
  requested = true;
}

export function takeCheckoutEditorRequest(): boolean {
  const open = requested;
  requested = false;
  return open;
}
