import { expect, it } from "vitest";
import type { components } from "../api/openapi.generated";
import type { ThemeBuilder } from "./builder";

/** Every field with every value it takes, as `.style.motion=none`; a free one, `=${string}`. */
type Paths<T, P extends string = ""> = T extends readonly (infer Item)[]
  ? Paths<NonNullable<Item>, `${P}[]`>
  : T extends object
    ? string extends keyof T
      ? `${P}.${string}`
      : {
          [Name in keyof T & string]-?: Paths<NonNullable<T[Name]>, `${P}.${Name}`>;
        }[keyof T & string]
    : T extends string | number | boolean
      ? `${P}=${T}`
      : never;

type Server = Paths<components["schemas"]["ThemeBuilder"]>;
type Client = Paths<ThemeBuilder>;

/** Free on the server, which checks them by a pattern; the type here names the values. */
type Checked =
  | `.screens.cabinet.${string}blocks[].type=${string}`
  | `.screens.cabinet.home.subscription.show.${string}`
  | `.style.${"shape" | "buttons"}.shadow.color=${string}`
  | `.style.icons.set.${string}`
  | `.style.variants.${string}`;
/** Enumerated on the server, any number here. */
type Hours = `.style.progress.thresholds.expiring=${number}`;
/** The grain was a switch before it had strengths; the server still reads one. */
type OldGrain = `.style.background.params.grain=${boolean}`;

// The check is of types: `npm run typecheck:ts` fails and names the field.
it("knows every setting the server takes and names none it refuses", () => {
  const unknownHere: never[] = [] as Exclude<Server, Client | Checked>[];
  const refusedThere: never[] = [] as Exclude<Client, Server | Hours | OldGrain>[];
  expect([...unknownHere, ...refusedThere]).toEqual([]);
});
