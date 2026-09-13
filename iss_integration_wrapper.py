#!/usr/bin/env python3
"""Optional external anchoring adapter.

The memory layer does not require an external authority. This module provides
a generic protocol plus local/no-op and JSON-over-HTTP examples.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol
from urllib.request import Request, urlopen


class AnchorAdapter(Protocol):
    def publish(self, checkpoint: Dict[str, Any]) -> Dict[str, Any]:
        """Publish a checkpoint and return adapter-specific evidence."""


@dataclass
class NullAnchorAdapter:
    name: str = "local-only"

    def publish(self, checkpoint: Dict[str, Any]) -> Dict[str, Any]:
        return {"published": False, "adapter": self.name, "checkpoint": checkpoint}


@dataclass
class HttpAnchorAdapter:
    endpoint: str
    authorization: Optional[str] = None
    timeout_seconds: float = 5.0

    def publish(self, checkpoint: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(checkpoint, separators=(",", ":")).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.authorization:
            headers["Authorization"] = self.authorization

        request = Request(self.endpoint, data=body, headers=headers, method="POST")
        with urlopen(request, timeout=self.timeout_seconds) as response:
            raw = response.read().decode("utf-8")
            try:
                payload = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                payload = {"raw_response": raw}
            return {
                "published": 200 <= response.status < 300,
                "status_code": response.status,
                "response": payload,
            }


CaleonISSWrapper = HttpAnchorAdapter

__all__ = ["AnchorAdapter", "NullAnchorAdapter", "HttpAnchorAdapter", "CaleonISSWrapper"]
