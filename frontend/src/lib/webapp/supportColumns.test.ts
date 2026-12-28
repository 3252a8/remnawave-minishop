import { describe, expect, it } from "vitest";
import { ticketColumn } from "./supportColumns";

describe("the columns of the requests", () => {
  it("puts a request where its badge says it is", () => {
    expect(ticketColumn("open")).toBe("waiting");
    expect(ticketColumn("awaiting_admin")).toBe("waiting");
    expect(ticketColumn("awaiting_user")).toBe("answered");
    expect(ticketColumn("resolved")).toBe("closed");
    expect(ticketColumn("closed")).toBe("closed");
    expect(ticketColumn(undefined)).toBe("waiting");
  });
});
