import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { components } from "$lib/api/openapi.generated";
import { demoTicketArticle, documentsDemoResponse } from "./documentsDemo";

const send = (path: string, method = "GET", body: object = {}) =>
  documentsDemoResponse(path, { method, body: JSON.stringify(body) }, "en") ?? {};
function helpOf(slug: string) {
  const { documents } = send("/admin/documents") as components["schemas"]["AdminDocumentsOut"];
  const help = documents.find((item) => item.slug === slug)?.help;
  if (!help) throw new Error(`${slug} is not in the help`);
  return help;
}

beforeEach(() => {
  const storage = new Map<string, string>();
  vi.stubGlobal("window", {
    localStorage: {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
    },
  });
});
afterEach(() => vi.unstubAllGlobals());

describe("answers to the help of the demo", () => {
  it("counts the customer once, and only for a shown article", () => {
    const before = helpOf("renew-subscription");
    for (let press = 0; press < 2; press += 1)
      expect(send("/support/help/helped", "POST", { slug: "renew-subscription" }).ok).toBe(true);
    demoTicketArticle("renew-subscription", "en");
    demoTicketArticle("renew-subscription", "en");
    expect(helpOf("renew-subscription")).toMatchObject({
      helped: before.helped + 1,
      wrote: before.wrote + 1,
    });
    send("/admin/help/articles", "PUT", { slug: "slow-connection", enabled: false });
    for (const slug of ["slow-connection", "missing"])
      expect(send("/support/help/helped", "POST", { slug })).toEqual({
        ok: false,
        error: "not_found",
      });
  });

  it("refuses an order made from an outdated list", () => {
    const { help_topics, documents, help_revision } = send(
      "/admin/documents"
    ) as components["schemas"]["AdminDocumentsOut"];
    const topics = help_topics.map((topic) => ({
      ...topic,
      articles: documents.filter((item) => item.help?.topic === topic.id).map((item) => item.slug),
    }));
    const renamed = [{ ...topics[0], title: "Start" }, ...topics.slice(1)];
    expect(send("/admin/help", "PUT", { topics: renamed, revision: help_revision }).ok).toBe(true);
    expect(send("/admin/help", "PUT", { topics, revision: help_revision })).toEqual({
      ok: false,
      error: "help_changed",
    });
  });

  it("creates a new topic with its article", () => {
    const help = { topic: "connect", action: "none", enabled: true };
    const add = (slug: string, title: string) =>
      send("/admin/documents", "POST", {
        slug,
        title: slug,
        markdown: "Text",
        help: { ...help, new_topic: { title, icon: "Router" } },
      });
    add("one", "Routers");
    add("two", "routers");
    expect(helpOf("one").topic).toBe("connect-2");
    expect(helpOf("two").topic).toBe("connect-2");
  });

  it("follows a renamed article and leaves with a deleted one", () => {
    const { position: _position, helped, wrote, ...help } = helpOf("how-to-connect");
    const document = { title: "Setup", slug: "setup", markdown: "Text", help };
    send("/admin/documents/how-to-connect", "PUT", document);
    expect(helpOf("setup")).toMatchObject({ helped, wrote });
    send("/admin/documents/setup", "DELETE");
    send("/admin/documents", "POST", document);
    expect(helpOf("setup")).toMatchObject({ helped: 0, wrote: 0 });
  });
});
