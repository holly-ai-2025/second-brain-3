from __future__ import annotations

from supabase import create_client

from app.core.config import settings
from app.services.schema_registry_service import SchemaRegistryService
from app.services.entity_resolution_service import EntityResolutionService
from app.services.snapshot_service import SnapshotService
from app.services.session_memory_service import SessionMemoryService
from app.services.batch_execution_service import BatchExecutionService
from app.services.vector_search_service import VectorSearchService

supabase = create_client(settings.supabase_url, settings.supabase_service_role_key)

schema_registry_service = SchemaRegistryService(supabase=supabase)
entity_resolution_service = EntityResolutionService(supabase=supabase)
snapshot_service = SnapshotService(supabase=supabase, registry_service=schema_registry_service)
session_memory_service = SessionMemoryService(
    supabase=supabase,
    entity_resolution_service=entity_resolution_service,
)
batch_execution_service = BatchExecutionService(
    supabase=supabase,
    schema_registry_service=schema_registry_service,
)
vector_search_service = VectorSearchService(
    supabase=supabase,
    vector_dimension=settings.vector_dimension,
)


def get_supabase():
    return supabase


def get_schema_registry_service():
    return schema_registry_service


def get_entity_resolution_service():
    return entity_resolution_service


def get_snapshot_service():
    return snapshot_service


def get_session_memory_service():
    return session_memory_service


def get_batch_execution_service():
    return batch_execution_service


def get_vector_search_service():
    return vector_search_service
