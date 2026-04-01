from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


DEFAULT_RESOLUTION_THRESHOLD = 7.0
DEFAULT_AMBIGUITY_MARGIN = 1.5
DEFAULT_MAX_CANDIDATES_PER_REFERENCE = 5


@dataclass
class CandidateEntity:
    entity_id: str
    entity_type: str
    canonical_name: str
    display_name: str | None
    score: float
    reasons: list[str]
    alias_text: str | None = None


@dataclass
class ResolutionDecision:
    raw_reference: str
    normalized_reference: str
    requested_entity_type: str | None
    status: str
    confidence: float
    chosen_entity_id: str | None
    chosen_display_name: str | None
    chosen_entity_type: str | None
    candidates: list[dict[str, Any]]
    notes: list[str]


class EntityResolutionService:
    """Deterministic entity resolution against canonical names and aliases."""

    def __init__(
        self,
        supabase: Any,
        resolution_threshold: float = DEFAULT_RESOLUTION_THRESHOLD,
        ambiguity_margin: float = DEFAULT_AMBIGUITY_MARGIN,
        max_candidates_per_reference: int = DEFAULT_MAX_CANDIDATES_PER_REFERENCE,
    ) -> None:
        self.supabase = supabase
        self.resolution_threshold = resolution_threshold
        self.ambiguity_margin = ambiguity_margin
        self.max_candidates_per_reference = max_candidates_per_reference

    def bulk_resolve(
        self,
        references: list[dict[str, Any]],
        session_log_id: str | None = None,
        source_kind: str = "unknown",
        source_id: str | None = None,
        loaded_entities: list[dict[str, Any]] | None = None,
        linked_entity_ids: list[str] | None = None,
        write_logs: bool = True,
    ) -> dict[str, Any]:
        loaded_entities = loaded_entities or []
        linked_entity_ids = linked_entity_ids or []
        decisions = []
        for ref in self._prepare_references(references):
            decision = self._resolve_single_reference(
                raw_reference=ref["raw_reference"],
                requested_entity_type=ref.get("entity_type"),
                context_hint=ref.get("context_hint"),
                source_fragment=ref.get("source_fragment"),
                loaded_entities=loaded_entities,
                linked_entity_ids=linked_entity_ids,
            )
            decisions.append(decision)

        if write_logs:
            self._write_resolution_logs(decisions, session_log_id, source_kind, source_id)

        return {
            "results": [self._decision_to_dict(d) for d in decisions],
            "summary": {
                "total": len(decisions),
                "resolved": sum(1 for d in decisions if d.status == "resolved"),
                "ambiguous": sum(1 for d in decisions if d.status == "ambiguous"),
                "unresolved": sum(1 for d in decisions if d.status == "unresolved"),
            },
        }

    def resolve_for_session_memory_items(self, session_memory_items: list[dict[str, Any]], **kwargs) -> dict[str, Any]:
        references = self.extract_references_from_session_memory_items(session_memory_items)
        return self.bulk_resolve(references=references, source_kind="session_memory_item", **kwargs)

    def extract_references_from_session_memory_items(self, session_memory_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        references = []
        for item in session_memory_items:
            text = " ".join(part for part in [str(item.get("summary") or "").strip(), str(item.get("content") or "").strip()] if part)
            if not text:
                continue
            inferred_type = self._infer_entity_type_from_text(text)
            for candidate in self._extract_named_candidates(text):
                references.append({
                    "raw_reference": candidate,
                    "entity_type": inferred_type,
                    "context_hint": item.get("memory_category"),
                    "source_fragment": text,
                })
        return self._dedupe_reference_dicts(references)

    def _resolve_single_reference(
        self,
        raw_reference: str,
        requested_entity_type: str | None,
        context_hint: str | None,
        source_fragment: str | None,
        loaded_entities: list[dict[str, Any]],
        linked_entity_ids: list[str],
    ) -> ResolutionDecision:
        normalized_reference = self._normalize_reference(raw_reference)
        requested_entity_type = self._normalize_entity_type(requested_entity_type)
        if not normalized_reference:
            return ResolutionDecision(raw_reference, "", requested_entity_type, "unresolved", 0.0, None, None, None, [], ["Empty normalized reference."])

        merged_candidates = self._merge_candidate_sources(
            self._fetch_direct_candidates(normalized_reference, requested_entity_type),
            self._fetch_alias_candidates(normalized_reference, requested_entity_type),
        )
        scored_candidates = self._score_candidates(
            normalized_reference, requested_entity_type, context_hint, source_fragment,
            loaded_entities, linked_entity_ids, merged_candidates
        )
        scored_candidates = sorted(scored_candidates, key=lambda c: (-c.score, c.canonical_name.lower(), c.entity_id))[: self.max_candidates_per_reference]
        if not scored_candidates:
            return ResolutionDecision(raw_reference, normalized_reference, requested_entity_type, "unresolved", 0.0, None, None, None, [], ["No canonical or alias candidates found."])

        top = scored_candidates[0]
        second = scored_candidates[1] if len(scored_candidates) > 1 else None
        confidence = self._score_to_confidence(top.score)

        if top.score < self.resolution_threshold:
            return ResolutionDecision(raw_reference, normalized_reference, requested_entity_type, "unresolved", confidence, None, None, None, [self._candidate_to_dict(c) for c in scored_candidates], ["Best candidate did not reach resolution threshold."])

        if second and (top.score - second.score) < self.ambiguity_margin:
            return ResolutionDecision(raw_reference, normalized_reference, requested_entity_type, "ambiguous", confidence, None, None, None, [self._candidate_to_dict(c) for c in scored_candidates], ["Top candidates are too close to resolve safely."])

        chosen_display_name = top.display_name or top.canonical_name
        return ResolutionDecision(
            raw_reference, normalized_reference, requested_entity_type, "resolved",
            confidence, top.entity_id, chosen_display_name, top.entity_type,
            [self._candidate_to_dict(c) for c in scored_candidates],
            ["Resolved deterministically."],
        )

    def _fetch_direct_candidates(self, normalized_reference: str, requested_entity_type: str | None) -> list[dict[str, Any]]:
        query = self.supabase.table("entities").select("id, entity_type, canonical_name, display_name, status, metadata").eq("status", "active").ilike("canonical_name", normalized_reference)
        if requested_entity_type:
            query = query.eq("entity_type", requested_entity_type)
        return query.execute().data or []

    def _fetch_alias_candidates(self, normalized_reference: str, requested_entity_type: str | None) -> list[dict[str, Any]]:
        query = self.supabase.table("entity_aliases").select("id, alias_text, alias_type, context_label, metadata, entities!inner(id, entity_type, canonical_name, display_name, status, metadata)").ilike("alias_text", normalized_reference)
        if requested_entity_type:
            query = query.eq("entities.entity_type", requested_entity_type)
        return query.execute().data or []

    def _merge_candidate_sources(self, direct_candidates: list[dict[str, Any]], alias_candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        merged = {}
        for row in direct_candidates:
            entity_id = str(row["id"])
            merged[entity_id] = {
                "entity_id": entity_id,
                "entity_type": row.get("entity_type"),
                "canonical_name": row.get("canonical_name"),
                "display_name": row.get("display_name"),
                "status": row.get("status"),
                "metadata": row.get("metadata") or {},
                "matched_via": ["canonical"],
                "alias_matches": [],
            }
        for alias_row in alias_candidates:
            entity_row = alias_row.get("entities") or {}
            entity_id = str(entity_row.get("id") or "")
            if not entity_id:
                continue
            existing = merged.get(entity_id)
            alias_details = {
                "alias_text": alias_row.get("alias_text"),
                "alias_type": alias_row.get("alias_type"),
                "context_label": alias_row.get("context_label"),
            }
            if existing:
                if "alias" not in existing["matched_via"]:
                    existing["matched_via"].append("alias")
                existing["alias_matches"].append(alias_details)
            else:
                merged[entity_id] = {
                    "entity_id": entity_id,
                    "entity_type": entity_row.get("entity_type"),
                    "canonical_name": entity_row.get("canonical_name"),
                    "display_name": entity_row.get("display_name"),
                    "status": entity_row.get("status"),
                    "metadata": entity_row.get("metadata") or {},
                    "matched_via": ["alias"],
                    "alias_matches": [alias_details],
                }
        return list(merged.values())

    def _score_candidates(self, normalized_reference, requested_entity_type, context_hint, source_fragment, loaded_entities, linked_entity_ids, candidate_rows):
        scored = []
        loaded_entity_ids = {str(item.get("id")) for item in loaded_entities if item.get("id")}
        linked_set = set(str(v) for v in linked_entity_ids)
        for row in candidate_rows:
            reasons = []
            score = 0.0
            entity_id = str(row["entity_id"])
            entity_type = str(row.get("entity_type") or "")
            canonical_name = str(row.get("canonical_name") or "")
            display_name = row.get("display_name")
            alias_matches = row.get("alias_matches") or []

            if self._normalize_reference(canonical_name) == normalized_reference:
                score += 6.0
                reasons.append("Exact canonical match (+6.0)")
            for alias_match in alias_matches:
                if self._normalize_reference(alias_match.get("alias_text")) == normalized_reference:
                    score += 5.0
                    reasons.append("Exact alias match (+5.0)")
            if requested_entity_type and entity_type == requested_entity_type:
                score += 1.0
                reasons.append("Requested entity type matched (+1.0)")
            if entity_id in loaded_entity_ids:
                score += 1.5
                reasons.append("Loaded context boost (+1.5)")
            if entity_id in linked_set:
                score += 1.0
                reasons.append("Linked draft boost (+1.0)")
            if "canonical" in row.get("matched_via", []) and "alias" in row.get("matched_via", []):
                score += 0.5
                reasons.append("Matched via canonical and alias (+0.5)")
            text_boost = self._text_context_boost(context_hint, source_fragment, row)
            if text_boost:
                score += text_boost
                reasons.append(f"Context text boost (+{text_boost:.1f})")
            scored.append(CandidateEntity(entity_id, entity_type, canonical_name, display_name, score, reasons, alias_matches[0].get("alias_text") if alias_matches else None))
        return scored

    def _text_context_boost(self, context_hint, source_fragment, row):
        haystack = " ".join([str(context_hint or "").lower(), str(source_fragment or "").lower()]).strip()
        if not haystack:
            return 0.0
        boost = 0.0
        canonical_name = str(row.get("canonical_name") or "").lower()
        display_name = str(row.get("display_name") or "").lower()
        metadata = row.get("metadata") or {}
        if canonical_name and canonical_name in haystack:
            boost += 0.5
        if display_name and display_name != canonical_name and display_name in haystack:
            boost += 0.3
        for tag in metadata.get("tags", []) if isinstance(metadata.get("tags"), list) else []:
            if str(tag).strip().lower() in haystack:
                boost += 0.2
        return min(boost, 1.0)

    def _write_resolution_logs(self, decisions, session_log_id, source_kind, source_id):
        rows = []
        for decision in decisions:
            rows.append({
                "session_log_id": session_log_id,
                "source_kind": source_kind,
                "source_id": source_id,
                "raw_reference": decision.raw_reference,
                "normalized_reference": decision.normalized_reference,
                "candidate_entities": decision.candidates,
                "chosen_entity_id": decision.chosen_entity_id,
                "resolution_status": decision.status,
                "confidence": decision.confidence,
                "metadata": {"requested_entity_type": decision.requested_entity_type, "notes": decision.notes},
            })
        if rows:
            self.supabase.table("entity_resolution_logs").insert(rows).execute()

    def _decision_to_dict(self, decision):
        return {
            "raw_reference": decision.raw_reference,
            "normalized_reference": decision.normalized_reference,
            "requested_entity_type": decision.requested_entity_type,
            "status": decision.status,
            "confidence": decision.confidence,
            "chosen_entity_id": decision.chosen_entity_id,
            "chosen_display_name": decision.chosen_display_name,
            "chosen_entity_type": decision.chosen_entity_type,
            "candidates": decision.candidates,
            "notes": decision.notes,
        }

    def _candidate_to_dict(self, candidate):
        return {
            "entity_id": candidate.entity_id,
            "entity_type": candidate.entity_type,
            "canonical_name": candidate.canonical_name,
            "display_name": candidate.display_name,
            "score": round(candidate.score, 2),
            "confidence": self._score_to_confidence(candidate.score),
            "reasons": candidate.reasons,
            "alias_text": candidate.alias_text,
        }

    def _prepare_references(self, references):
        prepared = []
        for ref in references:
            raw_reference = str(ref.get("raw_reference") or "").strip()
            if raw_reference:
                prepared.append({
                    "raw_reference": raw_reference,
                    "entity_type": self._normalize_entity_type(ref.get("entity_type")),
                    "context_hint": str(ref.get("context_hint") or "").strip() or None,
                    "source_fragment": str(ref.get("source_fragment") or "").strip() or None,
                })
        return self._dedupe_reference_dicts(prepared)

    def _normalize_reference(self, value):
        text = str(value or "").strip()
        text = re.sub(r"\s+", " ", text)
        text = text.strip(" \t\r\n.,;:!?()[]{}\"'")
        return text.lower()

    def _normalize_entity_type(self, value):
        if value is None:
            return None
        value = str(value).strip().lower()
        return "organisation" if value == "organization" else value or None

    def _score_to_confidence(self, score):
        if score <= 0:
            return 0.0
        if score >= 10:
            return 0.99
        return round(min(score / 10.0, 0.99), 2)

    def _dedupe_reference_dicts(self, references):
        seen, out = set(), []
        for ref in references:
            key = (self._normalize_reference(ref.get("raw_reference")), self._normalize_entity_type(ref.get("entity_type")))
            if key[0] and key not in seen:
                seen.add(key)
                out.append(ref)
        return out

    def _infer_entity_type_from_text(self, text):
        lowered = text.lower()
        if any(word in lowered for word in ["project", "backend", "frontend", "app", "system", "build", "phase"]):
            return "project"
        if any(word in lowered for word in ["london", "surrey", "bookham", "windsor", "home", "office", "venue"]):
            return "place"
        if any(word in lowered for word in ["company", "organisation", "organization", "team", "studio"]):
            return "organisation"
        return "person"

    def _extract_named_candidates(self, text):
        excluded = {"The", "This", "That", "We", "You", "He", "She", "They", "It", "Today", "Tomorrow", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
        matches = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", text)
        out, seen = [], set()
        for match in matches:
            if match in excluded:
                continue
            norm = self._normalize_reference(match)
            if norm and norm not in seen:
                seen.add(norm)
                out.append(match)
        return out
