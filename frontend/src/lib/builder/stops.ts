/**
 * The stops of a slider with the value the draft holds among them: a theme written by hand
 * or by an older editor may have one between the stops, and the slider shows it as it is.
 */
export function withStop(stops: readonly number[], chosen: number | undefined): number[] {
  if (chosen === undefined || !Number.isFinite(chosen) || stops.includes(chosen)) return [...stops];
  return [...stops, chosen].sort((one, other) => one - other);
}
