#!/usr/bin/env python3
"""
HTTP service for the model-agnostic immutable memory layer.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from memory_matrix import ImmutableMemoryMatrix, IntegrityError, MemoryRecord

matrix: Optional[ImmutableMemoryMatrix] = None


def _storage_path() -> Path:
    return Path(
        os.getenv(
            "IMMUTABLE_MEMORY_PATH",
            os.getenv("CALEON_VAULT_PATH", "./data"),
        )
    )


def _matrix_id() -> str:
    return os.getenv(
        "IMMUTABLE_MEMORY_ID",
        os.getenv("CALEON_MATRIX_ID", "immutable-memory"),
    )


def _namespace() -> str:
    return os.getenv("IMMUTABLE_MEMORY_NAMESPACE", "default")


@asynccontextmanager
async def lifespan(_: FastAPI):
    global matrix
    matrix = ImmutableMemoryMatrix(
        storage_root=_storage_path(),
        matrix_id=_matrix_id(),
        namespace=_namespace(),
    )
    yield


app = FastAPI(
    title="Agnostic Immutable Memory Layer",
    description=(
        "Local-first append-only memory ledger with SHA-256 hash chaining, "
        "durable writes, and startup verification."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

allowed_origins = [
    value.strip()
    for value in os.getenv("IMMUTABLE_MEMORY_CORS_ORIGINS", "").split(",")
    if value.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )


class RecordWriteRequest(BaseModel):
    record_type: str = Field(min_length=1, max_length=128)
    content: Dict[str, Any]
    metadata: Dict[str, Any] = Field(default_factory=dict)
    writer_id: str = Field(default="unknown", min_length=1, max_length=256)
    namespace: Optional[str] = Field(default=None, max_length=256)


class LegacyMemoryWriteRequest(BaseModel):
    entry_type: str = Field(min_length=1, max_length=128)
    content: Dict[str, Any]
    metadata: Dict[str, Any] = Field(default_factory=dict)
    writer_id: str = Field(default="unknown", min_length=1, max_length=256)
    stardate: Optional[str] = None


class RecordResponse(BaseModel):
    format_version: int
    record_id: str
    sequence_number: int
    timestamp_utc: str
    namespace: str
    record_type: str
    content: Dict[str, Any]
    metadata: Dict[str, Any]
    previous_hash: str
    writer_id: str
    record_hash: str


def require_matrix() -> ImmutableMemoryMatrix:
    if matrix is None or not matrix.ready:
        raise HTTPException(status_code=503, detail="Memory matrix not ready")
    return matrix


def to_response(record: MemoryRecord) -> RecordResponse:
    return RecordResponse(**record.to_dict())


@app.get("/health")
async def health():
    current = require_matrix()
    checkpoint = current.checkpoint()
    return {
        "status": "healthy" if checkpoint["chain_valid"] else "degraded",
        "ready": current.ready,
        "matrix_id": current.matrix_id,
        "total_records": current.total_records,
        "chain_tip_hash": current.chain_tip_hash,
    }


@app.post("/records", response_model=RecordResponse, status_code=201)
async def append_record(request: RecordWriteRequest):
    current = require_matrix()
    try:
        record = current.append(
            record_type=request.record_type,
            content=request.content,
            metadata=request.metadata,
            writer_id=request.writer_id,
            namespace=request.namespace,
        )
        return to_response(record)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/records/{record_id}", response_model=RecordResponse)
async def get_record(record_id: str):
    record = require_matrix().get(record_id=record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    return to_response(record)


@app.get("/sequence/{sequence_number}", response_model=RecordResponse)
async def get_record_by_sequence(sequence_number: int):
    record = require_matrix().get(sequence_number=sequence_number)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    return to_response(record)


@app.get("/records", response_model=List[RecordResponse])
async def list_records(
    start_sequence: int = Query(default=1, ge=1),
    limit: int = Query(default=100, ge=1, le=1000),
    namespace: Optional[str] = None,
    record_type: Optional[str] = None,
):
    records = require_matrix().list_records(
        start_sequence=start_sequence,
        limit=limit,
        namespace=namespace,
        record_type=record_type,
    )
    return [to_response(record) for record in records]


@app.get("/verify")
async def verify():
    current = require_matrix()
    valid, corrupted = current.verify_chain()
    return {
        "chain_valid": valid,
        "corrupted_sequences": corrupted,
        "total_records": current.total_records,
        "chain_tip_hash": current.chain_tip_hash,
    }


@app.get("/stats")
async def stats():
    return require_matrix().statistics()


@app.get("/checkpoint")
async def checkpoint():
    return require_matrix().checkpoint()


@app.post("/admin/self-check")
async def self_check():
    current = require_matrix()
    try:
        return current.perform_manual_self_check()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/memory/write", response_model=RecordResponse, status_code=201)
async def legacy_write(request: LegacyMemoryWriteRequest):
    current = require_matrix()
    metadata = dict(request.metadata)
    if request.stardate:
        metadata.setdefault("legacy_stardate", request.stardate)
    record = current.append(
        record_type=request.entry_type.lower(),
        content=request.content,
        metadata=metadata,
        writer_id=request.writer_id,
    )
    return to_response(record)


@app.get("/memory/read/{record_id}", response_model=RecordResponse)
async def legacy_read(record_id: str):
    return await get_record(record_id)


@app.get("/memory/sequence/{sequence_number}", response_model=RecordResponse)
async def legacy_sequence(sequence_number: int):
    return await get_record_by_sequence(sequence_number)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=False,
    )
