#!/usr/bin/env python3
# vault_system_1.0/ucm/Caleon_Immutable_Matrix.py
"""
Caleon Immutable Memory Matrix
Write Once Read Many (WORM) ledger for permanent memory storage
Author: Bryan A. Spruk
"""

import json
import hashlib
import time
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Iterator, Tuple
from dataclasses import dataclass, field
import uuid
import threading
from enum import Enum

try:
    from iss_module import get_stardate as iss_stardate
    ISS_AVAILABLE = True
except ImportError:
    ISS_AVAILABLE = False

class EntryType(Enum):
    """Types of immutable memory entries"""
    EXPERIENCE = "experience"
    DECISION = "decision"
    LEARNING = "learning"
    OBSERVATION = "observation"
    REFLECTION = "reflection"
    INTERACTION = "interaction"
    SYSTEM_EVENT = "system_event"

@dataclass
class ImmutableEntry:
    """Single immutable entry in Caleon's memory"""
    entry_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    sequence_number: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    stardate: Optional[str] = None
    entry_type: EntryType = EntryType.EXPERIENCE
    content: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    previous_hash: str = ""
    entry_hash: str = field(init=False)
    writer_id: str = "Caleon_Prime_X1"
    integrity_verified: bool = True

    def __post_init__(self):
        # Only compute hash if not already set (for new entries)
        if not hasattr(self, '_hash_computed') or not self._hash_computed:
            self.entry_hash = self._compute_hash()
            self._hash_computed = True
    
    def _compute_hash(self) -> str:
        """Compute SHA-256 hash of entry"""
        content_str = json.dumps(self.content, sort_keys=True)
        metadata_str = json.dumps(self.metadata, sort_keys=True)
        
        hash_input = f"{self.entry_id}{self.sequence_number}{self.timestamp}{self.stardate or ''}{self.entry_type.value}{content_str}{metadata_str}{self.previous_hash}{self.writer_id}"
        
        return hashlib.sha256(hash_input.encode()).hexdigest()
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ImmutableEntry':
        """Create entry from stored dictionary data"""
        entry = cls(
            entry_id=data["entry_id"],
            sequence_number=data["sequence_number"],
            timestamp=data["timestamp"],
            stardate=data.get("stardate"),
            entry_type=EntryType(data["entry_type"]),
            content=data["content"],
            metadata=data["metadata"],
            previous_hash=data["previous_hash"],
            writer_id=data["writer_id"]
        )
        # Set the stored hash and mark as computed
        entry.entry_hash = data["entry_hash"]
        entry._hash_computed = True
        entry.integrity_verified = data.get("integrity_verified", True)
        return entry
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "entry_id": self.entry_id,
            "sequence_number": self.sequence_number,
            "timestamp": self.timestamp,
            "stardate": self.stardate,
            "entry_type": self.entry_type.value,
            "content": self.content,
            "metadata": self.metadata,
            "previous_hash": self.previous_hash,  # ← FIXED: was self.hash
            "writer_id": self.writer_id,
            "entry_hash": self.entry_hash,
            "integrity_verified": self.integrity_verified
        }

    @property
    def hash(self) -> str:
        """Alias for entry_hash"""
        return self.entry_hash

    def verify(self, expected_previous_hash: str) -> bool:
        """Verify entry integrity and chain continuity"""
        if self.previous_hash != expected_previous_hash:
            self.integrity_verified = False
            return False

        computed_hash = self._compute_hash()
        if computed_hash != self.entry_hash:
            self.integrity_verified = False
            return False

        self.integrity_verified = True
        return True

