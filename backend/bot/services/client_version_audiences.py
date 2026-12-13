"""Stable client identities and numeric versions from the panel's last observed User-Agent."""

import re
from dataclasses import dataclass

CLIENTS = {
    "rabbithole": ("RabbitHole", "rabbithole"),
    "koala-clash": ("Koala Clash", "koala[-_ ]?clash"),
    "shadowrocket": ("Shadowrocket", "shadowrocket"),
    "streisand": ("Streisand", "streisand"),
    "v2rayng": ("v2rayNG", "v2rayng"),
    "v2rayn": ("v2rayN", "v2rayn"),
    "v2raytun": ("v2RayTun", "v2ray[-_ ]?tun"),
    "mihomo": ("Mihomo", r"mihomo(?:\s+meta)?|clash[._ -]?meta"),
    "hiddify": ("Hiddify", "hiddify"),
    "sing-box": ("sing-box", "sing[-_ ]?box|sfa|sfi|sfm|sft"),
    "nekobox": ("NekoBox", "nekobox"),
    "clash-verge": ("Clash Verge", "clash[-_ ]?verge"),
    "flclash": ("FlClash", "flclashx?"),
    "karing": ("Karing", "karing"),
    "stash": ("Stash", "stash"),
    "happ": ("Happ", "happ"),
    "incy": ("Incy", "incy"),
    "prizrak": ("Prizrak", "prizrak"),
}
PLATFORMS = {"ios", "ipados", "macos", "android", "windows", "linux", "tvos"}
_PATTERNS = [
    (key, re.compile(r"^(?:" + alias + r")(?=$|[\s/])(?:[\s/]+([^\s/]+))?", re.I))
    for key, (_, alias) in CLIENTS.items()
]
_VERSION = re.compile(
    r"v?(\d{1,8}(?:\.\d{1,8}){0,5})(?:[-.]?(alpha|beta|rc)[.-]?(\d{0,6}))?(?:\+[\w.-]+)?", re.I
)


def version_key(text):
    match = _VERSION.fullmatch(text or "")
    if not match:
        return None
    components = tuple(map(int, match[1].split(".")))
    padded = components + (0,) * (6 - len(components))
    stage = {"alpha": 0, "beta": 1, "rc": 2, "": 3}[(match[2] or "").lower()]
    return (*padded, stage, int(match[3] or 0))


def device_client(user_agent):
    ua = str(user_agent or "").strip()[:256]
    for key, pattern in _PATTERNS:
        if match := pattern.match(ua):
            return key, version_key(match[1])
    return None, None


@dataclass(frozen=True)
class ClientRule:
    target: str
    app: str
    version: tuple[int, ...]
    platform: str
    label: str

    def matches(self, version, platform: str) -> bool:
        return (
            version is not None
            and version < self.version
            and (not self.platform or platform == self.platform)
        )


def parse_client_rule(target: str) -> ClientRule | None:
    if len(target) > 64:
        return None
    parts = target.split(":")
    if (
        len(parts) not in (4, 6)
        or parts[0] != "client"
        or parts[2] != "lt"
        or parts[1] not in CLIENTS
    ):
        return None
    platform = parts[5] if len(parts) == 6 else ""
    if len(parts) == 6 and (parts[4] != "os" or platform not in PLATFORMS):
        return None
    version = version_key(parts[3])
    if version is None or not re.fullmatch(r"[a-z0-9.-]+", parts[3]):
        return None
    label = f"{CLIENTS[parts[1]][0]} < {parts[3]}"
    if platform:
        label += f" · {platform}"
    return ClientRule(target, parts[1], version, platform, label)
