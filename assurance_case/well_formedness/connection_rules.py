"""Which element types each GSN relationship may join (build log #108).
SupportedBy: Goal -> Goal / Strategy / Solution; Strategy -> Goal.
InContextOf: Goal or Strategy -> Context / Assumption / Justification.
Challenges (dialectic): from a Goal or Solution to any element ("goal-to-any element, solution-to-any element")."""
from __future__ import annotations

from ..model import ElementType as T
from ..model import RelationshipType as R

CONTEXTUAL = frozenset({T.CONTEXT, T.ASSUMPTION, T.JUSTIFICATION})
PERMITTED: dict[R, dict[T, frozenset]] = {
    R.SUPPORTED_BY: {T.GOAL: frozenset({T.GOAL, T.STRATEGY, T.SOLUTION}), T.STRATEGY: frozenset({T.GOAL})},
    R.IN_CONTEXT_OF: {T.GOAL: CONTEXTUAL, T.STRATEGY: CONTEXTUAL},
    R.CHALLENGES: {T.GOAL: frozenset(T), T.SOLUTION: frozenset(T)},
}
UNDEVELOPABLE = frozenset({T.GOAL, T.STRATEGY})


def permitted(kind: R, source: T, target: T) -> bool:
    return target in PERMITTED[kind].get(source, frozenset())
