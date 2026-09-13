#!/usr/bin/env python3
"""
Model-agnostic append-only memory ledger.

Guarantees provided by this module:
- append-only public API
- canonical JSON serialization
- SHA-256 hash chaining
- durable file flush with os.fsync()
- full chain verification on startup
- deterministic sequence numbers per matrix

This is tamper-evident durable storage. It is not hardware-enforced WORM storage.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

FORMAT_VERSION = 1
GENESIS_HASH = "0" * 64


class IntegrityError(RuntimeError):
    """Raised when the append-only chain cannot be verified."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(value: Any) -> str:
    """Return deterministic UTF-8 JSON used for hashing and storage."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


@dataclass
class MemoryRecord:
    format_version: int = FORMAT_VERSION
    record_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    sequence_number: int = 0
    timestamp_utc: str = field(default_factory=utc_now_iso)
    namespace: str = "default"
    record_type: str = "event"
    content: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    previous_hash: str = GENESIS_HASH
    writer_id: str = "unknown"
    record_hash: str = ""

    def payload_for_hash(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("record_hash", None)
        return data

    def compute_hash(self) -> str:
        encoded = canonical_json(self.payload_for_hash()).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def seal(self) -> "MemoryRecord":
        self.record_hash = self.compute_hash()
        return self

    def verify(self, expected_previous_hash: str) -> bool:
        return (
            self.previous_hash == expected_previous_hash
            and bool(self.record_hash)
            and self.record_hash == self.compute_hash()
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryRecord":
        return cls(**data)

    @property
    def entry_id(self) -> str:
        return self.record_id

    @property
    def entry_hash(self) -> str:
        return self.record_hash

    @property
    def hash(self) -> str:
        return self.record_hash


class ImmutableMemoryMatrix:
    """
    Generic single-writer append-only memory matrix.

    The file format is newline-delimited canonical JSON (JSONL). Each record
    includes the previous record hash, producing a verifiable chain.

    Concurrency guarantee: thread-safe inside one Python process. If multiple
    processes may write the same matrix file, place a process-level lock or
    single-writer service in front of this class.
    """

    def __init__(
        self,
        storage_root: Path | str,
        matrix_id: str = "immutable-memory",
        namespace: str = "default",
    ) -> None:
        self.storage_root = Path(storage_root).expanduser().resolve()
        self.matrix_id = self._safe_name(matrix_id, "matrix_id")
        self.namespace = namespace.strip() or "default"

        self.matrix_dir = self.storage_root / "immutable-memory"
        self.matrix_dir.mkdir(parents=True, exist_ok=True)
        self.matrix_path = self.matrix_dir / f"{self.matrix_id}.jsonl"

        self._lock = threading.RLock()
        self._records: List[MemoryRecord] = []
        self._id_index: Dict[str, MemoryRecord] = {}
        self._sequence_index: Dict[int, MemoryRecord] = {}
        self.ready = False

        self._load_and_verify()
        self.ready = True

    @staticmethod
    def _safe_name(value: str, field_name: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError(f"{field_name} cannot be empty")
        if any(
            ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
            for ch in value
        ):
            raise ValueError(
                f"{field_name} may contain only letters, numbers, '-', '_' and '.'"
            )
        return value

    @property
    def total_records(self) -> int:
        return len(self._records)

    @property
    def last_sequence(self) -> int:
        return self._records[-1].sequence_number if self._records else 0

    @property
    def chain_tip_hash(self) -> str:
        return self._records[-1].record_hash if self._records else GENESIS_HASH

    def _load_and_verify(self) -> None:
        self._records.clear()
        self._id_index.clear()
        self._sequence_index.clear()

        if not self.matrix_path.exists():
            return

        expected_previous = GENESIS_HASH
        expected_sequence = 1

        with self.matrix_path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                    record = MemoryRecord.from_dict(raw)
                except Exception as exc:
                    raise IntegrityError(
                        f"Invalid record at line {line_number}: {exc}"
                    ) from exc

                if record.sequence_number != expected_sequence:
                    raise IntegrityError(
                        f"Sequence discontinuity at line {line_number}: "
                        f"expected {expected_sequence}, got {record.sequence_number}"
                    )
                if not record.verify(expected_previous):
                    raise IntegrityError(
                        f"Hash-chain verification failed at sequence "
                        f"{record.sequence_number}"
                    )
                if record.record_id in self._id_index:
                    raise IntegrityError(
                        f"Duplicate record_id detected: {record.record_id}"
                    )

                self._index(record)
                expected_previous = record.record_hash
                expected_sequence += 1

    def _index(self, record: MemoryRecord) -> None:
        self._records.append(record)
        self._id_index[record.record_id] = record
        self._sequence_index[record.sequence_number] = record

    def _append_line(self, record: MemoryRecord) -> None:
        line = canonical_json(record.to_dict()) + "\n"
        created = not self.matrix_path.exists()

        with self.matrix_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())

        if created and os.name == "posix":
            dir_fd = os.open(self.matrix_dir, os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)

    def append(
        self,
        record_type: str,
        content: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        *,
        writer_id: str = "unknown",
        namespace: Optional[str] = None,
        timestamp_utc: Optional[str] = None,
    ) -> MemoryRecord:
        if not self.ready:
            raise IntegrityError("Matrix is not ready for writes")

        record_type = str(record_type).strip()
        if not record_type:
            raise ValueError("record_type cannot be empty")
        if not isinstance(content, dict):
            raise TypeError("content must be a dictionary")
        if metadata is not None and not isinstance(metadata, dict):
            raise TypeError("metadata must be a dictionary")

        canonical_json(content)
        canonical_json(metadata or {})

        with self._lock:
            record = MemoryRecord(
                sequence_number=self.last_sequence + 1,
                timestamp_utc=timestamp_utc or utc_now_iso(),
                namespace=(namespace or self.namespace).strip() or self.namespace,
                record_type=record_type,
                content=content,
                metadata=metadata or {},
                previous_hash=self.chain_tip_hash,
                writer_id=str(writer_id or "unknown"),
            ).seal()

            if not record.verify(self.chain_tip_hash):
                raise IntegrityError("New record failed pre-commit verification")

            self._append_line(record)
            self._index(record)
            return record

    def get(
        self,
        *,
        record_id: Optional[str] = None,
        sequence_number: Optional[int] = None,
    ) -> Optional[MemoryRecord]:
        if record_id is not None:
            return self._id_index.get(record_id)
        if sequence_number is not None:
            return self._sequence_index.get(sequence_number)
        raise ValueError("Provide record_id or sequence_number")

    def list_records(
        self,
        *,
        start_sequence: int = 1,
        limit: int = 100,
        namespace: Optional[str] = None,
        record_type: Optional[str] = None,
    ) -> List[MemoryRecord]:
        if start_sequence < 1:
            start_sequence = 1
        if limit < 1 or limit > 1000:
            raise ValueError("limit must be between 1 and 1000")

        result: List[MemoryRecord] = []
        for record in self._records:
            if record.sequence_number < start_sequence:
                continue
            if namespace is not None and record.namespace != namespace:
                continue
            if record_type is not None and record.record_type != record_type:
                continue
            result.append(record)
            if len(result) >= limit:
                break
        return result

    def iterate(self, *, reverse: bool = False) -> Iterator[MemoryRecord]:
        records = reversed(self._records) if reverse else iter(self._records)
        yield from records

    def verify_chain(self) -> Tuple[bool, List[int]]:
        bad_sequences: List[int] = []
        expected_previous = GENESIS_HASH

        for expected_sequence, record in enumerate(self._records, 1):
            if (
                record.sequence_number != expected_sequence
                or not record.verify(expected_previous)
            ):
                bad_sequences.append(record.sequence_number)
            expected_previous = record.record_hash

        return (not bad_sequences, bad_sequences)

    def checkpoint(self) -> Dict[str, Any]:
        valid, bad = self.verify_chain()
        return {
            "format_version": FORMAT_VERSION,
            "matrix_id": self.matrix_id,
            "namespace": self.namespace,
            "total_records": self.total_records,
            "last_sequence": self.last_sequence,
            "chain_tip_hash": self.chain_tip_hash,
            "chain_valid": valid,
            "corrupted_sequences": bad,
            "verified_at_utc": utc_now_iso(),
        }

    def statistics(self) -> Dict[str, Any]:
        checkpoint = self.checkpoint()
        checkpoint.update(
            {
                "storage_path": str(self.matrix_path),
                "durable_append": True,
                "hardware_worm": False,
                "single_process_thread_safe": True,
            }
        )
        return checkpoint

    def write_entry(
        self,
        entry_type: Any,
        content: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        writer_id: str = "unknown",
        stardate: Optional[str] = None,
    ) -> MemoryRecord:
        value = getattr(entry_type, "value", entry_type)
        compat_metadata = dict(metadata or {})
        if stardate is not None:
            compat_metadata.setdefault("legacy_stardate", stardate)
        return self.append(
            str(value),
            content,
            compat_metadata,
            writer_id=writer_id,
        )

    def read_entry(
        self,
        entry_id: Optional[str] = None,
        sequence_number: Optional[int] = None,
    ) -> Optional[MemoryRecord]:
        return self.get(record_id=entry_id, sequence_number=sequence_number)

    def get_statistics(self) -> Dict[str, Any]:
        stats = self.statistics()
        return {
            **stats,
            "ready_for_writes": self.ready,
            "total_entries": self.total_records,
            "integrity_status": "verified" if stats["chain_valid"] else "failed",
            "physical_commitment": False,
            "power_loss_protection": False,
        }

    def perform_manual_self_check(self) -> Dict[str, Any]:
        with self._lock:
            self.ready = False
            try:
                self._load_and_verify()
                valid, bad = self.verify_chain()
                if not valid:
                    raise IntegrityError(f"Corrupted sequences: {bad}")
                self.ready = True
                return {
                    "success": True,
                    "ready_for_writes": True,
                    "records_verified": self.total_records,
                    "chain_tip_hash": self.chain_tip_hash,
                }
            except Exception:
                self.ready = False
                raise
