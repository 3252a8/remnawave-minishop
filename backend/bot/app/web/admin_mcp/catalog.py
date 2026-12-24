"""Catalog of the admin API operations an agent can discover and call.

The catalog is built from the running application's router and the registered
route contracts, i.e. the same source as ``openapi.json``. It therefore covers
core routes and every admin route a plugin registered at startup, and it stays
in sync with the API without a separate list to maintain.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from bot.app.web.route_contracts import get_contracts
from bot.plugins.loader import EXTERNAL_ADMIN_ROUTES
from bot.services.admin_api_tokens import (
    DENIED_AREAS,
    Access,
    access_for_method,
    area_for_path,
    is_high_risk,
)

_SCHEMA_REF_PREFIX = "#/components/schemas/"
_MAX_INLINE_DEPTH = 6


@dataclass(frozen=True)
class AdminOperation:
    operation_id: str
    method: str
    path: str
    area: str
    access: Access
    summary: str
    spec: dict[str, Any]

    @property
    def search_text(self) -> str:
        return f"{self.operation_id} {self.summary} {self.path}".lower().replace("_", " ")


@dataclass(frozen=True)
class AdminArea:
    area: str
    read_operations: int
    write_operations: int

    @property
    def high_risk_read(self) -> bool:
        return is_high_risk(self.area, "read")

    @property
    def high_risk_write(self) -> bool:
        return self.write_operations > 0 and is_high_risk(self.area, "write")


@dataclass(frozen=True)
class AdminCatalog:
    operations: tuple[AdminOperation, ...]
    schemas: dict[str, Any]
    areas: tuple[AdminArea, ...]

    def get(self, operation_id: str) -> AdminOperation | None:
        for operation in self.operations:
            if operation.operation_id == operation_id:
                return operation
        return None

    @property
    def area_names(self) -> frozenset[str]:
        return frozenset(area.area for area in self.areas)


def build_admin_catalog(app: web.Application) -> AdminCatalog:
    # The OpenAPI module imports the route setup, which imports this package.
    from bot.app.web.openapi import build_openapi_paths, openapi_components

    contracts = get_contracts()
    paths = build_openapi_paths(app, contracts)
    operations: list[AdminOperation] = []
    # Factories and unrelated plugins can register multiple handlers with the same name.
    counts_by_id = Counter(spec["operationId"] for item in paths.values() for spec in item.values())
    external = app.get(EXTERNAL_ADMIN_ROUTES, set())
    for path, path_item in paths.items():
        for method, spec in path_item.items():
            area = area_for_path(path, external=(method.upper(), path) in external)
            if area is None or area in DENIED_AREAS:
                continue
            operation_id = str(spec["operationId"])
            if counts_by_id[operation_id] > 1:
                operation_id = f"{operation_id}:{path}"
            operations.append(
                AdminOperation(
                    operation_id=operation_id,
                    method=method.upper(),
                    path=path,
                    area=area,
                    access=access_for_method(method),
                    summary=str(spec.get("summary") or ""),
                    spec=spec,
                )
            )
    operations.sort(key=lambda item: (item.area, item.path, item.method))

    counts: dict[str, list[int]] = {}
    for operation in operations:
        bucket = counts.setdefault(operation.area, [0, 0])
        bucket[0 if operation.access == "read" else 1] += 1
    areas = tuple(
        AdminArea(area=name, read_operations=reads, write_operations=writes)
        for name, (reads, writes) in sorted(counts.items())
    )
    schemas = openapi_components(contracts).get("schemas", {})
    return AdminCatalog(operations=tuple(operations), schemas=dict(schemas), areas=areas)


_CATALOGS: dict[int, tuple[web.Application, AdminCatalog]] = {}


def admin_catalog_for(app: web.Application) -> AdminCatalog:
    """Return the catalog of ``app``; routes are fixed once the app has started."""

    cached = _CATALOGS.get(id(app))
    if cached is not None and cached[0] is app:
        return cached[1]
    catalog = build_admin_catalog(app)
    if len(_CATALOGS) >= 8:
        _CATALOGS.clear()
    _CATALOGS[id(app)] = (app, catalog)
    return catalog


def inline_schema(
    schema: Any,
    schemas: dict[str, Any],
    *,
    depth: int = 0,
    seen: frozenset[str] = frozenset(),
) -> Any:
    """Resolve component ``$ref``s so an agent sees the whole shape in one place."""

    if isinstance(schema, list):
        return [inline_schema(item, schemas, depth=depth, seen=seen) for item in schema]
    if not isinstance(schema, dict):
        return schema
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith(_SCHEMA_REF_PREFIX):
        name = ref[len(_SCHEMA_REF_PREFIX) :]
        target = schemas.get(name)
        if target is None or name in seen or depth >= _MAX_INLINE_DEPTH:
            return {"type": "object", "description": f"See schema {name}."}
        resolved = inline_schema(target, schemas, depth=depth + 1, seen=seen | {name})
        extra = {key: value for key, value in schema.items() if key != "$ref"}
        if extra and isinstance(resolved, dict):
            return {**resolved, **inline_schema(extra, schemas, depth=depth, seen=seen)}
        return resolved

    result: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "title" and isinstance(value, str):
            continue  # Pydantic's class-name titles only add noise for an agent.
        if key in _DATA_KEYWORDS:
            result[key] = value
        elif key in _SCHEMA_MAP_KEYWORDS and isinstance(value, dict):
            result[key] = {
                name: inline_schema(sub_schema, schemas, depth=depth, seen=seen)
                for name, sub_schema in value.items()
            }
        else:
            result[key] = inline_schema(value, schemas, depth=depth, seen=seen)
    return result


_DATA_KEYWORDS = frozenset({"const", "default", "enum", "example", "examples"})
_SCHEMA_MAP_KEYWORDS = frozenset({"$defs", "definitions", "patternProperties", "properties"})
