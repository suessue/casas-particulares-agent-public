"""Firma de aprobación en memoria: cambia si cambia cualquier dato del caso."""
from __future__ import annotations

import hashlib
import json

from .schemas import CaseContext, Inputs, RuleFact


def approval_signature(ctx: CaseContext, inputs: Inputs, facts: list[RuleFact]) -> str:
    payload = {
        "ctx": ctx.model_dump(mode="json"),
        "inputs": inputs.model_dump(mode="json"),
        "facts": sorted(
            (f.concept.value, str(f.value), f.effective_from, f.effective_to or "", f.source_url) for f in facts
        ),
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def approval_is_valid(stored: str | None, ctx: CaseContext, inputs: Inputs, facts: list[RuleFact]) -> bool:
    return stored is not None and stored == approval_signature(ctx, inputs, facts)
