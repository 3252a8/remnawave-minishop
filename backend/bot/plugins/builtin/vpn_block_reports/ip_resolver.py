"""Privacy-preserving server-side IP to ASN/ISP/region resolver.

Resolves a caller's IP address into coarse network metadata (ASN, ISP name,
country, region, city) without ever logging or persisting the raw IP address.
Results are cached by coarse subnet (/24 IPv4, /48 IPv6) using SHA-256 keys
in Redis (when configured) and a bounded in-memory LRU cache.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import ipaddress
import json
import logging
import os
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from bot.infra.redis import get_redis, redis_key

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 24 * 60 * 60
_MEMORY_CACHE_MAX = 4096
_DEFAULT_LOOKUP_TIMEOUT_SECONDS = 2.0
_DEFAULT_LOOKUP_URL_TEMPLATE = "https://ipwho.is/{ip}"


@dataclass(frozen=True)
class IpGeoInfo:
    asn: str = ""
    isp: str = ""
    country: str = ""
    region: str = ""
    city: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "asn": self.asn,
            "isp": self.isp,
            "country": self.country,
            "region": self.region,
            "city": self.city,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> IpGeoInfo:
        return cls(
            asn=_clean_text(payload.get("asn"), 32),
            isp=_clean_text(payload.get("isp"), 160),
            country=_clean_text(payload.get("country"), 8).upper(),
            region=_clean_text(payload.get("region"), 120),
            city=_clean_text(payload.get("city"), 120),
        )


GeoFetcher = Callable[[str], Awaitable[IpGeoInfo]]


def _clean_text(value: Any, max_len: int) -> str:
    if value is None:
        return ""
    cleaned = " ".join(str(value).strip().split())
    return cleaned[:max_len]


def _format_asn(raw: Any) -> str:
    text = _clean_text(raw, 32)
    if not text:
        return ""
    upper = text.upper()
    if upper.startswith("AS") and upper[2:].isdigit():
        return upper
    if text.isdigit():
        return f"AS{text}"
    first_token = upper.split(" ", 1)[0]
    if first_token.startswith("AS") and first_token[2:].isdigit():
        return first_token
    return text


def parse_public_ip(raw_ip: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Return a parsed globally routable IP address, or None for local/invalid input."""
    candidate = str(raw_ip or "").strip()
    if not candidate:
        return None
    try:
        parsed = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        parsed = parsed.ipv4_mapped
    if not parsed.is_global:
        return None
    return parsed


def subnet_cache_digest(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> str:
    """Hash a coarse subnet (/24 IPv4 or /48 IPv6) so raw IPs never enter cache keys."""
    prefix_len = 24 if isinstance(ip_obj, ipaddress.IPv4Address) else 48
    network = ipaddress.ip_network(f"{ip_obj}/{prefix_len}", strict=False)
    return hashlib.sha256(str(network).encode("ascii")).hexdigest()


def parse_ipwhois_payload(payload: dict[str, Any]) -> IpGeoInfo:
    """Parse JSON returned by ipwho.is (or compatible schema)."""
    if payload.get("success") is False:
        return IpGeoInfo()
    connection = payload.get("connection")
    conn_dict = connection if isinstance(connection, dict) else {}
    asn = _format_asn(conn_dict.get("asn") or payload.get("asn") or payload.get("as"))
    isp = _clean_text(
        conn_dict.get("isp") or conn_dict.get("org") or payload.get("isp") or payload.get("org"),
        160,
    )
    country = _clean_text(payload.get("country_code") or payload.get("countryCode"), 8).upper()
    region = _clean_text(payload.get("region") or payload.get("regionName"), 120)
    city = _clean_text(payload.get("city"), 120)
    return IpGeoInfo(asn=asn, isp=isp, country=country, region=region, city=city)


def _lookup_mmdb_sync(ip_str: str) -> IpGeoInfo | None:
    """Optional local MaxMind .mmdb lookup when configured and geoip2 is installed."""
    asn_path = os.getenv("VPN_BLOCK_REPORTS_GEOIP_ASN_DB", "").strip()
    city_path = os.getenv("VPN_BLOCK_REPORTS_GEOIP_CITY_DB", "").strip()
    if not asn_path and not city_path:
        return None
    try:
        geoip2_db = importlib.import_module("geoip2.database")
    except Exception:
        return None

    asn = ""
    isp = ""
    country = ""
    region = ""
    city = ""
    found = False

    if asn_path and os.path.isfile(asn_path):
        try:
            with geoip2_db.Reader(asn_path) as reader:
                resp = reader.asn(ip_str)
            asn = _format_asn(getattr(resp, "autonomous_system_number", None))
            isp = _clean_text(getattr(resp, "autonomous_system_organization", None), 160)
            found = found or bool(asn or isp)
        except Exception:
            logger.debug("GeoIP ASN mmdb lookup failed", exc_info=True)

    if city_path and os.path.isfile(city_path):
        try:
            with geoip2_db.Reader(city_path) as reader:
                resp = reader.city(ip_str)
            country = _clean_text(getattr(getattr(resp, "country", None), "iso_code", None), 8)
            subdivisions = getattr(resp, "subdivisions", None)
            most_specific = getattr(subdivisions, "most_specific", None)
            region = _clean_text(getattr(most_specific, "name", None), 120)
            city = _clean_text(getattr(getattr(resp, "city", None), "name", None), 120)
            found = found or bool(country or region or city)
        except Exception:
            logger.debug("GeoIP City mmdb lookup failed", exc_info=True)

    if not found:
        return None
    return IpGeoInfo(
        asn=asn,
        isp=isp,
        country=country.upper(),
        region=region,
        city=city,
    )


async def _fetch_http_geo(ip_str: str, *, url_template: str, timeout_seconds: float) -> IpGeoInfo:
    url = url_template.format(ip=ip_str)
    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=False,
        ) as client:
            response = await client.get(url, headers={"Accept": "application/json"})
        if response.status_code != 200:
            return IpGeoInfo()
        data = response.json()
        if not isinstance(data, dict):
            return IpGeoInfo()
        return parse_ipwhois_payload(data)
    except Exception:
        logger.debug("Remote IP geo lookup unavailable", exc_info=True)
        return IpGeoInfo()


