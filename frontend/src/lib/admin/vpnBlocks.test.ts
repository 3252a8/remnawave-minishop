import { describe, expect, it } from "vitest";

import {
  buildVpnBlockListParams,
  buildVpnBlockSummaryParams,
  failureStageBadgeVariant,
  formatGeoLocation,
  formatOperatorPrimary,
  formatServerEndpoint,
} from "./vpnBlocks";

describe("vpnBlocks admin helpers", () => {
  it("builds list query params with normalized filters and offset", () => {
    const params = buildVpnBlockListParams(
      {
        hours: "24",
        serverAddress: " 203.0.113.55 ",
        clientAsn: " as8359 ",
        networkTransport: "cellular",
        failureStage: "xray_outbound_errors",
      },
      2,
      50
    );
    expect(params.get("hours")).toBe("24");
    expect(params.get("limit")).toBe("50");
    expect(params.get("offset")).toBe("100");
    expect(params.get("server_address")).toBe("203.0.113.55");
    expect(params.get("client_asn")).toBe("AS8359");
    expect(params.get("network_transport")).toBe("cellular");
    expect(params.get("failure_stage")).toBe("xray_outbound_errors");
  });

  it("omits empty optional filters", () => {
    const params = buildVpnBlockListParams(
      {
        hours: "168",
        serverAddress: "  ",
        clientAsn: "",
        networkTransport: "",
        failureStage: "",
      },
      0,
      25
    );
    expect(params.toString()).toBe("hours=168&limit=25&offset=0");
    expect(buildVpnBlockSummaryParams("6").toString()).toBe("hours=6&limit=50");
  });

  it("formats server, operator, geo, and badge variants cleanly", () => {
    expect(formatServerEndpoint("198.51.100.10", 443)).toBe("198.51.100.10:443");
    expect(formatServerEndpoint("", null)).toBe("—");
    expect(formatOperatorPrimary("MTS RUS", "25001")).toBe("MTS RUS (25001)");
    expect(formatOperatorPrimary("", "25001")).toBe("25001");
    expect(formatOperatorPrimary("", "")).toBe("—");
    expect(formatGeoLocation("RU", "Krasnodar Krai", "Krasnodar")).toBe(
      "RU · Krasnodar Krai · Krasnodar"
    );
    expect(failureStageBadgeVariant("xray_outbound_errors")).toBe("danger");
    expect(failureStageBadgeVariant("post_connect_probe")).toBe("warning");
    expect(failureStageBadgeVariant("manual_report")).toBe("muted");
  });
});
