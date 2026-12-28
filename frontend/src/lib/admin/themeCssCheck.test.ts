import { describe, expect, it } from "vitest";
import RU from "../../../../locales/ru.json";
import EN from "../../../../locales/en.json";
import {
  CSS_REFUSALS,
  cssIssueGroups,
  cssIssueText,
  lineRange,
  type ThemeCssIssue,
} from "./themeCssCheck";

const words =
  (locale: Record<string, string>) =>
  (key: string, params: object = {}) => {
    const text = locale[`admin_${key}`];
    if (!text) throw new Error(`no words for ${key}`);
    return Object.entries(params).reduce(
      (out, [name, value]) => out.replaceAll(`{${name}}`, String(value)),
      text
    );
  };

describe("the messages of «Check»", () => {
  it("have words for every kind, in both languages", () => {
    const issues: ThemeCssIssue[] = [
      ...[
        "unclosed",
        "missing",
        "absent",
        "unprotected",
        "setting",
        "important",
        "unknown_role",
      ].map((kind) => ({ line: 1, kind, name: "x", replacement: "y" }) as ThemeCssIssue),
      ...[...CSS_REFUSALS, "theme_storage_full"].map(
        (name) => ({ line: 1, kind: "refused", name, reason: "z" }) as ThemeCssIssue
      ),
    ];
    for (const locale of [RU, EN] as Record<string, string>[])
      for (const issue of issues)
        expect(cssIssueText(words(locale) as never, issue)).not.toMatch(/\{\w+\}/);
  });

  it("say what to write instead", () => {
    const part = { line: 3, kind: "absent", name: "a", replacement: "b" } as ThemeCssIssue;
    expect(cssIssueText(words(RU) as never, part)).toContain("Похоже, нужно b.");
  });
});

it("says the same thing once, with every line", () => {
  const at = words(RU) as never;
  const issue = (line: number, name: string) =>
    ({ line, kind: "important", name }) as ThemeCssIssue;
  const [group, ...others] = cssIssueGroups(at, [issue(3, "a"), issue(9, "b"), issue(9, "c")]);
  expect(group.lines).toEqual([3, 9]);
  expect(others).toEqual([]);
  // Under the settings `!important` is not the theme's layer's.
  expect(cssIssueGroups(at, [issue(3, "a")], true)[0].text).not.toContain("theme.custom");
});

it("finds a line in the text", () => {
  const text = "a {\n  b: c;\n}";
  expect(text.slice(...lineRange(text, 2))).toBe("  b: c;");
  expect(text.slice(...lineRange(text, 3))).toBe("}");
  expect(lineRange(text, 99)).toEqual([12, 13]);
});
