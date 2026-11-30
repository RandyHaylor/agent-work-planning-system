# Spec: assurance cases (GSN) attached to nodes

> **PARTLY REPLACED (2026-11-29, build log #123+) by `05-spec-gsn-node-tree.md`.** The node tree is now the case. Replaced: the per-node case (one case per node, table `assurance_cases`, `planning case ...`, the `/nodes/{id}/case...` routes, `commands/case_commands.py` and `case_editing.py`, `CanEditCase`, `CitationListedCaseStore`, `case_citations` keyed by case), and review on every edit. Still current: the standalone core `assurance_case/`, the vocabulary and attribution, the inline reference format and `QuoteReferenceProvider`, the citation list idea (now per project element, table `element_citations`), the evidence scope and the reviewer's GSN type judgment.

Build log #106-#115, references #116-#119. Replaces the claim-tag gate (`citation_enforcement/claim_policy.py`).

## Our model: GSN

We model planning arguments on **Goal Structuring Notation**, as defined by the **GSN Community Standard Version 3**, maintained by the Safety-Critical Systems Club (SCSC) Assurance Case Working Group (ACWG) [GSN_SWG], published free at <https://scsc.uk/gsn> under CC BY 4.0. Source text kept in the repo: `planning/source-material/GSN-v2-to-v3-changes-SCSC-ACWG-2021.txt`.

User 2026-11-29: "let's model after that including their vocabulary and officially say that we're using it as our model in our own docs and code as well as agent prompting and user guidance".

### Vocabulary we use (GSN terms; glosses marked)

| GSN term | What it is here | Plain-English gloss (ours, not GSN's) |
|---|---|---|
| Goal | a claim | "something we say is true" |
| Strategy | how a goal is broken into sub-goals | "the way we argue it" |
| Solution | a reference to an evidence item | "the proof": here a quote of the user or a document |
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
    types.py                         ElementType, RelationshipType, Element, Relationship, Reference, Selector
    case.py                          AssuranceCase: elements, relationships, supported_by(), in_context_of(),
                                     challenges_to(), support_subtree()
  well_formedness/ (nested)          GSN structural rules only (no verification)
    connection_rules.py              which element types each relationship may join (table)
    structure_checks.py              unique identifiers, known endpoints, no cycles, a Solution has at least
                                     one reference, no reference twice, undeveloped only on Goal/Strategy
  references/     (nested)           reading references through the host's provider
    provider.py                      ReferenceProvider port; LocatorOnly (default: a reference reads as its locator)
    resolved.py                      ResolvedReference (reference, label, text, current); resolve_references()
  document/       (nested)           the stored form
    case.schema.json                 JSON Schema (draft 2020-12) of one case document
    document_codec.py                AssuranceCase <-> dict, schema-validated both ways; reference <-> dict
  editing.py                         CaseEditor: one edit -> a new, checked AssuranceCase
  store.py                           CaseStore port, InMemoryCaseStore
  service.py                         AssuranceCases facade: open/get/edit by subject over a CaseStore, with an
                                     optional injected ReferenceProvider; references_of(element)
  errors.py                          CaseError > IllFormedCase, UnknownElement, CaseNotFound

planning_system/server/domain/case_verification/   VERIFICATION WRAPPER (imports assurance_case, references,
                                                   content_review; never imported by assurance_case)
  __init__.py                        public: CaseVerification (ABC), CaseVerificationService, ElementStatus
  interface.py
  evidence_scope.py                  which references an element is checked against
  element_fingerprint.py             what a verdict was given for (type, statement, evidence)
  element_packet_builder.py          review packet for one element (statement, GSN type, neighbours, quotes read
                                     through the quote provider)
  case_verification.py               sync after every edit: open / supersede element reviews in the ledger
  wiring.py                          builds the review ledger and verification together (the ledger takes the
                                     element packet builder and the cases' citations; verification takes the ledger);
                                     opens the cases with the quote provider injected

planning_system/server/domain/case_quotes/   OUR QUOTES IN CASES (imports assurance_case, references, content_review)
  quote_locator.py                   a library citation <-> the inline reference JSON; parse what callers write
  quote_provider.py                  QuoteReferenceProvider: the reference library as the core's ReferenceProvider
  citation_list.py                   the citation list derived from the inline references: ElementCitation,
                                     CaseCitationStoragePort, CitationListedCaseStore (a CaseStore decorator whose
                                     save also rewrites the case's rows)

planning_system/server/... INTEGRATION
  storage/postgres_case_store.py     CaseStore over table assurance_cases (jsonb document)
  storage/postgres_case_citation_store.py   the citation list over table case_citations
  commands/case_commands.py          GetNodeCase, AddCaseElement, UpdateCaseElement, RemoveCaseElement,
                                     LinkCaseElements, UnlinkCaseElements
  commands/case_editing.py           shared steps: load/open the node's case, check references, save, sync,
                                     read back with quotes loaded
  api_client, cli                    `planning case show|add|update|remove|link|unlink`
local_client/review_mode/element_type_check.py   reviewer: GSN type turn after the statement turns
```

## Public interfaces (core)

```python
class AssuranceCases:                      # facade
    def __init__(self, store: CaseStore, references: ReferenceProvider | None = None)
    def references_of(self, element: Element) -> tuple[ResolvedReference, ...]   # via the provider
    def for_subject(self, subject: str) -> AssuranceCase | None
    def open(self, subject: str) -> AssuranceCase           # existing or new empty case
    def edit(self, subject: str, change: Callable[[CaseEditor], CaseEditor]) -> AssuranceCase

class CaseEditor:                          # immutable builder over one case; every method returns a new editor
    add_element(identifier, element_type, statement, references=())
    update_element(identifier, statement=None, references=None)   # references, when given, replace the list
    remove_element(identifier)             # also removes its relationships
    link(relationship_type, source, target) # SupportedBy | InContextOf | Challenges
    unlink(relationship_type, source, target)
    set_undeveloped(identifier, flag) / set_defeated(identifier, flag)
    case() -> AssuranceCase                # well-formedness checked; IllFormedCase otherwise

class CaseStore(ABC):  get(case_id) / find_by_subject(subject) / save(case)

class ReferenceProvider(ABC):              # injected by the host; the core never resolves a reference itself
    def resolve(self, reference: Reference) -> str        # the text it points at
    def is_current(self, reference: Reference) -> bool    # False when the host knows it was replaced
    def describe(self, reference: Reference) -> str       # a short label
```

A case's `subject` is an opaque string (here `node:<id>`).

## References (build log #116-#118)

User 2026-11-29: "it seems critical that you would be able to add quotes. Perhaps we need a generic reference injection system to bridge the gap??"; approved: "every GSN element in the core can carry references ... and the host injects a ReferenceProvider (resolve text, is it current, short label). Our quote system becomes one provider; verification stays in the outer wrapper."; "Yes build it. Quotes are a standard json string format inline. When we read through our wrapper quotes are loaded".

- Every element has a `references` list; a Solution needs at least one (GSN: a Solution is a reference to an evidence item). The case never stores copied quote text.
- The one inline JSON form is a W3C Web Annotation SpecificResource (https://www.w3.org/TR/annotation-model/#specific-resources): `{"source": "<IRI>", "selector": {"type": "...", "value": "...", "conformsTo": "..."}}`, selector optional and value-based (FragmentSelector, CssSelector, XPathSelector). Defined in `case.schema.json` (`$defs/reference`). The core treats the source as opaque.
- Ours: `{"source": "urn:planning:reference:<reference id>", "selector": {"type": "FragmentSelector", "conformsTo": "http://tools.ietf.org/rfc/rfc5147", "value": "line=<start-1>,<end>"}}` (RFC 5147 line positions count from 0, so `[id:3-5]` is `line=2,5`). Callers may write the shorthand `[id:start-end]`; the server stores the JSON.
- Write check (as for content): each reference must be ours, exist, be current and be in range. A case statement holds no citations: quotes go in references.
- Reading a case (GET /nodes/{id}/case, `planning case show`) returns each element's references as `{reference, label, current, quote}`, read through `QuoteReferenceProvider`.
- Verification reads evidence from the elements' references (own + Solutions under it via SupportedBy).

## Citation list (build log #120)

User 2026-11-29: "Citations can be in a side table why would you remove that?"; "Quotes can be in the assurance inline, doesn't mean we can't still have the list".

- The inline references in the case JSON stay the source; the core is unchanged and knows nothing of the list.
- Table `case_citations`: one row per (case_id, element_id, reference_id, start_line, end_line), all five the primary key. `case_id` is a foreign key to `assurance_cases.id` (on delete cascade), `reference_id` a foreign key to `references.id`, so the database refuses a citation of a reference that does not exist. Index `ix_case_citations_reference_id`. The case's subject is read by joining `assurance_cases`.
- Derived from the inline references (`element_citations(case)`) and rewritten by `CitationListedCaseStore.save` right after the case document, in the same transaction, so the two never disagree.
- Used for "which elements cite reference X": the supersede flow (`reverify_citing`: the cases the list names, then each element whose evidence scope holds X) and the project's case citations (`project_citations`: the all-quotes check and the quote-check packet).

## Verification wrapper

User: "does this sentence make a claim not fully supported by an included user or document reference"; "Agents self classifying defeats the purpose."

- After every edit, `CaseVerification.sync(project_id, node_id, case)` fingerprints each element (type, statement, evidence in scope). An element whose latest review has another fingerprint gets its old reviews superseded and a new `case_element` review opened in the ledger; removed elements' reviews are superseded.
- Evidence in scope of element E: E's own references and the references of every Solution reached from E through SupportedBy (not through defeated elements).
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

- core: `tests/planning_system/assurance_case/test_assurance_case_contract.py` [InMemoryCaseStore] (kept under `tests/planning_system/` so the standard test command runs it; it imports only `assurance_case`): build a goal/strategy/solution case; refused connections (Solution SupportedBy Goal, Context SupportedBy anything, InContextOf to a Goal); cycle refused; duplicate / missing identifier refused; a Solution needs a reference, any element may carry them, a reference listed twice is refused; reference JSON round trip, malformed reference refused; references read through an injected provider and as raw locators without one; undeveloped only on Goal/Strategy; Challenge from Goal/Solution only; document round trip validates against the schema; a document that breaks the schema is refused.
- storage: `tests/planning_system/storage/test_case_store_contract.py` [InMemory, Postgres]; `test_case_citation_list_contract.py` [InMemory, Postgres]: the list matches the inline references after add, link, update, unlink and remove; lookups by reference and subject; Postgres refuses a citation of a missing reference.
- case_verification: the supersede lookup goes through the citation list.
- verification: `tests/planning_system/case_verification/test_case_verification_contract.py`: element reviews opened on add, re-opened on statement/evidence change, superseded on remove; evidence scope is the element's own references plus Solutions reached by SupportedBy; packet carries type, statement, neighbours and resolved quotes; the core reads the quotes through our provider.
- quotes: `tests/planning_system/case_quotes/test_case_quotes_contract.py`: citation <-> inline JSON, JSON or shorthand accepted, anything else refused, provider loads the quote and knows a missing one is not current.
- end to end: `tests/planning_system/end_to_end/test_assurance_case_in_process.py`: planner builds a case; a failed element blocks a new node; fixing it unblocks; worker can't edit the case; uncited content passes the write and is judged by the reviewer; `case show` returns the inline reference with its quote loaded; a reference that is not ours, out of range, a Solution with none, or a citation in a statement is refused.
- client: `tests/planning_system/local_client/test_element_type_check.py`.
- import contracts: core imports nothing from planning_system; core never imports case_verification.
