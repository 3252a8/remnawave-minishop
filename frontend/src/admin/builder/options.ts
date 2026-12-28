/** One choice of a setting: what is stored, its name and a line under it. */
export type Option<T extends string = string> = { value: T; label: string; hint?: string };

/** The choices of a setting in the order of their names. */
export function options<T extends string>(labels: Record<T, string>): Option<T>[] {
  return (Object.keys(labels) as T[]).map((value) => ({ value, label: labels[value] }));
}
