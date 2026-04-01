"""
Compatibility shim.

The legacy backend used context_builder.py directly. The new architecture moves
retrieval and context assembly into app.services.snapshot_service and
app.services.vector_search_service.

This shim exists so future chats and older references do not break immediately.
"""

from typing import Any, Dict

from app.core.container import get_snapshot_service


def build_context_pack(conversation_id: str, supabase: Any) -> Dict[str, Any]:
    """Compatibility wrapper that returns a minimal conversation pack."""
    # We intentionally ignore the passed supabase client and use the configured app
    # container to keep one source of truth for service wiring.
    snapshot_service = get_snapshot_service()
    return snapshot_service.load_collection_pack(
        collection_name="conversations",
        gpt_type="action_gpt",
        limit_override=1,
        metadata={"conversation_id": conversation_id, "compatibility_shim": True},
    )


def select_relevant_context(context_pack: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Legacy compatibility placeholder for deterministic callers."""
    return {
        "context_pack": context_pack,
        "user_message": user_message,
        "selected": context_pack,
    }


def search_global_memory(user_message: str) -> Dict[str, Any]:
    """Legacy compatibility placeholder."""
    return {
        "query": user_message,
        "matches": [],
    }


def format_context_for_prompt(context_pack: Dict[str, Any]) -> str:
    return str(context_pack)


def format_global_context_for_prompt(context_pack: Dict[str, Any]) -> str:
    return str(context_pack)
