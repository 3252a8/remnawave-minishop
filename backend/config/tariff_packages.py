"""Packages a tariff sells apart: traffic by size and device slots by count, per currency."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field, RootModel, model_validator

from config.subscription_periods import PeriodUnit
from config.tariff_config_utils import normalize_currency_key

Currency = str


class TrafficPackage(BaseModel):
    gb: float
    price: float

    @model_validator(mode="after")
    def validate_values(self) -> TrafficPackage:
        if self.gb <= 0:
            raise ValueError("package gb must be greater than zero")
        if self.price < 0:
            raise ValueError("package price must be non-negative")
        return self


class HwidDevicePackage(BaseModel):
    count: int
    price: float
    traffic_bonus_gb: float = 0.0
    prices: dict[str, float] = Field(default_factory=dict)
    min_price: float | None = None
    period_unit: PeriodUnit = "month"

    @model_validator(mode="after")
    def validate_values(self) -> HwidDevicePackage:
        if self.count <= 0:
            raise ValueError("device package count must be greater than zero")
        if self.price < 0:
            raise ValueError("device package price must be non-negative")
        if not math.isfinite(self.traffic_bonus_gb) or self.traffic_bonus_gb < 0:
            raise ValueError("device package traffic_bonus_gb must be finite and non-negative")
        normalized_prices: dict[str, float] = {}
        for period, value in (self.prices or {}).items():
            period_key = str(period).strip()
            if not period_key:
                raise ValueError("device package price period must not be empty")
            try:
                period_months = int(period_key)
            except (TypeError, ValueError) as exc:
                raise ValueError("device package price period must be an integer") from exc
            if period_months <= 0:
                raise ValueError("device package price period must be positive")
            if float(value) < 0:
                raise ValueError("device package period price must be non-negative")
            normalized_prices[str(period_months)] = float(value)
        self.prices = normalized_prices
        if self.min_price is not None and self.min_price < 0:
            raise ValueError("device package min_price must be non-negative")
        return self

    def price_for_period(self, months: int) -> float:
        months_int = max(1, int(months or 1))
        value = self.prices.get(str(months_int))
        if value is not None:
            return float(value)
        factor = months_int / 30 if self.period_unit == "day" else months_int
        return float(self.price) * factor


class PackageSet(RootModel[dict[str, list[TrafficPackage]]]):
    root: dict[str, list[TrafficPackage]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if data is None:
            return {}
        if not isinstance(data, dict):
            return data
        normalized: dict[str, Any] = {}
        for currency, packages in data.items():
            key = normalize_currency_key(currency, default="")
            if not key:
                raise ValueError("package currency must not be empty")
            normalized[key] = packages or []
        return normalized

    def for_currency(self, currency: Currency) -> list[TrafficPackage]:
        return list(self.root.get(normalize_currency_key(currency), []) or [])

    @property
    def rub(self) -> list[TrafficPackage]:
        return self.for_currency("rub")

    @property
    def stars(self) -> list[TrafficPackage]:
        return self.for_currency("stars")

    @property
    def non_stars_currencies(self) -> list[str]:
        return [
            currency for currency, packages in self.root.items() if currency != "stars" and packages
        ]

    def has_any(self) -> bool:
        return any(bool(packages) for packages in self.root.values())


class HwidDevicePackageSet(RootModel[dict[str, list[HwidDevicePackage]]]):
    root: dict[str, list[HwidDevicePackage]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if data is None:
            return {}
        if not isinstance(data, dict):
            return data
        normalized: dict[str, Any] = {}
        for currency, packages in data.items():
            key = normalize_currency_key(currency, default="")
            if not key:
                raise ValueError("device package currency must not be empty")
            normalized[key] = packages or []
        return normalized

    @model_validator(mode="after")
    def validate_logical_packages(self) -> HwidDevicePackageSet:
        bonuses_by_count: dict[int, float] = {}
        for currency, packages in self.root.items():
            seen_counts: set[int] = set()
            for package in packages:
                if package.count in seen_counts:
                    raise ValueError(
                        f"duplicate device package count {package.count} for currency {currency}"
                    )
                seen_counts.add(package.count)
                expected_bonus = bonuses_by_count.setdefault(
                    package.count, float(package.traffic_bonus_gb)
                )
                if not math.isclose(
                    expected_bonus,
                    float(package.traffic_bonus_gb),
                    rel_tol=0,
                    abs_tol=1e-9,
                ):
                    raise ValueError(
                        "device package traffic_bonus_gb must match across currencies "
                        f"for count {package.count}"
                    )
        return self

    def for_currency(self, currency: Currency) -> list[HwidDevicePackage]:
        return list(self.root.get(normalize_currency_key(currency), []) or [])

    @property
    def rub(self) -> list[HwidDevicePackage]:
        return self.for_currency("rub")

    @property
    def stars(self) -> list[HwidDevicePackage]:
        return self.for_currency("stars")

    def has_any(self) -> bool:
        return any(bool(packages) for packages in self.root.values())
