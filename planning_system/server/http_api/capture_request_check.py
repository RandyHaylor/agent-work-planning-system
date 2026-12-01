"""capture_request_check (build log #158): the two capture routes accept only the local client's signed capture
request format (planning_system.capture_signing); an ad-hoc call with the key alone is refused (403)."""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header, Request

from planning_system.capture_signing import CaptureRequestVerifier

from . import dependencies
from .credential_dependency import bearer_token


async def checked_capture_request(request: Request, authorization: Optional[str] = Header(default=None),
                                  verifier: CaptureRequestVerifier = Depends(dependencies.capture_request_verifier)
                                  ) -> None:
    body = await request.body()
    verifier.verify(bearer_token(authorization), request.method, request.url.path, body, request.headers)


CapturedRequest = Depends(checked_capture_request)