class IpGeoResolver:
    """Bounded-cache server-side resolver for IP -> ASN/ISP/region."""

    def __init__(
        self,
        *,
        fetcher: GeoFetcher | None = None,
        cache_ttl_seconds: int = _CACHE_TTL_SECONDS,
        max_memory_entries: int = _MEMORY_CACHE_MAX,
        timeout_seconds: float = _DEFAULT_LOOKUP_TIMEOUT_SECONDS,
    ) -> None:
        self._fetcher = fetcher
        self._cache_ttl = max(60, int(cache_ttl_seconds))
        self._max_memory = max(64, int(max_memory_entries))
        self._timeout = max(0.2, float(timeout_seconds))
        self._memory: OrderedDict[str, tuple[float, IpGeoInfo]] = OrderedDict()

    def clear_cache(self) -> None:
        self._memory.clear()

    def _memory_get(self, digest: str) -> IpGeoInfo | None:
        entry = self._memory.get(digest)
        if entry is None:
            return None
        expires_at, info = entry
        if time.monotonic() >= expires_at:
            self._memory.pop(digest, None)
            return None
        self._memory.move_to_end(digest)
        return info

    def _memory_set(self, digest: str, info: IpGeoInfo) -> None:
        self._memory[digest] = (time.monotonic() + self._cache_ttl, info)
        self._memory.move_to_end(digest)
        while len(self._memory) > self._max_memory:
            self._memory.popitem(last=False)

    async def _redis_get(self, settings: Any, digest: str) -> IpGeoInfo | None:
        if settings is None or not getattr(settings, "REDIS_URL", None):
            return None
        try:
            async with asyncio.timeout(0.3):
                redis = await get_redis(settings)
                if redis is None:
                    return None
                raw = await redis.get(redis_key(settings, "vpn-block-geo", digest))
            if not raw:
                return None
            decoded = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
            parsed = json.loads(decoded)
            if isinstance(parsed, dict):
                return IpGeoInfo.from_dict(parsed)
        except Exception:
            logger.debug("Redis geo cache read failed", exc_info=True)
        return None

    async def _redis_set(self, settings: Any, digest: str, info: IpGeoInfo) -> None:
        if settings is None or not getattr(settings, "REDIS_URL", None):
            return
        try:
            async with asyncio.timeout(0.3):
                redis = await get_redis(settings)
                if redis is None:
                    return
                await redis.set(
                    redis_key(settings, "vpn-block-geo", digest),
                    json.dumps(info.as_dict(), ensure_ascii=False),
                    ex=self._cache_ttl,
                )
        except Exception:
            logger.debug("Redis geo cache write failed", exc_info=True)

    async def resolve(self, raw_ip: str | None, *, settings: Any = None) -> IpGeoInfo:
        parsed = parse_public_ip(raw_ip)
        if parsed is None:
            return IpGeoInfo()

        digest = subnet_cache_digest(parsed)
        cached = self._memory_get(digest)
        if cached is not None:
            return cached

        redis_cached = await self._redis_get(settings, digest)
        if redis_cached is not None:
            self._memory_set(digest, redis_cached)
            return redis_cached

        ip_str = str(parsed)
        info: IpGeoInfo | None = None
        if self._fetcher is not None:
            try:
                async with asyncio.timeout(self._timeout):
                    info = await self._fetcher(ip_str)
            except Exception:
                logger.debug("Injected IP geo fetcher failed", exc_info=True)
                info = IpGeoInfo()
        else:
            info = _lookup_mmdb_sync(ip_str)
            if info is None and _http_lookup_enabled():
                url_template = (
                    os.getenv("VPN_BLOCK_REPORTS_IP_LOOKUP_URL", "").strip()
                    or _DEFAULT_LOOKUP_URL_TEMPLATE
                )
                info = await _fetch_http_geo(
                    ip_str,
                    url_template=url_template,
                    timeout_seconds=self._timeout,
                )

        resolved = info or IpGeoInfo()
        if any(resolved.as_dict().values()):
            self._memory_set(digest, resolved)
            await self._redis_set(settings, digest, resolved)
        return resolved


def _http_lookup_enabled() -> bool:
    raw = os.getenv("VPN_BLOCK_REPORTS_IP_LOOKUP_ENABLED", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


_DEFAULT_RESOLVER = IpGeoResolver()


def get_default_ip_resolver() -> IpGeoResolver:
    return _DEFAULT_RESOLVER


__all__ = [
    "GeoFetcher",
    "IpGeoInfo",
    "IpGeoResolver",
    "get_default_ip_resolver",
    "parse_ipwhois_payload",
    "parse_public_ip",
    "subnet_cache_digest",
]
