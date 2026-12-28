/**
 * Where the items of the round button's fan stand: on arcs above and to the left
 * of the button, a quarter of a circle each, four items to an arc so the round
 * items (48 px) do not touch; the arcs grow outwards. Offsets in pixels from the
 * button's corner, to the left (`x`) and up (`y`).
 */
export const FAN_ARC = 4;
const RADII = [112, 176, 240];

export function fanPlaces(count: number): { x: number; y: number }[] {
  const out: { x: number; y: number }[] = [];
  for (let index = 0; index < count; index++) {
    const ring = Math.min(Math.floor(index / FAN_ARC), RADII.length - 1);
    const onRing = Math.min(FAN_ARC, count - ring * FAN_ARC);
    const step = onRing > 1 ? 90 / (onRing - 1) : 0;
    const angle = ((onRing > 1 ? (index - ring * FAN_ARC) * step : 45) * Math.PI) / 180;
    const radius = RADII[ring];
    out.push({ x: Math.round(Math.cos(angle) * radius), y: Math.round(Math.sin(angle) * radius) });
  }
  return out;
}
