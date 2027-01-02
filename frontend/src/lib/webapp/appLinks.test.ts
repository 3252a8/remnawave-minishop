import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  buildExternalAppLaunchUrl,
  isUnsafeAppUrl,
  readExternalAppLaunchTarget,
} from "./appLinks.js";

const GATEWAY_SCRIPT = (/<script[^>]*>([\s\S]*?)<\/script>/i.exec(
  readFileSync(
    new URL("../../../../backend/bot/app/web/templates/open_app_gateway.html", import.meta.url),
    "utf8"
  )
) ?? [])[1];

function runGateway(hash: string, allowedSchemes: string[] = []) {
  const code = GATEWAY_SCRIPT.replace("__MESSAGES_JSON__", "{}").replace(
    "__ALLOWED_SCHEMES_JSON__",
    JSON.stringify(allowedSchemes)
  );
  const attrs = new Map<string, string>();
  const openLink = {
    textContent: "",
    hidden: false,
    get href() {
      return attrs.get("href") || "";
    },
    set href(val: string) {
      attrs.set("href", val);
    },
    setAttribute: (k: string, v: string) => attrs.set(k, v),
    getAttribute: (k: string) => attrs.get(k) ?? null,
    removeAttribute: (k: string) => attrs.delete(k),
    addEventListener: vi.fn(),
  };
  const stub = () => ({ textContent: "", hidden: false, addEventListener: vi.fn() });
  const elements: Record<string, unknown> = {
    title: stub(),
    status: stub(),
    "open-link": openLink,
    "copy-button": stub(),
    "close-button": stub(),
  };
  const navigated: string[] = [];
  const location = {
    hash,
    get href() {
      return `https://shop.example.test/open-app${hash}`;
    },
    set href(val: string) {
      navigated.push(val);
    },
  };
  (
    new Function("window", "document", "navigator", "URL", "URLSearchParams", code) as (
      ...args: unknown[]
    ) => void
  )(
    { location, setTimeout, clearTimeout, addEventListener: vi.fn(), close: vi.fn() },
    { hidden: false, getElementById: (id: string) => elements[id], addEventListener: vi.fn() },
    { userAgent: "Mozilla/5.0", clipboard: { writeText: vi.fn() } },
    URL,
    URLSearchParams
  );
  return { navigated, openLink };
}

afterEach(() => vi.useRealTimers());

describe("appLinks and /open-app validation", () => {
  const blocked = [
    "//evil.example/login",
    "\\\\evil.example\\share",
    "/admin",
    "evil.example/path",
    ..."file:///etc/passwd blob:https://shop.example.test/id filesystem:https://shop.example.test/temp about:blank ms-msdt:/id search-ms:query=1 smb://evil.example/share ftp://evil.example/file javascript:alert(1) data:text/html,x vbscript:msgbox(1)".split(
      " "
    ),
  ];

  it("rejects protocol-relative, relative, and dangerous schemes in appLinks", () => {
    for (const target of blocked) {
      expect(isUnsafeAppUrl(target)).toBe(true);
      expect(readExternalAppLaunchTarget({ hash: `#url=${encodeURIComponent(target)}` })).toBe("");
      expect(buildExternalAppLaunchUrl(target, { href: "https://shop.example.test/" })).toBe("");
    }
    const payUrl = "https://bank.example.test/pay?id=1";
    expect(isUnsafeAppUrl(payUrl)).toBe(false);
    expect(readExternalAppLaunchTarget({ hash: `#url=${encodeURIComponent(payUrl)}` })).toBe("");
    expect(
      readExternalAppLaunchTarget({ hash: `#kind=payment&url=${encodeURIComponent(payUrl)}` })
    ).toBe("");
    expect(buildExternalAppLaunchUrl(payUrl, { href: "https://shop.example.test/" })).toBe("");
    for (const ok of [
      "happ://add/sub",
      "vless://profile",
      "incy://crypt1/a",
      "tg://resolve?id=1",
    ]) {
      expect(isUnsafeAppUrl(ok)).toBe(false);
      expect(readExternalAppLaunchTarget({ hash: `#url=${encodeURIComponent(ok)}` })).toBe(ok);
    }
  });

  it("blocks open redirects, unsafe schemes, and kind=payment in open_app_gateway.html", () => {
    vi.useFakeTimers();
    const badHashes = [
      ...blocked.map((t) => `#url=${encodeURIComponent(t)}`),
      "#url=https%3A%2F%2Fevil.example%2Fphish",
      "#url=unknownscheme%3A%2F%2Ffoo",
      "#kind=payment&url=https%3A%2F%2Fphishing.example%2Fpay",
    ];
    for (const hash of badHashes) {
      const { navigated, openLink } = runGateway(hash);
      vi.advanceTimersByTime(500);
      expect(navigated, hash).toEqual([]);
      expect(openLink.getAttribute("aria-disabled"), hash).toBe("true");
      expect(openLink.href, hash).toBe("");
    }
    const allowed = runGateway("#url=customvpn%3A%2F%2Fadd%2Fsub", ["customvpn"]);
    vi.advanceTimersByTime(100);
    expect(allowed.navigated).toEqual(["customvpn://add/sub"]);
    expect(allowed.openLink.href).toBe("customvpn://add/sub");
  });
});
