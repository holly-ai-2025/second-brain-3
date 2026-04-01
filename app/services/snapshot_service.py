from __future__ import annotations

from typing import Any

from app.services.schema_registry_service import SchemaRegistryService


class SnapshotService:
    """Registry-driven generated snapshot packs. No snapshots table."""

    def __init__(self, supabase: Any, registry_service: SchemaRegistryService) -> None:
        self.supabase = supabase
        self.registry_service = registry_service

    def load_snapshot(self, *, gpt_type: str, voice_safe_only: bool = False, snapshot_name: str = "base_snapshot", explicit_collection_names: list[str] | None = None, metadata: dict | None = None) -> dict:
        plan = self.registry_service.build_snapshot_plan(
            voice_safe_only=voice_safe_only,
            gpt_type=gpt_type,
            explicit_collection_names=explicit_collection_names,
        )
        collections_payload = []
        total_record_count = 0
        for item in plan["collections"]:
            payload = self._load_collection_from_plan_item(item)
            total_record_count += payload["count"]
            collections_payload.append(payload)
        return {
            "snapshot_name": snapshot_name,
            "snapshot_type": "generated",
            "gpt_type": gpt_type,
            "voice_safe_only": voice_safe_only,
            "collection_count": len(collections_payload),
            "record_count": total_record_count,
            "collections": collections_payload,
            "metadata": metadata or {},
        }

    def refresh_snapshot(self, *, gpt_type: str, voice_safe_only: bool = False, explicit_collection_names: list[str] | None = None, refresh_reason: str = "manual_refresh", metadata: dict | None = None) -> dict:
        return self.load_snapshot(
            gpt_type=gpt_type,
            voice_safe_only=voice_safe_only,
            snapshot_name="refreshed_snapshot",
            explicit_collection_names=explicit_collection_names,
            metadata={"refresh_reason": refresh_reason, **(metadata or {})},
        )

    def load_collection_pack(self, *, collection_name: str, gpt_type: str, limit_override: int | None = None, metadata: dict | None = None) -> dict:
        definition = self.registry_service.get_collection_definition(collection_name)
        if not self.registry_service.is_collection_accessible_by_gpt(collection_name, gpt_type, allow_if_unspecified=True):
            raise ValueError(f"Collection '{collection_name}' is not accessible by GPT type '{gpt_type}'.")
        records = self._fetch_collection_records(
            table_name=definition["table_name"],
            fields=definition["default_fields"],
            limit=(limit_override if limit_override is not None else definition["default_limit"]),
            primary_key_field=definition["primary_key_field"],
        )
        return {
            "pack_type": "collection_pack",
            "collection_name": definition["collection_name"],
            "display_name": definition["display_name"],
            "table_name": definition["table_name"],
            "count": len(records),
            "records": records,
            "metadata": metadata or {},
        }

    def load_entity_linked_pack(self, *, entity_id: str, gpt_type: str, metadata: dict | None = None) -> dict:
        entity = self._get_entity_or_raise(entity_id)
        aliases = self._fetch_rows("entity_aliases", ["id","entity_id","alias_text","alias_type","context_label","metadata","created_at"], [("entity_id","eq",entity_id)], "created_at", 25)
        outgoing = self._fetch_rows("entity_relationships", ["id","from_entity_id","relationship_type","to_entity_id","strength","metadata","created_at"], [("from_entity_id","eq",entity_id)], "created_at", 50)
        incoming = self._fetch_rows("entity_relationships", ["id","from_entity_id","relationship_type","to_entity_id","strength","metadata","created_at"], [("to_entity_id","eq",entity_id)], "created_at", 50)
        return {
            "pack_type": "entity_linked_pack",
            "gpt_type": gpt_type,
            "entity": entity,
            "aliases": aliases,
            "outgoing_relationships": outgoing,
            "incoming_relationships": incoming,
            "metadata": metadata or {},
        }

    def _load_collection_from_plan_item(self, plan_item: dict) -> dict:
        collection_name = plan_item["collection_name"]
        primary_key_field = self.registry_service.get_collection_definition(collection_name)["primary_key_field"]
        records = self._fetch_collection_records(
            table_name=plan_item["table_name"],
            fields=plan_item["default_fields"],
            limit=plan_item["default_limit"],
            primary_key_field=primary_key_field,
        )
        return {
            "collection_name": collection_name,
            "table_name": plan_item["table_name"],
            "count": len(records),
            "fields": plan_item["default_fields"],
            "records": records,
            "load_mode": plan_item["load_mode"],
            "load_priority": plan_item["load_priority"],
            "voice_safe": plan_item["voice_safe"],
            "searchable": plan_item["searchable"],
        }

    def _fetch_collection_records(self, *, table_name: str, fields: list[str], limit: int, primary_key_field: str) -> list[dict]:
        query = self.supabase.table(table_name).select(", ".join(fields)).order(primary_key_field).limit(max(1, int(limit)))
        return query.execute().data or []

    def _fetch_rows(self, table_name: str, fields: list[str], filters: list[tuple], order_by: str | None = None, limit: int | None = None) -> list[dict]:
        query = self.supabase.table(table_name).select(", ".join(fields))
        for field_name, operator, value in filters or []:
            if operator == "eq":
                query = query.eq(field_name, value)
            else:
                raise ValueError(f"Unsupported operator: {operator}")
        if order_by:
            query = query.order(order_by)
        if limit is not None:
            query = query.limit(max(1, int(limit)))
        return query.execute().data or []

    def _get_entity_or_raise(self, entity_id: str) -> dict:
        rows = self.supabase.table("entities").select("*").eq("id", entity_id).limit(1).execute().data or []
        if not rows:
            raise ValueError(f"Entity not found: {entity_id}")
        return rows[0]
