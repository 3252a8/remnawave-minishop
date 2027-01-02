type LocationLike = {
  hash?: string;
  href?: string;
};

const URI_SCHEME_RE = /^([a-z][a-z0-9+.-]{1,31}):/i;
const BLOCKED_URI_SCHEMES = new Set(
  "about blob data file filesystem ftp ftps javascript ms-msdt search-ms smb vbscript ws wss".split(
    " "
  )
);
const ALLOWED_APP_LAUNCH_SCHEMES = new Set(
  (
    "amnezia amneziawg clash clash-verge clashmeta clashmi clashx flclash flclashx foxray happ" +
    " hiddify hy2 hysteria hysteria2 incy karing koala-clash loon nekobox nekoray prizrak-box" +
    " quantumult-x rabbithole shadowrocket sing-box ss ssconf stash streisand surge tg trojan tuic" +
    " v2box v2rayn v2rayng v2raytun vless vmess wireguard"
  ).split(" ")
);

export function hasControlChars(value: unknown): boolean {
  return Array.from(String(value || "")).some((char) => {
    const code = char.charCodeAt(0);
    return code <= 31 || code === 127;
  });
}

function extractSafeUriScheme(value: unknown): string {
  const raw = String(value || "").trim();
  if (!raw || hasControlChars(raw) || /^(?:\/|\\)/.test(raw)) return "";
  const match = URI_SCHEME_RE.exec(raw);
  if (!match || raw.length <= match[0].length) return "";
  const scheme = match[1].toLowerCase();
  return BLOCKED_URI_SCHEMES.has(scheme) ? "" : scheme;
}

export function isUnsafeAppUrl(value: unknown): boolean {
  const scheme = extractSafeUriScheme(value);
  if (!scheme) return true;
  if (scheme === "http" || scheme === "https") return !isHttpUrl(value);
  return false;
}

export function isHttpUrl(value: unknown): boolean {
  const raw = String(value || "").trim();
  if (!raw || hasControlChars(raw) || !/^https?:\/\//i.test(raw)) return false;
  try {
    const parsed = new URL(raw);
    return (
      (parsed.protocol === "http:" || parsed.protocol === "https:") && Boolean(parsed.hostname)
    );
  } catch {
    return false;
  }
}

export function isAllowedAppLaunchUrl(value: unknown): boolean {
  const scheme = extractSafeUriScheme(value);
  if (!scheme || scheme === "http" || scheme === "https") return false;
  return ALLOWED_APP_LAUNCH_SCHEMES.has(scheme);
}

export function isExternalAppLaunchPath(pathname: unknown): boolean {
  const normalized = String(pathname || "")
    .trim()
    .replace(/\/+$/, "");
  return normalized === "/open-app";
}

export function readExternalAppLaunchTarget(locationRef: LocationLike | null = null): string {
  const ref = locationRef || (typeof window === "undefined" ? null : window.location);
  if (!ref?.hash) return "";

  const params = new URLSearchParams(ref.hash.replace(/^#/, ""));
  if (params.get("kind") === "payment") return "";
  const target = String(params.get("url") || "").trim();
  if (!isAllowedAppLaunchUrl(target)) return "";
  return target;
}

export function buildExternalAppLaunchUrl(
  value: unknown,
  locationRef: LocationLike | null = null,
  language: unknown = ""
): string {
  const target = String(value || "").trim();
  if (isUnsafeAppUrl(target) || isHttpUrl(target)) return "";

  const ref = locationRef || (typeof window === "undefined" ? null : window.location);
  if (!ref?.href) return "";

  const url = new URL("/open-app", ref.href);
  const lang = String(language || "")
    .trim()
    .toLowerCase();
  if (/^[a-z]{2}(?:-[a-z0-9]{2,8})?$/.test(lang)) {
    url.searchParams.set("lang", lang);
  }
  url.hash = new URLSearchParams({ url: target }).toString();
  return url.href;
}

export function openUrlWithHiddenAnchor(url: unknown): void {
  const target = String(url || "").trim();
  // Guard the navigation sink itself: require a valid non-blocked URI scheme
  // and reject control characters, relative URLs, and protocol-relative URLs
  // even if a caller forgets to pre-validate.
  if (isUnsafeAppUrl(target)) {
    return;
  }
  try {
    const anchor = document.createElement("a");
    anchor.href = target;
    anchor.target = "_self";
    anchor.rel = "noreferrer";
    anchor.style.display = "none";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } catch {
    window.location.assign(target);
  }
}
