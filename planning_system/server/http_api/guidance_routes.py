"""FastAPI router for /guidance (spec: HTTP routes). Reads only.

Guidance is read from files, not the database, so these routes call prompt_builder's public
GuidanceService (the `guidance_service` dependency, filled in by the server) rather than
command_runner. With ?node_id the node is read through the runner first (the reader's own permission to read it),
and its preset and labels pick the rules (build log #171). Auth: any authenticated principal. Build log #58: all
HTTP routing lives in http_api.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from planning_system.contract import NotFound, Principal
from planning_system.prompt_builder.guidance_interface import GuidanceService
from planning_system.server import commands as C

from .dependencies import command_runner, current_principal, guidance_service

router = APIRouter(prefix="/guidance", tags=["guidance"])


def _node_preset_and_labels(runner, principal: Principal, node_id: Optional[int]) -> tuple:
    if node_id is None:
        return None, ()
    node = runner.run(C.GetNode(node_id), principal)
    return node.preset, tuple(sorted(node.labels))


# Fixed paths come before /{role} so they are not taken as role names.
@router.get("/templates")
def get_templates(_: Principal = Depends(current_principal),
                  service: GuidanceService = Depends(guidance_service)) -> dict:
    return service.templates()


@router.get("/rules")
def get_rules(_: Principal = Depends(current_principal),
              service: GuidanceService = Depends(guidance_service)) -> list:
    return service.rules()


@router.get("/{role}/preset")
def get_preset_choice(role: str, node_id: int, principal: Principal = Depends(current_principal),
                      runner=Depends(command_runner),
                      service: GuidanceService = Depends(guidance_service)) -> dict:
    preset, labels = _node_preset_and_labels(runner, principal, node_id)
    try:
        return {"node_id": node_id, "role": role, "node_preset": preset, "labels": list(labels),
                **asdict(service.preset_choice(role, preset, labels))}
    except NotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/{role}")
def get_role_guidance(role: str, node_id: Optional[int] = None, principal: Principal = Depends(current_principal),
                      runner=Depends(command_runner),
                      service: GuidanceService = Depends(guidance_service)) -> dict:
    preset, labels = _node_preset_and_labels(runner, principal, node_id)
    try:
        return asdict(service.guidance_for(role, preset, labels))
    except NotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
