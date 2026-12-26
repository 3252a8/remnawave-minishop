import { describe, expect, it } from "vitest";
import { messageRequestBody } from "$lib/messageImage";
import { createDemoAdminSupportTickets } from "./adminSupportCreate";
import type { DemoAdminUser, DemoRecord, DemoTicket } from "./dataset";

describe("createDemoAdminSupportTickets", () => {
  it("parses flat multipart FormData fields alongside image file parts", () => {
    const tickets: DemoTicket[] = [];
    const messagesByTicket: Record<string, DemoRecord[]> = {};
    const users: DemoAdminUser[] = [{ user_id: 101, username: "alice" }];
    const images = [
      new File([new Uint8Array([1, 2, 3])], "proof-1.png", { type: "image/png" }),
      new File([new Uint8Array([4, 5, 6])], "proof-2.png", { type: "image/png" }),
    ];
    const body = messageRequestBody(
      {
        user_ids: [101],
        subject: "Billing screenshot",
        category: "billing",
        priority: "high",
        body: "",
        body_format: "html",
        buttons: [{ label: "Open", url: "https://example.com", kind: "url" }],
      },
      images
    );

    expect(body).toBeInstanceOf(FormData);
    const result = createDemoAdminSupportTickets({
      options: { method: "POST", body },
      tickets,
      messagesByTicket,
      users,
      actorUserId: 1,
      clone: (value) => structuredClone(value),
    });

    expect(result).toMatchObject({
      ok: true,
      created_count: 1,
      ticket_ids: [4901],
      ticket: {
        ticket_id: 4901,
        user_id: 101,
        subject: "Billing screenshot",
        category: "billing",
        priority: "high",
      },
    });
    expect(tickets).toHaveLength(1);
    expect(messagesByTicket["4901"]?.[0]).toMatchObject({
      body: "",
      body_format: "html",
    });
  });
});
