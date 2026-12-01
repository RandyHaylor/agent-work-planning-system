"""FastAPI router for /reader/* and /references/* (commands.catalog.REFERENCE_ROUTES). Protocol only:
read the request, build a command, run it through the CommandRunner, return JSON."""
from __future__ import annotations

from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from planning_system.contract import Principal
from planning_system.server import commands as C
from . import response_shapes as shapes
from .capture_request_check import CapturedRequest
from .dependencies import command_runner, current_principal
from .json_encoding import to_json

router = APIRouter(tags=["reader", "references"])

Who = Depends(current_principal)
Runner = Depends(command_runner)


class LoadBody(BaseModel):
    url: Optional[str] = None
    file_name: Optional[str] = None
    file_base64: Optional[str] = None
    search_terms: Optional[str] = None
    strategy: Optional[str] = None
    line_start: Optional[int] = None
    line_count: Optional[int] = None


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="allow")      # fastReader search options pass through
    terms: str
    ids: list[str] = Field(default_factory=list)


class JsonBody(BaseModel):
    flags: list[str] = Field(default_factory=list)


class CiteBody(BaseModel):
    id: str
    start_line: int
    end_line: int


class RenderBody(BaseModel):
    citation: str


class UserExchangeBody(BaseModel):
    session_id: str
    user_message: str
    pre_text: str
    captured_at: str


class CapturedEvidenceBody(BaseModel):
    origin: str
    text: str
    metadata: dict[str, str] = Field(default_factory=dict)
    owner: str


class SupersedeBody(BaseModel):
    project_id: int
    new_reference_id: str


def _run(runner, command, principal, shape: Callable[[Any], Any] = to_json) -> Any:
    return to_json(shape(runner.run(command, principal)))


# ---- reader

@router.post("/reader/load")
def load_into_reader(body: LoadBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.LoadIntoReader(**body.model_dump()), principal)


@router.post("/reader/search")
def reader_search(body: SearchBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReaderSearch(body.terms, tuple(body.ids), dict(body.model_extra or {})), principal)


@router.post("/reader/cite")
def cite_cache_item(body: CiteBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.CiteCacheItem(body.id, body.start_line, body.end_line), principal, shapes.citation)


@router.get("/reader/{reader_id}/toc")
def reader_toc(reader_id: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReaderToc(reader_id), principal)


@router.get("/reader/{reader_id}/get")
def reader_get(reader_id: str, request: Request, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReaderGet(reader_id, dict(request.query_params)), principal)


@router.post("/reader/{reader_id}/json")
def reader_json(reader_id: str, body: JsonBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReaderJson(reader_id, tuple(body.flags)), principal)


@router.get("/reader/{reader_id}/lines")
def reader_lines(reader_id: str, start: Optional[int] = None, end: Optional[int] = None,
                 principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReaderLines(reader_id, start, end), principal)


# ---- references (fixed paths before /{reference_id})

@router.post("/references/render")
def render_citation(body: RenderBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.RenderCitation(body.citation), principal, shapes.rendered(body.citation))


@router.post("/references/user-exchange")
def store_user_exchange(body: UserExchangeBody, principal: Principal = Who, runner=Runner,
                        _: None = CapturedRequest):
    return _run(runner, C.StoreUserExchange(body.session_id, body.user_message, body.pre_text,
                                                    body.captured_at), principal,
                shapes.user_exchange(body.pre_text, body.user_message))


@router.post("/references/captured")
def store_captured_evidence(body: CapturedEvidenceBody, principal: Principal = Who, runner=Runner,
                            _: None = CapturedRequest):
    """Build log #153: the local client's captured commit / file / command run / agent text, as a copy; only in the
    client's signed capture request format (#158)."""
    return _run(runner, C.StoreCapturedEvidence(body.origin, body.text, body.metadata, body.owner), principal,
                shapes.captured_evidence)


@router.get("/references/search")
def search_references(q: str, limit: int = 10, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SearchReferences(q, limit), principal)


@router.get("/references/{reference_id}")
def get_reference(reference_id: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetReference(reference_id), principal)


@router.post("/references/{reference_id}/supersede")
def supersede_reference(reference_id: str, body: SupersedeBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SupersedeReference(body.project_id, reference_id, body.new_reference_id), principal)


@router.get("/references/{reference_id}/lines")
def read_reference_lines(reference_id: str, start: Optional[int] = None, end: Optional[int] = None,
                         principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReadReferenceLines(reference_id, start, end), principal)
