#!/usr/bin/env python3
"""Legacy compatibility adapter over the generic immutable memory core.

The repository is now model-agnostic. Product-specific cognition, moral-authority
logic, ISS, DLAS, and Prometheus dependencies are intentionally outside the core.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from memory_matrix import ImmutableMemoryMatrix


class CaleonPrimeX1:
    def __init__(self, vault_path: Path | str, ucm_id: Optional[str] = None) -> None:
        self.ucm_id = ucm_id or "caleon-prime-x1"
        self.vault_path = Path(vault_path)
        self.matrix = ImmutableMemoryMatrix(
            storage_root=self.vault_path,
            matrix_id=self.ucm_id,
            namespace="caleon",
        )

    def log(
        self,
        action: str,
        payload: Dict[str, Any],
        *,
        target_module: Optional[str] = None,
    ) -> Dict[str, Any]:
        metadata: Dict[str, Any] = {}
        if target_module:
            metadata["target_module"] = target_module
        return self.matrix.append(
            record_type="interaction",
            content={"action": action, "payload": payload},
            metadata=metadata,
            writer_id=self.ucm_id,
        ).to_dict()

    def get_status(self) -> Dict[str, Any]:
        return self.matrix.statistics()

    def checkpoint(self) -> Dict[str, Any]:
        return self.matrix.checkpoint()

    def verify(self) -> Dict[str, Any]:
        valid, corrupted = self.matrix.verify_chain()
        return {
            "chain_valid": valid,
            "corrupted_sequences": corrupted,
            "total_records": self.matrix.total_records,
            "chain_tip_hash": self.matrix.chain_tip_hash,
        }


__all__ = ["CaleonPrimeX1"]