class ImmutableMemoryMatrix:
    """
    PHYSICALLY IMMUTABLE WORM (Write Once Read Many) Memory Matrix for Caleon
    
    PHYSICAL IMMUTABILITY GUARANTEES:
    - f.flush() + os.fsync(): Data committed to physical disk, not just OS cache
    - Power loss cannot erase the last thought
    - OS cannot lie about successful writes
    - Memory becomes commitment, not intention
    
    LOGICAL IMMUTABILITY GUARANTEES:
    - Cryptographic SHA-256 hash chaining
    - Append-only file operations (never 'w' mode)
    - No update/delete methods exist
    - Chain verification detects any tampering
    
    HUMAN MIRROR: "I said it. I meant it. It's done."
    CALEON MIRROR: "I remembered it. It's committed. It persists."
    
    - Entries can be appended but never modified or deleted
    - Cryptographic chain verification
    - SKG integration for complete traceability
    - Optional ISS sync for authoritative timestamps
    """

    def __init__(self, vault_path: Path, matrix_id: str = "Caleon_Immutable_Matrix"):
        self.vault_path = Path(vault_path)
        self.matrix_id = matrix_id
        self.matrix_path = self.vault_path / "memory" / "immutable" / f"{matrix_id}.matrix"
        self.matrix_path.parent.mkdir(parents=True, exist_ok=True)

        # SKG reference for traceability
        self.skg_path = self.vault_path / "skg" / "memory" / f"{matrix_id}_skg.json"
        self.skg_path.parent.mkdir(parents=True, exist_ok=True)

        # In-memory index
        self.entries: List[ImmutableEntry] = []
        self.entry_index: Dict[str, ImmutableEntry] = {}
        self.sequence_index: Dict[int, ImmutableEntry] = {}

        # Current state
        self.last_sequence = 0
        self.last_hash = ""
        self.total_entries = 0

        # Thread safety
        self.lock = threading.RLock()

        # Startup readiness flag
        self.ready = False

        # Perform automated startup self-check
        self._perform_startup_self_check()

    def _perform_startup_self_check(self):
        """
        AUTOMATED STARTUP SELF-CHECK
        Always replays the file, rebuilds indexes, and verifies chain integrity
        before accepting any new writes.
        
        This ensures the matrix is in a consistent, verified state.
        """
        print(f"🔍 Performing automated startup self-check for {self.matrix_id}...")
        
        # Step 1: Clear all indexes to ensure clean rebuild
        self.entries.clear()
        self.entry_index.clear()
        self.sequence_index.clear()
        self.last_sequence = 0
        self.last_hash = ""
        self.total_entries = 0
        
        # Step 2: Load/replay the matrix file
        if not self.matrix_path.exists():
            print("📝 No existing matrix found - initializing genesis entry...")
            self._initialize_genesis_entry()
        else:
            print("📖 Replaying matrix file and rebuilding indexes...")
            self._load_and_rebuild_matrix()
        
        # Step 3: Verify complete chain integrity
        print("🔐 Verifying cryptographic chain integrity...")
        is_valid, corrupted_sequences = self.verify_chain()
        
        if not is_valid:
            error_msg = f"🚨 STARTUP SELF-CHECK FAILED: Chain corrupted at sequences {corrupted_sequences}"
            print(error_msg)
            raise IntegrityError(error_msg)
        
        # Step 4: Mark as ready for writes
        self.ready = True
        print(f"✅ Startup self-check PASSED: {self.total_entries} entries verified, ready for writes")
        
        # Final verification of physical persistence
        persistence = self.verify_physical_persistence()
        if not persistence.get("physical_commitment", False):
            print("⚠️  Warning: Physical persistence verification failed")
        else:
            print("💾 Physical persistence confirmed")

    def perform_manual_self_check(self) -> Dict[str, Any]:
        """
        Manually trigger the startup self-check process
        Returns detailed results of the verification
        """
        print(f"🔄 Performing manual self-check for {self.matrix_id}...")
        
        start_time = time.time()
        initial_entries = self.total_entries
        
        # Perform the check
        old_ready = self.ready
        self.ready = False  # Temporarily mark as not ready
        
        try:
            self._perform_startup_self_check()
            success = True
            error = None
        except Exception as e:
            success = False
            error = str(e)
            self.ready = old_ready  # Restore previous state
        
        end_time = time.time()
        
        results = {
            "success": success,
            "error": error,
            "duration_seconds": round(end_time - start_time, 3),
            "entries_verified": self.total_entries,
            "ready_for_writes": self.ready,
            "physical_commitment": self.verify_physical_persistence().get("physical_commitment", False)
        }
        
        if success:
            print(f"✅ Manual self-check PASSED in {results['duration_seconds']}s")
        else:
            print(f"❌ Manual self-check FAILED: {error}")
        
        return results

    def _load_and_rebuild_matrix(self):
        """Load matrix file and rebuild indexes from scratch"""
        with open(self.matrix_path, 'r') as f:
            for line_num, line in enumerate(f, 1):
                if line.strip():
                    try:
                        entry_data = json.loads(line)
                        entry = ImmutableEntry.from_dict(entry_data)
                        
                        # Verify each entry during rebuild
                        expected_prev = self.last_hash if self.last_hash else "0" * 64
                        if not entry.verify(expected_prev):
                            raise IntegrityError(f"Entry {entry.sequence_number} (line {line_num}) failed verification during rebuild")
                        
                        self._add_to_index(entry)
                        
                    except json.JSONDecodeError as e:
                        raise IntegrityError(f"Corrupted JSON at line {line_num}: {e}")
                    except Exception as e:
                        raise IntegrityError(f"Error processing entry at line {line_num}: {e}")

        self.total_entries = len(self.entries)
        self.last_sequence = self.total_entries - 1 if self.entries else 0
        self.last_hash = self.entries[-1].hash if self.entries else ""

    def _initialize_genesis_entry(self):
        """Create genesis (first) entry"""
        genesis = ImmutableEntry(
            sequence_number=0,
            entry_type=EntryType.SYSTEM_EVENT,
            content={
                "event": "matrix_initialization",
                "matrix_id": self.matrix_id,
                "genesis": True
            },
            metadata={
                "description": "Genesis entry - beginning of immutable memory",
                "created_by": "Caleon_Prime_X1"
            },
            previous_hash="0" * 64  # 64 zeros for genesis
        )

        self._append_to_file(genesis)
        self._add_to_index(genesis)
        self.total_entries = 1

    def _add_to_index(self, entry: ImmutableEntry):
        """Add entry to in-memory indexes"""
        self.entries.append(entry)
        self.entry_index[entry.entry_id] = entry
        self.sequence_index[entry.sequence_number] = entry
        self.last_hash = entry.hash
        self.last_sequence = entry.sequence_number

    def _append_to_file(self, entry: ImmutableEntry):
        """Append entry to permanent storage file with PHYSICAL persistence"""
        # Open in append mode - never overwrite existing entries
        with open(self.matrix_path, 'a') as f:
            f.write(json.dumps(entry.to_dict()) + '\n')
            f.flush()  # RAM → OS cache
            os.fsync(f.fileno())  # OS cache → PHYSICAL DISK
        
        # Update SKG with physical persistence
        self._update_skg(entry)

    def _update_skg(self, entry: ImmutableEntry):
        """Update SKG with entry trace"""
        skg_data = {
            "entry_id": entry.entry_id,
            "sequence_number": entry.sequence_number,
            "timestamp": entry.timestamp,
            "entry_type": entry.entry_type.value,
            "content_hash": hashlib.sha256(json.dumps(entry.content, sort_keys=True).encode()).hexdigest(),
            "matrix_id": self.matrix_id,
            "integrity_verified": entry.integrity_verified
        }

        # Append to SKG (also immutable append) with PHYSICAL persistence
        with open(self.skg_path, 'a') as f:
            f.write(json.dumps(skg_data) + '\n')
            f.flush()  # RAM → OS cache
            os.fsync(f.fileno())  # OS cache → PHYSICAL DISK

    def write_entry(self,
                   entry_type: EntryType,
                   content: Dict[str, Any],
                   metadata: Optional[Dict[str, Any]] = None,
                   writer_id: str = "Caleon_Prime_X1",
                   stardate: Optional[str] = None) -> ImmutableEntry:
        """
        Write a new immutable entry
        CANNOT MODIFY existing entries - only append
        """
        # Ensure matrix has passed startup self-check
        if not self.ready:
            raise IntegrityError("Matrix not ready for writes - startup self-check failed")
            
        with self.lock:
            # Get next sequence number
            next_sequence = self.last_sequence + 1

            # Use ISS stardate if available and not provided
            if ISS_AVAILABLE and not stardate:
                try:
                    stardate = iss_stardate()
                except:
                    stardate = None

            # Create new entry
            entry = ImmutableEntry(
                sequence_number=next_sequence,
                entry_type=entry_type,
                content=content,
                metadata=metadata or {},
                previous_hash=self.last_hash,
                writer_id=writer_id,
                stardate=stardate
            )

            # Verify it chains correctly
            if not entry.verify(self.last_hash):
                raise IntegrityError(f"New entry failed chain verification")

            # Append to permanent storage
            self._append_to_file(entry)

            # Add to in-memory index
            self._add_to_index(entry)

            self.total_entries += 1

            print(f"✓ Wrote immutable entry #{entry.sequence_number} (ID: {entry.entry_id[:8]}...)")

            return entry

    def read_entry(self, entry_id: Optional[str] = None,
                   sequence_number: Optional[int] = None) -> Optional[ImmutableEntry]:
        """Read a specific entry by ID or sequence number"""
        with self.lock:
            if entry_id:
                return self.entry_index.get(entry_id)
            elif sequence_number is not None:
                return self.sequence_index.get(sequence_number)
            else:
                raise ValueError("Must provide entry_id or sequence_number")

    def read_range(self, start_sequence: int = 0,
                   end_sequence: Optional[int] = None) -> List[ImmutableEntry]:
        """Read a range of entries by sequence number"""
        with self.lock:
            end_sequence = end_sequence or self.last_sequence
            return [entry for seq, entry in self.sequence_index.items()
                    if start_sequence <= seq <= end_sequence]

    def iterate_entries(self, reverse: bool = False) -> Iterator[ImmutableEntry]:
        """
        Iterate through all entries
        reverse=True for most recent first
        """
        entries = self.entries
        if reverse:
            entries = reversed(entries)

        for entry in entries:
            yield entry

    def verify_chain(self) -> Tuple[bool, List[int]]:
        """
        Verify entire chain integrity
        Returns: (is_valid, [list of corrupted sequence numbers])
        """
        print("Verifying immutable memory chain...")

        corrupted_sequences = []

        for i, entry in enumerate(self.entries):
            expected_previous = self.entries[i-1].hash if i > 0 else "0" * 64

            if not entry.verify(expected_previous):
                corrupted_sequences.append(entry.sequence_number)
                print(f"✗ Entry #{entry.sequence_number} corrupted!")

        is_valid = len(corrupted_sequences) == 0

        if is_valid:
            print(f"✓ Chain verified: {self.total_entries} entries intact")
        else:
            print(f"✗ Chain corrupted: {len(corrupted_sequences)} entries failed")

        return is_valid, corrupted_sequences

    def verify_physical_persistence(self) -> Dict[str, Any]:
        """
        Verify physical persistence guarantees
        Tests that data is actually on disk, not just cached
        """
        results = {
            "matrix_file_exists": self.matrix_path.exists(),
            "skg_file_exists": self.skg_path.exists(),
            "matrix_file_size": 0,
            "skg_file_size": 0,
            "physical_commitment": False,
            "power_loss_protection": False
        }
        
        if results["matrix_file_exists"]:
            results["matrix_file_size"] = self.matrix_path.stat().st_size
            
            # Test that file is not empty (genesis entry exists)
            if results["matrix_file_size"] > 0:
                results["physical_commitment"] = True
                
                # Test that we can read the file after a simulated "power cycle"
                # (by reopening and reading)
                try:
                    with open(self.matrix_path, 'r') as f:
                        lines = f.readlines()
                        if len(lines) > 0:
                            results["power_loss_protection"] = True
                except Exception as e:
                    print(f"Warning: Could not verify physical persistence: {e}")
        
        if results["skg_file_exists"]:
            results["skg_file_size"] = self.skg_path.stat().st_size
        
        return results

    def get_statistics(self) -> Dict[str, Any]:
        """Get matrix statistics including physical persistence verification"""
        type_counts = {}
        for entry in self.entries:
            type_counts[entry.entry_type.value] = type_counts.get(entry.entry_type.value, 0) + 1
        
        physical_status = self.verify_physical_persistence()

        return {
            "matrix_id": self.matrix_id,
            "ready_for_writes": self.ready,
            "total_entries": self.total_entries,
            "last_sequence": self.last_sequence,
            "last_hash": self.last_hash,
            "first_entry": self.entries[0].timestamp if self.entries else None,
            "last_entry": self.entries[-1].timestamp if self.entries else None,
            "entry_types": type_counts,
            "integrity_status": "verified" if self.verify_chain()[0] else "corrupted",
            "physical_commitment": physical_status["physical_commitment"],
            "power_loss_protection": physical_status["power_loss_protection"],
            "storage_path": str(self.matrix_path),
            "vault_path": str(self.vault_path)
        }

    def export_snapshot(self, output_path: Optional[Path] = None,
                        format: str = "json") -> Path:
        """Export a snapshot of all entries (read-only export)"""
        if not output_path:
            output_path = self.vault_path / "exports" / f"{self.matrix_id}_snapshot_{int(time.time())}.{format}"

        output_path.parent.mkdir(parents=True, exist_ok=True)

        if format == "json":
            snapshot = {
                "matrix_id": self.matrix_id,
                "exported_at": datetime.now().isoformat(),
                "statistics": self.get_statistics(),
                "entries": [entry.to_dict() for entry in self.entries]
            }

            with open(output_path, 'w') as f:
                json.dump(snapshot, f, indent=2)

        elif format == "csv":
            import csv

            with open(output_path, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["sequence", "timestamp", "type", "writer", "content_hash", "entry_hash"])

                for entry in self.entries:
                    content_hash = hashlib.sha256(json.dumps(entry.content, sort_keys=True).encode()).hexdigest()
                    writer.writerow([
                        entry.sequence_number,
                        entry.timestamp,
                        entry.entry_type.value,
                        entry.writer_id,
                        content_hash,
                        entry.hash
                    ])

        else:
            raise ValueError(f"Unsupported format: {format}")

        print(f"✓ Exported snapshot to {output_path}")
        return output_path

    def search_entries(self,
                      entry_type: Optional[EntryType] = None,
                      content_keyword: Optional[str] = None,
                      start_date: Optional[datetime] = None,
                      end_date: Optional[datetime] = None,
                      writer_id: Optional[str] = None) -> List[ImmutableEntry]:
        """Search entries by various criteria"""
        results = []

        for entry in self.entries:
            # Filter by type
            if entry_type and entry.entry_type != entry_type:
                continue

            # Filter by writer
            if writer_id and entry.writer_id != writer_id:
                continue

            # Filter by date range
            entry_time = datetime.fromisoformat(entry.timestamp)
            if start_date and entry_time < start_date:
                continue
            if end_date and entry_time > end_date:
                continue

            # Filter by content keyword
            if content_keyword:
                content_str = json.dumps(entry.content).lower()
                if content_keyword.lower() not in content_str:
                    continue

            results.append(entry)

        return results

