#!/usr/bin/env python3
"""Compatibility shim for the original Caleon filename.

New code should import from `memory_matrix` directly.
"""

from enum import Enum
from memory_matrix import (
    FORMAT_VERSION,
    GENESIS_HASH,
    IntegrityError,
    ImmutableMemoryMatrix,
    MemoryRecord,
    canonical_json,
    utc_now_iso,
)


class EntryType(Enum):
    EXPERIENCE = "experience"
    DECISION = "decision"
    LEARNING = "learning"
    OBSERVATION = "observation"
    REFLECTION = "reflection"
    INTERACTION = "interaction"
    SYSTEM_EVENT = "system_event"
    ARTIFACT = "artifact"
    CHECKPOINT = "checkpoint"


ImmutableEntry = MemoryRecord

__all__ = [
    "FORMAT_VERSION",
    "GENESIS_HASH",
    "IntegrityError",
    "ImmutableEntry",
    "ImmutableMemoryMatrix",
    "MemoryRecord",
    "EntryType",
    "canonical_json",
    "utc_now_iso",
]
