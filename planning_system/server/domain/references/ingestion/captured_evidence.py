"""captured_evidence: the rule a system-captured evidence item must meet before it is stored (build log #153): one of
the four captured origins, every metadata key of that origin and no other, and some text."""
from typing import Mapping

from planning_system.errors import Invalid

from ..types import CAPTURED_EVIDENCE_FIELDS


def check_captured_evidence(origin: str, text: str, metadata: Mapping[str, str]) -> None:
    """Raises Invalid naming what is wrong."""
    if origin not in CAPTURED_EVIDENCE_FIELDS:
        raise Invalid(f"{origin!r} is not a captured evidence origin ({', '.join(CAPTURED_EVIDENCE_FIELDS)})")
    wanted = set(CAPTURED_EVIDENCE_FIELDS[origin])
    missing, extra = wanted - set(metadata), set(metadata) - wanted
    if missing or extra:
        raise Invalid(f"{origin} metadata: missing {sorted(missing)}, extra {sorted(extra)}")
    if not text:
        raise Invalid("captured evidence has no text")
