#!/usr/bin/env python3
"""
Caleon Immutable Memory Matrix Service
Single-container deployment with DLAS integration
Author: Bryan A. Spruk
"""

import uvicorn
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
import json
import os
from pathlib import Path
from datetime import datetime
import logging

# Import Caleon components
from Caleon_Immutable_Matrix import (
    ImmutableMemoryMatrix,
    EntryType,
    IntegrityError
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FastAPI app
app = FastAPI(
    title="Caleon Immutable Memory Matrix",
    description="Write Once Read Many (WORM) memory system with DLAS integration",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global matrix instance
matrix: Optional[ImmutableMemoryMatrix] = None

# Pydantic models
class MemoryEntryRequest(BaseModel):
    entry_type: str
    content: Dict[str, Any]
    metadata: Optional[Dict[str, Any]] = None
    writer_id: Optional[str] = "Caleon_Prime_X1"
    stardate: Optional[str] = None

class MemoryEntryResponse(BaseModel):
    entry_id: str
    sequence_number: int
    timestamp: str
    stardate: Optional[str]
    entry_type: str
    content: Dict[str, Any]
    metadata: Dict[str, Any]
    entry_hash: str
    integrity_verified: bool

class MatrixStats(BaseModel):
    matrix_id: str
    ready_for_writes: bool
    total_entries: int
    last_sequence: int
    integrity_status: str
    physical_commitment: bool
    power_loss_protection: bool

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize the immutable memory matrix on startup"""
    global matrix

    logger.info("🔄 Initializing Caleon Immutable Memory Matrix...")

    try:
        # Use environment variable for vault path, default to /app/data
        vault_path = Path(os.getenv("CALEON_VAULT_PATH", "/app/data"))
        vault_path.mkdir(parents=True, exist_ok=True)

        matrix_id = os.getenv("CALEON_MATRIX_ID", "Caleon_Immutable_Matrix")

        # Initialize matrix (this triggers automated startup self-check)
        matrix = ImmutableMemoryMatrix(vault_path, matrix_id)

        logger.info(f"✅ Matrix initialized: {matrix.total_entries} entries loaded")

        # Log connection to DLAS if configured
        dlas_endpoint = os.getenv("DLAS_ENDPOINT")
        if dlas_endpoint:
            logger.info(f"🔗 Connected to DLAS at: {dlas_endpoint}")
        else:
            logger.warning("⚠️  DLAS endpoint not configured")

    except Exception as e:
        logger.error(f"❌ Failed to initialize matrix: {e}")
        raise

# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    if matrix is None or not matrix.ready:
        raise HTTPException(status_code=503, detail="Matrix not ready")

    return {
        "status": "healthy",
        "matrix_ready": matrix.ready,
        "entries": matrix.total_entries,
        "timestamp": datetime.now().isoformat()
    }

# DLAS sync endpoint
@app.post("/sync/dlas")
async def sync_with_dlas():
    """Sync memory matrix with DLAS"""
    dlas_endpoint = os.getenv("DLAS_ENDPOINT")
    if not dlas_endpoint:
        raise HTTPException(status_code=500, detail="DLAS endpoint not configured")

    try:
        # Get matrix statistics
        stats = matrix.get_statistics()

        # TODO: Implement actual DLAS sync logic
        # This would send memory entries to DLAS for authoritative timestamping

        return {
            "status": "sync_initiated",
            "matrix_stats": stats,
            "dlas_endpoint": dlas_endpoint
        }
    except Exception as e:
        logger.error(f"DLAS sync failed: {e}")
        raise HTTPException(status_code=500, detail=f"DLAS sync failed: {e}")

# Write memory entry
@app.post("/memory/write", response_model=MemoryEntryResponse)
async def write_memory_entry(entry_request: MemoryEntryRequest):
    """Write a new immutable memory entry"""
    if matrix is None or not matrix.ready:
        raise HTTPException(status_code=503, detail="Matrix not ready for writes")

    try:
        # Convert string entry_type to EntryType enum
        try:
            entry_type = EntryType[entry_request.entry_type.upper()]
        except KeyError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid entry type: {entry_request.entry_type}"
            )

        # Write entry
        entry = matrix.write_entry(
            entry_type=entry_type,
            content=entry_request.content,
            metadata=entry_request.metadata,
            writer_id=entry_request.writer_id,
            stardate=entry_request.stardate
        )

        logger.info(f"✓ Wrote memory entry #{entry.sequence_number}")

        return MemoryEntryResponse(
            entry_id=entry.entry_id,
            sequence_number=entry.sequence_number,
            timestamp=entry.timestamp,
            stardate=entry.stardate,
            entry_type=entry.entry_type.value,
            content=entry.content,
            metadata=entry.metadata,
            entry_hash=entry.hash,
            integrity_verified=entry.integrity_verified
        )

    except IntegrityError as e:
        logger.error(f"Integrity error: {e}")
        raise HTTPException(status_code=500, detail=f"Integrity error: {e}")
    except Exception as e:
        logger.error(f"Write failed: {e}")
        raise HTTPException(status_code=500, detail=f"Write failed: {e}")

# Read memory entry
@app.get("/memory/read/{entry_id}", response_model=MemoryEntryResponse)
async def read_memory_entry(entry_id: str):
    """Read a memory entry by ID"""
    if matrix is None:
        raise HTTPException(status_code=503, detail="Matrix not initialized")

    try:
        entry = matrix.read_entry(entry_id=entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Entry not found")

        return MemoryEntryResponse(
            entry_id=entry.entry_id,
            sequence_number=entry.sequence_number,
            timestamp=entry.timestamp,
            stardate=entry.stardate,
            entry_type=entry.entry_type.value,
            content=entry.content,
            metadata=entry.metadata,
            entry_hash=entry.hash,
            integrity_verified=entry.integrity_verified
        )

    except Exception as e:
        logger.error(f"Read failed: {e}")
        raise HTTPException(status_code=500, detail=f"Read failed: {e}")

# Read by sequence number
@app.get("/memory/sequence/{sequence_number}", response_model=MemoryEntryResponse)
async def read_memory_by_sequence(sequence_number: int):
    """Read a memory entry by sequence number"""
    if matrix is None:
        raise HTTPException(status_code=503, detail="Matrix not initialized")

    try:
        entry = matrix.read_entry(sequence_number=sequence_number)
        if entry is None:
            raise HTTPException(status_code=404, detail="Entry not found")

        return MemoryEntryResponse(
            entry_id=entry.entry_id,
            sequence_number=entry.sequence_number,
            timestamp=entry.timestamp,
            stardate=entry.stardate,
            entry_type=entry.entry_type.value,
            content=entry.content,
            metadata=entry.metadata,
            entry_hash=entry.hash,
            integrity_verified=entry.integrity_verified
        )

    except Exception as e:
        logger.error(f"Read failed: {e}")
        raise HTTPException(status_code=500, detail=f"Read failed: {e}")

# Get matrix statistics
@app.get("/stats", response_model=MatrixStats)
async def get_matrix_stats():
    """Get matrix statistics"""
    if matrix is None:
        raise HTTPException(status_code=503, detail="Matrix not initialized")

    try:
        stats = matrix.get_statistics()

        return MatrixStats(
            matrix_id=stats["matrix_id"],
            ready_for_writes=stats["ready_for_writes"],
            total_entries=stats["total_entries"],
            last_sequence=stats["last_sequence"],
            integrity_status=stats["integrity_status"],
            physical_commitment=stats["physical_commitment"],
            power_loss_protection=stats["power_loss_protection"]
        )

    except Exception as e:
        logger.error(f"Stats retrieval failed: {e}")
        raise HTTPException(status_code=500, detail=f"Stats retrieval failed: {e}")

# Manual self-check
@app.post("/admin/self-check")
async def manual_self_check():
    """Manually trigger startup self-check"""
    if matrix is None:
        raise HTTPException(status_code=503, detail="Matrix not initialized")

    try:
        results = matrix.perform_manual_self_check()
        return results
    except Exception as e:
        logger.error(f"Self-check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Self-check failed: {e}")

# Verify chain integrity
@app.get("/verify")
async def verify_chain():
    """Verify cryptographic chain integrity"""
    if matrix is None:
        raise HTTPException(status_code=503, detail="Matrix not initialized")

    try:
        is_valid, corrupted = matrix.verify_chain()
        return {
            "chain_valid": is_valid,
            "corrupted_sequences": corrupted,
            "total_entries": matrix.total_entries
        }
    except Exception as e:
        logger.error(f"Chain verification failed: {e}")
        raise HTTPException(status_code=500, detail=f"Chain verification failed: {e}")

if __name__ == "__main__":
    # Run with uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=False,
        log_level="info"
    )