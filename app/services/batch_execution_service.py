from __future__ import annotations

from typing import Any


ALLOWED_OPERATION_TYPES = {"insert", "update", "delete"}


class BatchExecutionService:
    """Registry-aware batch execution and undo."""

    def __init__(self, supabase: Any, schema_registry_service: Any | None = None) -> None:
        self.supabase = supabase
        self.schema_registry_service = schema_registry_service

    def execute_batch(self, *, operations: list[dict[str, Any]], session_log_id: str | None = None, metadata: dict[str, Any] | None = None, gpt_type: str = "action_gpt", summary: str | None = None) -> dict[str, Any]:
        if not operations:
            raise ValueError("operations must not be empty.")
        prepared_operations = [self._normalize_operation(op) for op in operations]
        batch_row = self._create_action_batch(
            session_log_id=session_log_id,
            gpt_type=gpt_type,
            status="confirmed",
            summary=summary,
            metadata=metadata or {},
        )
        batch_id = str(batch_row["id"])
        results = []
        try:
            for index, operation in enumerate(prepared_operations, start=1):
                results.append(self._apply_single_operation(batch_id, index, operation, gpt_type))
            self._update_action_batch_status(batch_id, "applied")
            return {
                "batch_id": batch_id,
                "status": "applied",
                "applied_operations": len(results),
                "operation_count": len(results),
                "results": results,
                "undo_available": True,
            }
        except Exception as exc:
            self._update_action_batch_status(batch_id, "failed", {"error": str(exc)})
            raise

    def undo_batch(self, *, batch_id: str) -> dict[str, Any]:
        batch = self._get_batch_or_raise(batch_id)
        if str(batch.get("status") or "").lower() == "undone":
            raise ValueError(f"Batch {batch_id} has already been undone.")
        operation_logs = self._get_action_operations(batch_id)
        if not operation_logs:
            raise ValueError(f"No action operations found for batch {batch_id}")

        results = []
        for operation_log in reversed(operation_logs):
            results.append(self._undo_single_operation(operation_log))

        self._update_action_batch_status(batch_id, "undone")
        return {"batch_id": batch_id, "status": "undone", "undone_operations": len(results), "results": results}

    def _apply_single_operation(self, batch_id, operation_index, operation, gpt_type):
        registry = self._validate_batch_target(operation["collection_name"], gpt_type)
        table_name = registry["table_name"]
        pk = registry["primary_key_field"]
        op_type = operation["operation_type"]
        record_id = operation.get("record_id")
        data = operation.get("data") or {}
        filters = operation.get("filters") or {}

        if op_type == "insert":
            before_state = None
            after_state = self._execute_insert(table_name, data)
            final_record_id = str(after_state.get(pk)) if after_state.get(pk) is not None else None
        elif op_type == "update":
            target_filters = {pk: record_id} if record_id is not None else filters
            before_state = self._get_single_row_or_raise(table_name, target_filters)
            after_state = self._execute_update(table_name, target_filters, data)
            final_record_id = str(after_state.get(pk)) if after_state.get(pk) is not None else str(record_id)
        elif op_type == "delete":
            target_filters = {pk: record_id} if record_id is not None else filters
            before_state = self._get_single_row_or_raise(table_name, target_filters)
            after_state = None
            self._execute_delete(table_name, target_filters)
            final_record_id = str(before_state.get(pk)) if before_state.get(pk) is not None else str(record_id)
        else:
            raise ValueError(f"Unsupported operation_type: {op_type}")

        log = self._create_action_operation(
            batch_id=batch_id,
            operation_index=operation_index,
            collection_name=operation["collection_name"],
            record_id=final_record_id,
            operation_type=op_type,
            before_state=before_state,
            after_state=after_state,
            resolution_payload={},
            status="applied",
            error_message=None,
        )
        return {
            "action_operation_id": str(log["id"]),
            "operation_index": operation_index,
            "collection_name": operation["collection_name"],
            "record_id": final_record_id,
            "operation_type": op_type,
            "status": "applied",
            "before_state": before_state,
            "after_state": after_state,
        }

    def _undo_single_operation(self, operation_log):
        operation_type = str(operation_log.get("operation_type") or "").strip().lower()
        collection_name = str(operation_log.get("collection_name") or "").strip().lower()
        record_id = operation_log.get("record_id")
        before_state = operation_log.get("before_state")
        registry = self._validate_batch_target(collection_name, "action_gpt")
        table_name = registry["table_name"]
        pk = registry["primary_key_field"]

        if operation_type == "insert":
            self._delete_by_primary_key(table_name, pk, record_id)
            undo_status = "deleted_inserted_row"
        elif operation_type == "delete":
            self._reinsert_row(table_name, before_state)
            undo_status = "reinserted_deleted_row"
        elif operation_type == "update":
            restored_payload = {k: v for k, v in before_state.items() if k != pk}
            self._update_by_primary_key(table_name, pk, record_id, restored_payload)
            undo_status = "restored_previous_state"
        else:
            raise ValueError(f"Unsupported undo operation_type: {operation_type}")

        return {
            "action_operation_id": operation_log.get("id"),
            "collection_name": collection_name,
            "record_id": record_id,
            "operation_type": operation_type,
            "undo_status": undo_status,
        }

    def _validate_batch_target(self, collection_name, gpt_type):
        normalized = str(collection_name or "").strip().lower().replace("-", "_").replace(" ", "_")
        if self.schema_registry_service is not None:
            return self.schema_registry_service.validate_registry_for_batch_target(normalized, gpt_type)
        rows = self.supabase.table("collection_registry").select("*").eq("collection_name", normalized).limit(1).execute().data or []
        if not rows:
            raise ValueError(f"Collection not found in registry: {normalized}")
        row = rows[0]
        return {
            "collection_name": row["collection_name"],
            "table_name": row["table_name"],
            "primary_key_field": row.get("primary_key_field") or "id",
            "default_fields": row.get("default_fields") or [],
            "relationship_targets": row.get("relationship_targets") or [],
            "metadata": row.get("metadata") or {},
        }

    def _create_action_batch(self, *, session_log_id, gpt_type, status, summary, metadata):
        result = self.supabase.table("action_batches").insert({
            "session_log_id": session_log_id,
            "gpt_type": gpt_type,
            "status": status,
            "summary": summary,
            "metadata": metadata,
        }).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create action_batch.")
        return rows[0]

    def _create_action_operation(self, **payload):
        result = self.supabase.table("action_operations").insert(payload).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create action_operation.")
        return rows[0]

    def _update_action_batch_status(self, batch_id, status, metadata_patch=None):
        batch = self._get_batch_or_raise(batch_id)
        metadata = batch.get("metadata") or {}
        if metadata_patch:
            metadata = {**metadata, **metadata_patch}
        self.supabase.table("action_batches").update({"status": status, "metadata": metadata}).eq("id", batch_id).execute()

    def _get_batch_or_raise(self, batch_id):
        rows = self.supabase.table("action_batches").select("*").eq("id", batch_id).limit(1).execute().data or []
        if not rows:
            raise ValueError(f"Batch not found: {batch_id}")
        return rows[0]

    def _get_action_operations(self, batch_id):
        return self.supabase.table("action_operations").select("*").eq("batch_id", batch_id).order("operation_index").execute().data or []

    def _execute_insert(self, table_name, data):
        rows = self.supabase.table(table_name).insert(data).execute().data or []
        if not rows:
            raise ValueError(f"Insert failed for table {table_name}")
        return rows[0]

    def _execute_update(self, table_name, filters, data):
        query = self.supabase.table(table_name).update(data)
        for field_name, value in filters.items():
            query = query.eq(field_name, value)
        rows = query.execute().data or []
        if not rows:
            raise ValueError(f"Update failed for table {table_name}")
        return rows[0]

    def _execute_delete(self, table_name, filters):
        query = self.supabase.table(table_name).delete()
        for field_name, value in filters.items():
            query = query.eq(field_name, value)
        rows = query.execute().data or []
        if not rows:
            raise ValueError(f"Delete failed for table {table_name}")

    def _get_single_row_or_raise(self, table_name, filters):
        query = self.supabase.table(table_name).select("*")
        for field_name, value in filters.items():
            query = query.eq(field_name, value)
        rows = query.limit(1).execute().data or []
        if not rows:
            raise ValueError(f"Record not found in table {table_name}")
        return rows[0]

    def _delete_by_primary_key(self, table_name, primary_key_field, record_id):
        rows = self.supabase.table(table_name).delete().eq(primary_key_field, record_id).execute().data or []
        if not rows:
            raise ValueError(f"Delete by primary key failed for {table_name}.{primary_key_field}={record_id}")

    def _reinsert_row(self, table_name, row):
        rows = self.supabase.table(table_name).insert(row).execute().data or []
        if not rows:
            raise ValueError(f"Reinsert failed for table {table_name}")

    def _update_by_primary_key(self, table_name, primary_key_field, record_id, data):
        rows = self.supabase.table(table_name).update(data).eq(primary_key_field, record_id).execute().data or []
        if not rows:
            raise ValueError(f"Primary-key update failed for {table_name}.{primary_key_field}={record_id}")

    def _normalize_operation(self, operation):
        operation_type = str(operation.get("operation_type") or operation.get("operation") or "").strip().lower()
        collection_name = str(operation.get("collection_name") or operation.get("collection") or "").strip().lower().replace("-", "_").replace(" ", "_")
        record_id = operation.get("record_id")
        filters = operation.get("filters") or {}
        data = operation.get("data") or {}
        if operation_type not in ALLOWED_OPERATION_TYPES:
            raise ValueError(f"Invalid operation_type '{operation_type}'.")
        if not collection_name:
            raise ValueError("Operation is missing collection_name.")
        if operation_type in {"insert", "update"} and not isinstance(data, dict):
            raise ValueError("Operation data must be a dict.")
        if operation_type in {"update", "delete"} and record_id is None and not filters:
            raise ValueError("Update/delete operations require record_id or filters.")
        return {
            "operation_type": operation_type,
            "collection_name": collection_name,
            "record_id": record_id,
            "filters": filters,
            "data": data,
        }
