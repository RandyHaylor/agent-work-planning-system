# Spec: assurance cases (GSN) attached to nodes

Build log #106-#11x. Replaces the claim-tag gate (`citation_enforcement/claim_policy.py`).

## Our model: GSN

We model planning arguments on **Goal Structuring Notation**, as defined by the **GSN Community Standard Version 3**, maintained by the Safety-Critical Systems Club (SCSC) Assurance Case Working Group (ACWG) [GSN_SWG], published free at <https://scsc.uk/gsn> under CC BY 4.0. Source text kept in the repo: `planning/source-material/GSN-v2-to-v3-changes-SCSC-ACWG-2021.txt`.

User 2026-11-29: "let's model after that including their vocabulary and officially say that we're using it as our model in our own docs and code as well as agent prompting and user guidance".

### Vocabulary we use (GSN terms; glosses marked)

| GSN term | What it is here | Plain-English gloss (ours, not GSN's) |
|---|---|---|
| Goal | a claim | "something we say is true" |
| Strategy | how a goal is broken into sub-goals | "the way we argue it" |
| Solution | a reference to an evidence item | "the proof": here a citation of a user quote or document |
| Context | the setting a goal or strategy is stated in | |
| Assumption | something stated as true without argument | |
| Justification | why a goal or strategy is acceptable | |
| SupportedBy | inferential / evidential link | |
| InContextOf | contextual link | |
| undeveloped | a goal or strategy whose argument is not yet developed | "to do" |
| element identifier | mandatory per element (GSN v3: "Element Identifier – was optional, now mandatory") | |
| Challenge, Defeated | dialectic: "counter-argument and counter-evidence within the GSN structure" | |

Left out (logged, #108): Assurance Claim Points / confidence arguments, modular GSN (Module, Away Goal, Contract), patterns/templates, Choice. Nothing needs them yet.

## Three layers

User: "we want the assurance cases system that attaches to nodes to be completely modular so it is a standalone tool ... the tool should be independent of the fact that it's implemented with ai here"; "I don't wanna fake functionality for verification inside that tool; verification would happen by referencing that tool from outside"; "The verification is a wrapper layer around [the tool]."

```
assurance_case/                      CORE (top-level package; imports nothing from planning_system)
  __init__.py                        public: AssuranceCases, AssuranceCase, Element, Relationship, ElementType,
                                     RelationshipType, CaseStore, InMemoryCaseStore, errors
  model/          (nested)           immutable value types + graph queries
    types.py                         ElementType, RelationshipType, Element, Relationship
    case.py                          AssuranceCase: elements, relationships, supported_by(), in_context_of(),
                                     challenges_to(), support_subtree()
  well_formedness/ (nested)          GSN structural rules only (no verification)
    connection_rules.py              which element types each relationship may join (table)
    structure_checks.py              unique identifiers, known endpoints, no cycles, reference only on a
                                     Solution, undeveloped only on Goal/Strategy
  document/       (nested)           the stored form
    case.schema.json                 JSON Schema (draft 2020-12) of one case document
    document_codec.py                AssuranceCase <-> dict, schema-validated both ways
  editing.py                         CaseEditor: one edit -> a new, checked AssuranceCase
  store.py                           CaseStore port, InMemoryCaseStore
  service.py                         AssuranceCases facade: open/get/edit by subject over a CaseStore
  errors.py                          CaseError > IllFormedCase, UnknownElement, CaseNotFound

planning_system/server/domain/case_verification/   VERIFICATION WRAPPER (imports assurance_case, references,
                                                   content_review; never imported by assurance_case)
  __init__.py                        public: CaseVerification (ABC), CaseVerificationService, ElementStatus
  interface.py
  evidence_scope.py                  which citations an element is checked against
  element_fingerprint.py             what a verdict was given for (type, statement, evidence)
  element_packet_builder.py          review packet for one element (statement, GSN type, neighbours, quotes)
  case_verification.py               sync after every edit: open / supersede element reviews in the ledger
  wiring.py                          builds the review ledger and verification together (the ledger takes the
                                     element packet builder and the cases' citations; verification takes the ledger)

planning_system/server/... INTEGRATION
  storage/postgres_case_store.py     CaseStore over table assurance_cases (jsonb document)
  commands/case_commands.py          GetNodeCase, AddCaseElement, UpdateCaseElement, RemoveCaseElement,
                                     LinkCaseElements, UnlinkCaseElements
  commands/case_editing.py           shared steps: load/open the node's case, check citations, save, sync
  api_client, cli                    `planning case show|add|update|remove|link|unlink`
local_client/review_mode/element_type_check.py   reviewer: GSN type turn after the statement turns
```

## Public interfaces (core)

```python
class AssuranceCases:                      # facade
    def __init__(self, store: CaseStore)
    def for_subject(self, subject: str) -> AssuranceCase | None
    def open(self, subject: str) -> AssuranceCase           # existing or new empty case
    def edit(self, subject: str, change: Callable[[CaseEditor], CaseEditor]) -> AssuranceCase

class CaseEditor:                          # immutable builder over one case; every method returns a new editor
    add_element(identifier, element_type, statement, reference=None)
    update_element(identifier, statement=None, reference=None)
    remove_element(identifier)             # also removes its relationships
    link(relationship_type, source, target) # SupportedBy | InContextOf | Challenges
    unlink(relationship_type, source, target)
    set_undeveloped(identifier, flag) / set_defeated(identifier, flag)
    case() -> AssuranceCase                # well-formedness checked; IllFormedCase otherwise

class CaseStore(ABC):  get(case_id) / find_by_subject(subject) / save(case)
```

A Solution's `reference` is an opaque string the core never resolves. A case's `subject` is an opaque string (here `node:<id>`).

## Verification wrapper

User: "does this sentence make a claim not fully supported by an included user or document reference"; "Agents self classifying defeats the purpose."

- After every edit, `CaseVerification.sync(project_id, node_id, case)` fingerprints each element (type, statement, evidence in scope). An element whose latest review has another fingerprint gets its old reviews superseded and a new `case_element` review opened in the ledger; removed elements' reviews are superseded.
- Evidence in scope of element E: citations written in E's statement, E's own reference if it is a Solution, and the references (and statement citations) of every Solution reached from E through SupportedBy (not through defeated elements).
- The reviewer asks the per-sentence question of E's statement, then one GSN type question: is this the right element type (e.g. a design decision presented as Context; a Goal with no Solution under it presented as established). The writer proposes a type; the reviewer judges it.
- `case_element` reviews are a gating kind: a pending, taken or failed one blocks new nodes exactly like content reviews (#99).
- Undeveloped, defeated and challenged elements are verified like any other (no writer-set flag exempts anything).

## HTTPS routes

| Route | Command | Permission |
|---|---|---|
| GET /nodes/{id}/case | GetNodeCase | CanReadNode |
| POST /nodes/{id}/case/elements | AddCaseElement | CanEditCase (project planner or admin) |
| PATCH /nodes/{id}/case/elements/{element_id} | UpdateCaseElement | CanEditCase |
| DELETE /nodes/{id}/case/elements/{element_id} | RemoveCaseElement | CanEditCase |
| POST /nodes/{id}/case/links | LinkCaseElements | CanEditCase |
| POST /nodes/{id}/case/links/remove | UnlinkCaseElements | CanEditCase |

## Integration tests

- core: `tests/planning_system/assurance_case/test_assurance_case_contract.py` [InMemoryCaseStore] (kept under `tests/planning_system/` so the standard test command runs it; it imports only `assurance_case`): build a goal/strategy/solution case; refused connections (Solution SupportedBy Goal, Context SupportedBy anything, InContextOf to a Goal); cycle refused; duplicate / missing identifier refused; reference only on a Solution; undeveloped only on Goal/Strategy; Challenge from Goal/Solution only; document round trip validates against the schema; a document that breaks the schema is refused.
- storage: `tests/planning_system/storage/test_case_store_contract.py` [InMemory, Postgres].
- verification: `tests/planning_system/case_verification/test_case_verification_contract.py`: element reviews opened on add, re-opened on statement/evidence change, superseded on remove; evidence scope follows SupportedBy to Solutions; packet carries type, statement, neighbours and resolved quotes.
- end to end: `tests/planning_system/end_to_end/test_assurance_case_in_process.py`: planner builds a case; a failed element blocks a new node; fixing it unblocks; worker can't edit the case; uncited content passes the write and is judged by the reviewer.
- client: `tests/planning_system/local_client/test_element_type_check.py`.
- import contracts: core imports nothing from planning_system; core never imports case_verification.
