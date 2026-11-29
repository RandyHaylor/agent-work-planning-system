"""well_formedness: GSN structural rules (permitted connections, identifiers, no cycles). Not verification."""
from .connection_rules import permitted
from .structure_checks import check_case

__all__ = ["check_case", "permitted"]
