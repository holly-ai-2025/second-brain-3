from __future__ import annotations

from typing import Any


DEFAULT_ALLOWED_LOAD_MODES = {"standard", "deep", "summary", "schema_only"}
DEFAULT_ALLOWED_GPT_TYPES = {"voice_companion_gpt", "action_gpt", "schema_gpt", "action_gpt", "voice_companion"}


class SchemaRegistryService:
    """Authoritative registry map for collections and snapshot behavior."""

    def __init__(self, supabase: Any) -> None:
        self.supabase = supabase

    def get_registry_rows(self) -> list[dict[str, Any]]:
        result = (
            self.supabase.table("collection_registry")
            .select("*")
            .order("load_priority")
            .order("collection_name")
            .execute()
        )
        return result.data or []

    def get_collection_definition(self, collection_name: str) -> dict[str, Any]:
        normalized_name = self._normalize_collection_name(collection_name)
        result = (
            self.supabase.table("collection_registry")
            .select("*")
            .eq("collection_name", normalized_name)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        if not rows:
            raise ValueError(f"Collection not found in registry: {normalized_name}")
        return self._normalize_registry_row(rows[0])

    def get_schema_overview(self) -> dict[str, Any]:
        rows = [self._normalize_registry_row(row) for row in self.get_registry_rows()]
        return {"count": len(rows), "collections": rows}

    def get_relationship_map(self) -> dict[str, Any]:
        edges = []
        for row in self.get_registry_rows():
            normalized = self._normalize_registry_row(row)
            for target in normalized["relationship_targets"]:
                edges.append({"source_collection": normalized["collection_name"], "target_collection": target})
        return {"count": len(edges), "relationships": edges}

    def get_collection_schema(self, collection_name: str) -> dict[str, Any]:
        return self.get_collection_definition(collection_name)

    def is_collection_accessible_by_gpt(self, collection_name: str, gpt_type: str, allow_if_unspecified: bool = True) -> bool:
        definition = self.get_collection_definition(collection_name)
        allowed = definition["editable_by_gpt_types"]
        if not allowed:
            return allow_if_unspecified
        return gpt_type in allowed

    def validate_registry_for_batch_target(self, collection_name: str, gpt_type: str = "action_gpt") -> dict[str, Any]:
        definition = self.get_collection_definition(collection_name)
        if not self.is_collection_accessible_by_gpt(collection_name, gpt_type, allow_if_unspecified=False):
            raise ValueError(f"Collection '{collection_name}' is not editable by GPT type '{gpt_type}'.")
        return {
            "collection_name": definition["collection_name"],
            "table_name": definition["table_name"],
            "primary_key_field": definition["primary_key_field"],
            "default_fields": definition["default_fields"],
            "relationship_targets": definition["relationship_targets"],
            "metadata": definition["metadata"],
        }

    def build_snapshot_plan(
        self,
        voice_safe_only: bool = False,
        gpt_type: str | None = None,
        explicit_collection_names: list[str] | None = None,
    ) -> dict[str, Any]:
        if explicit_collection_names:
            collections = [self.get_collection_definition(name) for name in explicit_collection_names]
        else:
            collections = []
            for row in self.get_registry_rows():
                normalized = self._normalize_registry_row(row)
                if not normalized["snapshot_included"]:
                    continue
                if voice_safe_only and not normalized["voice_safe"]:
                    continue
                if gpt_type and not self.is_collection_accessible_by_gpt(
                    collection_name=normalized["collection_name"],
                    gpt_type=gpt_type,
                    allow_if_unspecified=True,
                ):
                    continue
                collections.append(normalized)

        collections.sort(key=lambda item: (item["load_priority"], item["collection_name"]))
        return {
            "count": len(collections),
            "voice_safe_only": voice_safe_only,
            "gpt_type": gpt_type,
            "collections": [
                {
                    "collection_name": c["collection_name"],
                    "table_name": c["table_name"],
                    "default_fields": c["default_fields"],
                    "default_limit": c["default_limit"],
                    "load_mode": c["load_mode"],
                    "load_priority": c["load_priority"],
                    "voice_safe": c["voice_safe"],
                    "searchable": c["searchable"],
                }
                for c in collections
            ],
        }

    def upsert_collection_definition(self, **kwargs) -> dict[str, Any]:
        payload = self._build_registry_payload(**kwargs)
        existing = self._get_existing_row_by_collection_name(payload["collection_name"])
        if existing:
            result = (
                self.supabase.table("collection_registry")
                .update(payload)
                .eq("collection_name", payload["collection_name"])
                .execute()
            )
        else:
            result = self.supabase.table("collection_registry").insert(payload).execute()
        rows = result.data or []
        if not rows:
            raise ValueError(f"Registry upsert failed for collection '{payload['collection_name']}'.")
        return self._normalize_registry_row(rows[0])

    def create_collection_definition(self, **kwargs) -> dict[str, Any]:
        normalized_name = self._normalize_collection_name(kwargs["collection_name"])
        if self._get_existing_row_by_collection_name(normalized_name):
            raise ValueError(f"Collection '{normalized_name}' already exists in registry.")
        return self.upsert_collection_definition(**kwargs)

    def _build_registry_payload(self, **kwargs) -> dict[str, Any]:
        collection_name = self._normalize_collection_name(kwargs["collection_name"])
        display_name = str(kwargs["display_name"]).strip()
        table_name = self._normalize_identifier(kwargs["table_name"])
        primary_key_field = self._normalize_identifier(kwargs.get("primary_key_field", "id"))
        default_fields = self._normalize_string_list(kwargs.get("default_fields") or [])
        default_limit = int(kwargs.get("default_limit", 10))
        load_mode = self._normalize_load_mode(kwargs.get("load_mode", "standard"))
        editable_by_gpt_types = self._normalize_gpt_type_list(kwargs.get("editable_by_gpt_types") or [])
        relationship_targets = self._normalize_string_list(kwargs.get("relationship_targets") or [])

        if not collection_name or not display_name or not table_name or not default_fields:
            raise ValueError("collection_name, display_name, table_name, and default_fields are required.")

        return {
            "collection_name": collection_name,
            "display_name": display_name,
            "description": kwargs.get("description"),
            "entity_type": str(kwargs.get("entity_type")).strip().lower() if kwargs.get("entity_type") else None,
            "table_name": table_name,
            "primary_key_field": primary_key_field,
            "default_fields": default_fields,
            "default_limit": default_limit,
            "load_mode": load_mode,
            "load_priority": int(kwargs.get("load_priority", 100)),
            "snapshot_included": bool(kwargs.get("snapshot_included", False)),
            "voice_safe": bool(kwargs.get("voice_safe", False)),
            "searchable": bool(kwargs.get("searchable", True)),
            "vector_enabled": bool(kwargs.get("vector_enabled", False)),
            "editable_by_gpt_types": editable_by_gpt_types,
            "relationship_targets": relationship_targets,
            "metadata": kwargs.get("metadata") or {},
        }

    def _normalize_registry_row(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "collection_name": self._normalize_collection_name(row.get("collection_name")),
            "display_name": str(row.get("display_name") or "").strip(),
            "description": row.get("description"),
            "entity_type": str(row.get("entity_type")).strip().lower() if row.get("entity_type") is not None else None,
            "table_name": self._normalize_identifier(row.get("table_name")),
            "primary_key_field": self._normalize_identifier(row.get("primary_key_field") or "id"),
            "default_fields": self._normalize_string_list(row.get("default_fields")),
            "default_limit": int(row.get("default_limit") or 10),
            "load_mode": self._normalize_load_mode(row.get("load_mode") or "standard"),
            "load_priority": int(row.get("load_priority") or 100),
            "snapshot_included": bool(row.get("snapshot_included")),
            "voice_safe": bool(row.get("voice_safe")),
            "searchable": bool(row.get("searchable", True)),
            "vector_enabled": bool(row.get("vector_enabled")),
            "editable_by_gpt_types": self._normalize_gpt_type_list(row.get("editable_by_gpt_types") or []),
            "relationship_targets": self._normalize_string_list(row.get("relationship_targets") or []),
            "metadata": row.get("metadata") or {},
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"),
        }

    def _normalize_collection_name(self, value: Any) -> str:
        return self._normalize_identifier(value)

    def _normalize_identifier(self, value: Any) -> str:
        text = str(value or "").strip().lower()
        return text.replace("-", "_").replace(" ", "_")

    def _normalize_load_mode(self, value: Any) -> str:
        load_mode = str(value or "").strip().lower()
        if load_mode not in DEFAULT_ALLOWED_LOAD_MODES:
            raise ValueError(f"Invalid load_mode '{load_mode}'.")
        return load_mode

    def _normalize_string_list(self, values: Any) -> list[str]:
        if values is None:
            return []
        if not isinstance(values, list):
            raise ValueError("Expected a list of strings.")
        out, seen = [], set()
        for value in values:
            text = str(value or "").strip().lower()
            if text and text not in seen:
                seen.add(text)
                out.append(text)
        return out

    def _normalize_gpt_type_list(self, values: Any) -> list[str]:
        normalized = self._normalize_string_list(values)
        for item in normalized:
            if item not in DEFAULT_ALLOWED_GPT_TYPES:
                raise ValueError(f"Invalid GPT type '{item}'.")
        return normalized

    def _get_existing_row_by_collection_name(self, collection_name: str) -> dict[str, Any] | None:
        result = (
            self.supabase.table("collection_registry")
            .select("*")
            .eq("collection_name", collection_name)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None