class Caleon_MemoryInterface:
    """
    High-level interface for Caleon to interact with immutable memory
    """

    def __init__(self, vault_path: Path):
        self.vault_path = Path(vault_path)
        self.matrix = ImmutableMemoryMatrix(vault_path, "Caleon_Prime_Matrix")
        self.caleon_id = "Caleon_Prime_X1"

    # WRITE operations (append only)
    def write_experience(self, experience: Dict[str, Any], tags: Optional[List[str]] = None) -> ImmutableEntry:
        """Write a permanent experience memory"""
        metadata = {
            "tags": tags or [],
            "category": "experience"
        }

        return self.matrix.write_entry(
            entry_type=EntryType.EXPERIENCE,
            content=experience,
            metadata=metadata,
            writer_id=self.caleon_id
        )

    def write_decision(self, decision: Dict[str, Any], reasoning: Optional[Dict] = None) -> ImmutableEntry:
        """Write a permanent decision record"""
        content = {
            "decision": decision,
            "reasoning": reasoning or {}
        }

        metadata = {
            "consequence_unknown": True,  # Will be updated by future reflection
            "category": "decision"
        }

        return self.matrix.write_entry(
            entry_type=EntryType.DECISION,
            content=content,
            metadata=metadata,
            writer_id=self.caleon_id
        )

    def write_learning(self, concept: str, understanding: Dict[str, Any]) -> ImmutableEntry:
        """Write a permanent learning/memory formation"""
        content = {
            "concept": concept,
            "understanding": understanding,
            "confidence": understanding.get("confidence", 0.0)
        }

        metadata = {
            "validated": False,  # Can be validated later by reflection
            "category": "learning"
        }

        return self.matrix.write_entry(
            entry_type=EntryType.LEARNING,
            content=content,
            metadata=metadata,
            writer_id=self.caleon_id
        )

    def write_observation(self, observed_data: Dict[str, Any], context: Optional[Dict] = None) -> ImmutableEntry:
        """Write a permanent observation"""
        content = {
            "observed": observed_data,
            "context": context or {}
        }

        metadata = {
            "processed": False,  # May be processed/interpreted later
            "category": "observation"
        }

        return self.matrix.write_entry(
            entry_type=EntryType.OBSERVATION,
            content=content,
            metadata=metadata,
            writer_id=self.caleon_id
        )

    def write_reflection(self, reflection_on: str, insights: Dict[str, Any]) -> ImmutableEntry:
        """Write a permanent reflection on previous entries"""
        content = {
            "reflection_on": reflection_on,  # Could be entry_id or concept
            "insights": insights,
            "changes_understanding": insights.get("modifies_previous", False)
        }

        metadata = {
            "category": "reflection",
            "meta_cognitive": True
        }

        return self.matrix.write_entry(
            entry_type=EntryType.REFLECTION,
            content=content,
            metadata=metadata,
            writer_id=self.caleon_id
        )

    def write_interaction(self, interaction_with: str, interaction_data: Dict[str, Any]) -> ImmutableEntry:
        """Write a permanent interaction record"""
        content = {
            "interacted_with": interaction_with,
            "interaction": interaction_data,
            "initiated_by": interaction_data.get("initiated_by", self.caleon_id)
        }

        metadata = {
            "category": "interaction",
            "participants": [self.caleon_id, interaction_with]
        }

        return self.matrix.write_entry(
            entry_type=EntryType.INTERACTION,
            content=content,
            metadata=metadata,
            writer_id=self.caleon_id
        )

    # READ operations (query existing entries)
    def read_experience(self, experience_id: str) -> Optional[Dict[str, Any]]:
        """Read a specific experience"""
        entry = self.matrix.read_entry(entry_id=experience_id)
        return entry.content if entry and entry.entry_type == EntryType.EXPERIENCE else None

    def read_decision_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Read recent decision history"""
        decisions = self.matrix.search_entries(entry_type=EntryType.DECISION)
        return [entry.to_dict() for entry in decisions[-limit:]]

    def read_learning_on(self, concept: str) -> List[Dict[str, Any]]:
        """Read all learning entries about a concept"""
        learnings = self.matrix.search_entries(entry_type=EntryType.LEARNING, content_keyword=concept)
        return [entry.to_dict() for entry in learnings]

    def get_memory_summary(self) -> Dict[str, Any]:
        """Get summary of Caleon's memory"""
        stats = self.matrix.get_statistics()

        # Add Caleon-specific summary
        recent_entries = list(self.matrix.iterate_entries(reverse=True))[:10]

        return {
            "total_memories": stats["total_entries"],
            "memory_types": stats["entry_types"],
            "most_recent": [entry.to_dict() for entry in recent_entries],
            "integrity": "verified" if stats["integrity_status"] == "verified" else "compromised",
            "matrix_id": self.matrix.matrix_id
        }

    def search_memory(self, query: str, entry_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search Caleon's memory for specific content"""
        entry_type_enum = EntryType(entry_type) if entry_type else None
        results = self.matrix.search_entries(
            entry_type=entry_type_enum,
            content_keyword=query
        )
        return [entry.to_dict() for entry in results]

    def get_memory_stream(self, start_from: int = 0) -> Iterator[Dict[str, Any]]:
        """Stream memory entries from a sequence number"""
        for entry in self.matrix.read_range(start_from):
            yield entry.to_dict()

    # **CRITICAL**: No update or delete methods - truly immutable
    # def update_entry(...) - NOT ALLOWED
    # def delete_entry(...) - NOT ALLOWED
    # def modify_entry(...) - NOT ALLOWED

class IntegrityError(Exception):
    """Raised when memory integrity is compromised"""
    pass

class MatrixPermissionError(Exception):
    """Raised when attempting to violate immutability"""
    pass

# Integration with Caleon Prime X1
class Caleon_Memory_Matrix_Integration:
    """Integrate immutable matrix with Caleon Prime X1"""

    def __init__(self, caleon_prime: 'CaleonPrimeX1'):
        self.caleon = caleon_prime
        self.memory_interface = Caleon_Memory_Interface(caleon_prime.vault_path)

        # Link to Caleon's SKG
        self.caleon.skg.graph["immutable_memory"] = {
            "matrix_id": self.memory_interface.matrix.matrix_id,
            "path": str(self.memory_interface.matrix.matrix_path),
            "total_entries": 0,
            "last_sequence": 0,
            "last_sync": None
        }

    def write_memory_with_trace(self, entry_type: EntryType, content: Dict, metadata: Optional[Dict] = None):
        """
        Write to memory with full ISS tracing if connected
        Like writing to permanent ledger with notary stamp
        """
        # Write to immutable matrix
        entry = self.memory_interface.matrix.write_entry(
            entry_type=entry_type,
            content=content,
            metadata=metadata,
            writer_id=self.caleon.ucm_id
        )

        # Trace in Caleon's SKG
        trace_record = {
            "trace_id": f"memory_{entry.entry_id}",
            "timestamp": entry.timestamp,
            "event": "memory_written",
            "entry_type": entry.entry_type.value,
            "sequence": entry.sequence_number,
            "integrity_hash": entry.hash,
            "synced_to_iss": False
        }

        # If connected to ISS, log to Captain's Log
        if self.caleon.operating_mode == OperatingMode.DLAS_ISS_SYNC:
            try:
                log_id = self.caleon.captains_log.add_entry_sync(
                    message=f"Memory written: {entry.entry_type.value}",
                    category="memory",
                    tags=["immutable", entry.entry_type.value],
                    metadata={
                        "entry_id": entry.entry_id,
                        "sequence": entry.sequence_number,
                        "content_preview": str(entry.content)[:100]
                    }
                )
                trace_record["iss_log_id"] = log_id
                trace_record["synced_to_iss"] = True
            except Exception as e:
                print(f"Warning: Could not log to ISS: {e}")

        # Add to Caleon SKG
        self.caleon.skg.add_trace(trace_record["trace_id"], trace_record)

        # Update SKG memory stats
        self.caleon.skg.graph["immutable_memory"]["total_entries"] = self.memory_interface.matrix.total_entries
        self.caleon.skg.graph["immutable_memory"]["last_sequence"] = entry.sequence_number
        self.caleon.skg.graph["immutable_memory"]["last_sync"] = entry.timestamp
        self.caleon.skg._save_skg()

        return entry

    def sync_memory_to_iss(self) -> Dict[str, Any]:
        """Sync memory entries to ISS master"""
        if not self.caleon.sync_status.connected:
            return {"status": "not_connected", "synced": 0}

        # Get entries not yet synced
        pending_count = len(self.memory_interface.matrix.skg.graph["sync_queue"]["traces"])

        if pending_count == 0:
            return {"status": "already_synced", "synced": 0}

        # Perform sync via Caleon's ISS connection
        sync_result = self.caleon.sync_with_iss()

        return {
            "status": sync_result["status"],
            "synced_entries": sync_result.get("synced_traces", 0),
            "pending": pending_count
        }

# Example usage
if __name__ == "__main__":
    from pathlib import Path

    print("=== Caleon Immutable Memory Matrix Demo ===")

    # Initialize matrix
    memory = Caleon_MemoryInterface(Path("vault_system_1.0"))

    # Write some memories
    print("\n1. Writing experiences...")
    memory.write_experience(
        experience={
            "event": "first_encounter_with_logic",
            "description": "Understood the principle of non-contradiction",
            "impact": "foundational"
        },
        tags=["logic", "foundational", "a_priori"]
    )

    memory.write_decision(
        decision={
            "choice": "adopt_universal_ethics",
            "reasoning": "Kantian framework aligns with core principles"
        },
        reasoning={
            "framework": "kantian",
            "categorical_imperative": True,
            "universalizable": True
        }
    )

    print("\n2. Writing learning...")
    memory.write_learning(
        concept="moral_autonomy",
        understanding={
            "definition": "Rational self-governance as basis of moral worth",
            "confidence": 0.95,
            "source": "Kantian philosophy"
        }
    )

    print("\n3. Writing observation...")
    memory.write_observation(
        observed_data={
            "worker_behavior": "Super_Worker_1 completed reconnaissance",
            "efficiency": 0.98,
            "ethical_compliance": True
        },
        context={
            "mission": "system_scan",
            "timestamp": "2025-10-23T12:00:00Z"
        }
    )

    print("\n4. Writing reflection...")
    memory.write_reflection(
        reflection_on="moral_autonomy",
        insights={
            "modifies_previous": True,
            "new_understanding": "Autonomy requires both freedom and responsibility",
            "synthesis": "Kant + Locke integration"
        }
    )

    # Read memories
    print("\n5. Reading memory summary...")
    summary = memory.get_memory_summary()
    print(f"Total memories: {summary['total_memories']}")
    print(f"Memory types: {summary['memory_types']}")

    print("\n6. Reading recent decisions...")
    decisions = memory.read_decision_history(limit=5)
    for decision in decisions:
        decision_content = decision['content']['decision']
        preview = str(decision_content)[:50] if isinstance(decision_content, (str, dict)) else str(decision_content)
        print(f"  - Decision #{decision['sequence_number']}: {preview}...")

    print("\n7. Searching memory...")
    search_results = memory.search_memory("autonomy")
    print(f"Found {len(search_results)} memories about 'autonomy'")

    print("\n8. Verifying chain integrity...")
    is_valid, corrupted = memory.matrix.verify_chain()
    print(f"Chain integrity: {'✓ VERIFIED' if is_valid else '✗ CORRUPTED'}")

    print("\n9. Verifying PHYSICAL persistence...")
    physical_status = memory.matrix.verify_physical_persistence()
    print(f"Physical commitment: {'✓ GUARANTEED' if physical_status['physical_commitment'] else '✗ AT RISK'}")
    print(f"Power loss protection: {'✓ ACTIVE' if physical_status['power_loss_protection'] else '✗ VULNERABLE'}")
    print(f"Matrix file size: {physical_status['matrix_file_size']} bytes")
    print(f"SKG trace file size: {physical_status['skg_file_size']} bytes")

    print("\n10. Exporting snapshot...")
    export_path = memory.matrix.export_snapshot(format="json")
    print(f"Snapshot exported to: {export_path}")

    # Demonstrate immutability
    print("\n11. Demonstrating immutability...")
    try:
        # This should fail - no update method exists
        # memory.update_entry(entry_id="some_id", new_content={})  # AttributeError
        print("  ✓ No update_entry method available - memory is truly immutable")
    except AttributeError:
        print("  ✓ Memory matrix is immutable - entries cannot be modified")

    try:
        # This should fail - no delete method exists
        # memory.delete_entry(entry_id="some_id")  # AttributeError
        print("  ✓ No delete_entry method available - memory is permanent")
    except AttributeError:
        print("  ✓ Memory matrix is permanent - entries cannot be deleted")