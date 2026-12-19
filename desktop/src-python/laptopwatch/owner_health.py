"""Owner-only, separate loopback health listener. Never expose control actions.

Not an alternate remote API: the sole phone command/control authority remains
the paired Ed25519/TLS gateway. This loopback-only channel exposes health and
one narrowly scoped, auditable evidence-retention operation to the Tauri owner UI.
It uses a random per-start bearer inherited through the child's environment.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

_TOKEN = re.compile(r"^[a-f0-9]{64}$")


def create_owner_health_app(token: str, *, evidence: Any = None, audit: Any = None) -> FastAPI:
    if not isinstance(token, str) or _TOKEN.fullmatch(token) is None:
        raise ValueError("Missing or invalid per-launch owner health token")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def authorize(request: Request, call_next):
        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1"):
            return JSONResponse({"error": "Forbidden"}, status_code=403,
                                headers={"Cache-Control": "no-store"})
        if request.url.query or not (
            (request.method == "GET" and request.url.path == "/health") or
            (request.method == "POST" and request.url.path == "/evidence/purge")
        ):
            return JSONResponse({"error": "Not found"}, status_code=404,
                                headers={"Cache-Control": "no-store"})
        provided = request.headers.get("authorization", "")
        if not provided.startswith("Bearer ") or not hmac.compare_digest(
                provided[7:], token):
            return JSONResponse({"error": "Unauthorized"}, status_code=401,
                                headers={"Cache-Control": "no-store"})
        if request.method == "POST":
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > 512:
                    return JSONResponse({"error": "Request too large"}, status_code=413,
                                        headers={"Cache-Control": "no-store"})
            request.state.raw_body = bytes(raw)
        return await call_next(request)

    @app.get("/health")
    async def health(request: Request):
        # A nonce-bound response proves that the listener received the
        # inherited one-launch secret; a rogue localhost server cannot fake
        # health by answering plain HTTP 200.
        challenge = request.headers.get("x-laptopwatch-challenge", "")
        if re.fullmatch(r"[a-f0-9]{32}", challenge) is None:
            return JSONResponse({"error": "Bad request"}, status_code=400,
                                headers={"Cache-Control": "no-store"})
        proof = hmac.new(token.encode("ascii"), challenge.encode("ascii"),
                         hashlib.sha256).hexdigest()
        return JSONResponse({"healthy": True}, headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "X-LaptopWatch-Health-Proof": proof,
        })

    @app.post("/evidence/purge")
    async def purge_evidence(request: Request):
        if evidence is None or audit is None:
            return JSONResponse({"error": "Evidence maintenance unavailable"}, status_code=503,
                                headers={"Cache-Control": "no-store"})
        try:
            payload = json.loads(request.state.raw_body)
            if (not isinstance(payload, dict) or set(payload) != {"retention_days"} or
                    type(payload["retention_days"]) is not int or
                    not 1 <= payload["retention_days"] <= 3650):
                raise ValueError("Invalid retention period")
            removed = await asyncio.to_thread(
                evidence.purge_expired, retention_days=payload["retention_days"])
            audit.append("evidence_purge", "local_owner", result="success", metadata={
                "retention_days": str(payload["retention_days"]),
                "files_removed": str(removed),
            })
            return JSONResponse({
                "retention_days": payload["retention_days"],
                "files_removed": removed,
                "secure_erasure": False,
            }, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
        except (ValueError, TypeError, json.JSONDecodeError):
            return JSONResponse({"error": "Invalid retention request"}, status_code=400,
                                headers={"Cache-Control": "no-store"})
        except Exception:
            return JSONResponse({"error": "Evidence maintenance failed"}, status_code=503,
                                headers={"Cache-Control": "no-store"})

    return app
