from __future__ import annotations

from typing import Any


ALLOWED_MEMORY_CATEGORIES = {
    "fact",
    "preference",
    "idea",
    "unresolved_follow_up",
    "inbox_candidate",
    "session_summary",
    "entity_linked_observation",
}

ALLOWED_CLOSURE_COMMANDS = {"done", "table", "confirm", "discard"}

MEMORY_CATEGORY_TO_MEMORY_KIND = {
    "fact": "fact",
    "preference": "preference",
    "idea": "idea",
    "unresolved_follow_up": "follow_up",
    "inbox_candidate": "inbox_candidate",
    "session_summary": "summary",
    "entity_linked_observation": "observation",
}


class SessionMemoryService:
    """Stores session value independently of operational batch execution."""

    def __init__(self, supabase: Any, entity_resolution_service: Any) -> None:
        self.supabase = supabase
        self.entity_resolution_service = entity_resolution_service

    def save_session_memory(
        self,
        *,
        gpt_type: str,
        session_type: str,
        closure_command: str,
        session_memory_items: list[dict[str, Any]],
        conversation_id: str | None = None,
        snapshot_type: str | None = None,
        snapshot_context: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        session_summary: str | None = None,
        source: str | None = "session_memory_service",
        auto_create_conversation: bool = True,
        write_resolution_logs: bool = True,
    ) -> dict[str, Any]:
        normalized_metadata = metadata or {}
        prepared_items = self._prepare_session_memory_items(session_memory_items)

        if conversation_id:
            conversation = self._get_conversation_or_raise(conversation_id)
            resolved_conversation_id = str(conversation["id"])
            conversation_created = False
        else:
            if not auto_create_conversation:
                raise ValueError("conversation_id is required when auto_create_conversation is False.")
            conversation = self._create_conversation(
                session_name=None,
                session_type=session_type,
                source=source,
                metadata={"created_by": "session_memory_service", **normalized_metadata},
            )
            resolved_conversation_id = str(conversation["id"])
            conversation_created = True

        session_log = self._create_session_log(
            conversation_id=resolved_conversation_id,
            gpt_type=gpt_type,
            session_type=session_type,
            closure_command=closure_command,
            snapshot_type=snapshot_type,
            snapshot_context=snapshot_context or {},
            status="completed",
            metadata=normalized_metadata,
        )
        session_log_id = str(session_log["id"])

        summary_segment = self._create_summary_segment(
            conversation_id=resolved_conversation_id,
            session_type=session_type,
            closure_command=closure_command,
            session_summary=session_summary,
            session_memory_items=prepared_items,
            metadata={"session_log_id": session_log_id, "gpt_type": gpt_type},
        )
        summary_segment_id = str(summary_segment["id"])

        resolution_result = self.entity_resolution_service.resolve_for_session_memory_items(
            session_memory_items=prepared_items,
            session_log_id=session_log_id,
            loaded_entities=[],
            linked_entity_ids=[],
            write_logs=write_resolution_logs,
        )
        resolution_map = self._build_resolution_map(resolution_result)

        stored_session_items = []
        promoted_facts = []
        promoted_memories = []

        segment_entity_ids = self._collect_resolved_entity_ids_from_items(prepared_items, resolution_map)
        self._link_entities_to_segment(summary_segment_id, segment_entity_ids)

        for item in prepared_items:
            item_entity_ids = self._resolve_item_entity_ids(item, resolution_map)
            session_row = self._create_session_memory_item(
                session_log_id=session_log_id,
                memory_category=item["memory_category"],
                content=item["content"],
                summary=item.get("summary"),
                resolved_entity_ids=item_entity_ids,
                source_segment_ids=[summary_segment_id],
                promoted_to_memory_id=None,
                metadata=item.get("metadata") or {},
            )
            stored_session_items.append(session_row)

            promoted_fact = None
            if self._should_promote_to_fact(item["memory_category"]):
                promoted_fact = self._create_fact_from_session_item(
                    conversation_id=resolved_conversation_id,
                    segment_id=summary_segment_id,
                    item=item,
                )
                promoted_facts.append(promoted_fact)
                self._link_entities_to_fact(str(promoted_fact["id"]), item_entity_ids)

            if self._should_promote_to_memory(item["memory_category"]):
                promoted_memory = self._create_memory_from_session_item(
                    conversation_id=resolved_conversation_id,
                    segment_id=summary_segment_id,
                    fact_id=str(promoted_fact["id"]) if promoted_fact else None,
                    item=item,
                )
                promoted_memories.append(promoted_memory)
                self._update_session_memory_item_promoted_memory_id(
                    session_memory_item_id=str(session_row["id"]),
                    memory_id=str(promoted_memory["id"]),
                )
                self._link_entities_to_memory(str(promoted_memory["id"]), item_entity_ids)

        return {
            "conversation_id": resolved_conversation_id,
            "conversation_created": conversation_created,
            "session_log": session_log,
            "summary_segment": summary_segment,
            "resolution_summary": resolution_result["summary"],
            "stored_session_memory_items": stored_session_items,
            "promoted_facts": promoted_facts,
            "promoted_memories": promoted_memories,
            "counts": {
                "session_memory_items": len(stored_session_items),
                "promoted_facts": len(promoted_facts),
                "promoted_memories": len(promoted_memories),
            },
        }

    def _get_conversation_or_raise(self, conversation_id: str) -> dict:
        rows = self.supabase.table("conversations").select("*").eq("id", conversation_id).limit(1).execute().data or []
        if not rows:
            raise ValueError(f"Conversation not found: {conversation_id}")
        return rows[0]

    def _create_conversation(self, *, session_name, session_type, source, metadata):
        result = self.supabase.table("conversations").insert({
            "session_name": session_name,
            "session_type": session_type,
            "source": source,
            "metadata": metadata,
        }).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create conversation.")
        return rows[0]

    def _create_session_log(self, **payload):
        result = self.supabase.table("session_logs").insert(payload).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create session log.")
        return rows[0]

    def _create_summary_segment(self, *, conversation_id, session_type, closure_command, session_summary, session_memory_items, metadata):
        next_segment_index = self._get_next_segment_index(conversation_id)
        summary = session_summary or self._build_segment_summary(session_type, closure_command, session_memory_items)
        result = self.supabase.table("conversation_segments").insert({
            "conversation_id": conversation_id,
            "segment_index": next_segment_index,
            "topic": f"{session_type}_session",
            "summary": summary,
            "raw_user_text": None,
            "raw_assistant_text": None,
            "metadata": metadata,
        }).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create summary segment.")
        return rows[0]

    def _get_next_segment_index(self, conversation_id):
        rows = self.supabase.table("conversation_segments").select("segment_index").eq("conversation_id", conversation_id).order("segment_index", desc=True).limit(1).execute().data or []
        return int(rows[0]["segment_index"]) + 1 if rows else 1

    def _create_session_memory_item(self, **payload):
        result = self.supabase.table("session_memory_items").insert(payload).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create session_memory_item.")
        return rows[0]

    def _update_session_memory_item_promoted_memory_id(self, *, session_memory_item_id, memory_id):
        self.supabase.table("session_memory_items").update({"promoted_to_memory_id": memory_id}).eq("id", session_memory_item_id).execute()

    def _create_fact_from_session_item(self, *, conversation_id, segment_id, item):
        metadata = item.get("metadata") or {}
        result = self.supabase.table("memory_facts").insert({
            "conversation_id": conversation_id,
            "segment_id": segment_id,
            "fact_text": item["content"],
            "fact_type": self._map_memory_category_to_fact_type(item["memory_category"]),
            "confidence": metadata.get("confidence"),
            "subject": metadata.get("subject"),
            "predicate": metadata.get("predicate"),
            "object": metadata.get("object"),
            "metadata": metadata,
            "importance": metadata.get("importance"),
        }).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create memory_fact.")
        return rows[0]

    def _create_memory_from_session_item(self, *, conversation_id, segment_id, fact_id, item):
        result = self.supabase.table("memories").insert({
            "conversation_id": conversation_id,
            "segment_id": segment_id,
            "fact_id": fact_id,
            "memory_kind": MEMORY_CATEGORY_TO_MEMORY_KIND.get(item["memory_category"], "note"),
            "content": item["content"],
            "summary": item.get("summary"),
            "status": "active",
            "metadata": item.get("metadata") or {},
        }).execute()
        rows = result.data or []
        if not rows:
            raise ValueError("Failed to create memory.")
        return rows[0]

    def _link_entities_to_segment(self, segment_id, entity_ids):
        for entity_id in entity_ids:
            try:
                self.supabase.table("segment_entities").insert({"segment_id": segment_id, "entity_id": entity_id, "role": "session_context"}).execute()
            except Exception:
                continue

    def _link_entities_to_fact(self, fact_id, entity_ids):
        for entity_id in entity_ids:
            try:
                self.supabase.table("memory_fact_entities").insert({"fact_id": fact_id, "entity_id": entity_id, "role": "fact_reference"}).execute()
            except Exception:
                continue

    def _link_entities_to_memory(self, memory_id, entity_ids):
        for entity_id in entity_ids:
            try:
                self.supabase.table("memory_entities").insert({"memory_id": memory_id, "entity_id": entity_id, "role": "memory_reference"}).execute()
            except Exception:
                continue

    def _build_resolution_map(self, resolution_result):
        mapping = {}
        for item in resolution_result.get("results", []):
            normalized_reference = str(item.get("normalized_reference") or "").strip().lower()
            if normalized_reference:
                mapping[normalized_reference] = item
        return mapping

    def _resolve_item_entity_ids(self, item, resolution_map):
        combined = " ".join(part for part in [item.get("summary"), item["content"]] if part)
        references = self.entity_resolution_service.extract_references_from_session_memory_items([{
            "memory_category": item["memory_category"],
            "content": combined,
            "summary": None,
        }])
        out, seen = [], set()
        for ref in references:
            norm = self.entity_resolution_service._normalize_reference(ref.get("raw_reference"))
            resolved = resolution_map.get(norm)
            if resolved and resolved.get("status") == "resolved":
                entity_id = resolved.get("chosen_entity_id")
                if entity_id and entity_id not in seen:
                    seen.add(entity_id)
                    out.append(entity_id)
        return out

    def _collect_resolved_entity_ids_from_items(self, items, resolution_map):
        out, seen = [], set()
        for item in items:
            for entity_id in self._resolve_item_entity_ids(item, resolution_map):
                if entity_id not in seen:
                    seen.add(entity_id)
                    out.append(entity_id)
        return out

    def _prepare_session_memory_items(self, session_memory_items):
        prepared = []
        for item in session_memory_items:
            category = str(item.get("memory_category") or "").strip().lower()
            if category not in ALLOWED_MEMORY_CATEGORIES:
                raise ValueError(f"Invalid memory_category '{category}'.")
            content = str(item.get("content") or "").strip()
            if not content:
                raise ValueError("content is required for all session memory items.")
            prepared.append({
                "memory_category": category,
                "content": content,
                "summary": str(item.get("summary") or "").strip() or None,
                "metadata": item.get("metadata") or {},
            })
        return prepared

    def _should_promote_to_fact(self, category):
        return category in {"fact", "preference", "unresolved_follow_up", "entity_linked_observation"}

    def _should_promote_to_memory(self, category):
        return category in ALLOWED_MEMORY_CATEGORIES

    def _map_memory_category_to_fact_type(self, category):
        return {
            "fact": "fact",
            "preference": "preference",
            "idea": "fact",
            "unresolved_follow_up": "possibility",
            "inbox_candidate": "plan",
            "session_summary": "status",
            "entity_linked_observation": "relationship",
        }.get(category, "fact")

    def _build_segment_summary(self, session_type, closure_command, session_memory_items):
        counts = {}
        for item in session_memory_items:
            counts[item["memory_category"]] = counts.get(item["memory_category"], 0) + 1
        bits = ", ".join(f"{count} {category}" for category, count in sorted(counts.items()))
        return f"Session type: {session_type} | Closure: {closure_command} | Items: {bits}"
