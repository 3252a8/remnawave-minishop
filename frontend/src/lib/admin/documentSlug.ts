// Latin for the Russian alphabet, in its order from U+0430: a Russian title gets a
// readable address instead of an empty one.
const LATIN = "a b v g d e zh z i y k l m n o p r s t u f kh ts ch sh sch - y - e yu ya".split(" ");
const FIRST_LETTER = 0x430;
const YO = 0x451;

function latin(character: string): string {
  const code = character.charCodeAt(0);
  const letter = code === YO ? "e" : LATIN[code - FIRST_LETTER];
  return letter === undefined ? character : letter === "-" ? "" : letter;
}

export function documentSlug(title: string): string {
  return [...title.trim().toLowerCase().normalize("NFC")]
    .map(latin)
    .join("")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9/]+/g, "-")
    .replace(/-+\//g, "/")
    .replace(/\/-+/g, "/")
    .replace(/^[-/]+|[-/]+$/g, "")
    .replace(/\/{2,}/g, "/");
}
