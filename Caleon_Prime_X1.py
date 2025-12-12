#!/usr/bin/env python3
# vault_system_1.0/ucm/Caleon_Prime_X1.py
"""
Caleon Prime X1 - Dual-Core UCM Module with ISS Sync
Author: Bryan A. Spruk
Implements: UCM standalone mode + DLAS/ISS sync mode
Integration: Master ISS module in DALS as authoritative time/sequence source
"""

import json
import hashlib
import time
import uuid
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import requests

# Import ISS module components
try:
    from iss_module import ISS, CaptainLog, get_stardate
    from iss_module.core.utils import current_timecodes
    ISS_AVAILABLE = True
except ImportError:
    ISS_AVAILABLE = False
    print("WARNING: ISS module not available. Sync functionality disabled.")

class OperatingMode(Enum):
    """Dual operating modes for Caleon Prime X1"""
    UCM_STANDALONE = "ucm_standalone"  # One-on-one module connections
    DLAS_ISS_SYNC = "dlas_iss_sync"      # Synced to master ISS in DALS

@dataclass
class SyncStatus:
    """ISS sync state tracking"""
    connected: bool = False
    master_iss_url: Optional[str] = None
    master_iss_id: Optional[str] = None
    last_sync_timestamp: Optional[str] = None
    clock_drift_ms: float = 0.0
    sync_interval_seconds: int = 30
    transactions_pending_sync: List[str] = field(default_factory=list)
    traces_pending_sync: List[str] = field(default_factory=list)

@dataclass
class TransactionRecord:
    """Unified transaction record for both UCM and ISS"""
    transaction_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    stardate: Optional[str] = None
    source_module: str = "Caleon_Prime_X1"
    target_module: Optional[str] = None
    action: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)
    trace_id: str = ""
    correlation_id: str = ""
    synced_to_iss: bool = False
    iss_confirmation_id: Optional[str] = None
    hash: Optional[str] = None
    
    def __post_init__(self):
        if not self.hash:
            content = f"{self.transaction_id}{self.timestamp}{json.dumps(self.payload, sort_keys=True)}"
            self.hash = hashlib.sha256(content.encode()).hexdigest()

class SKG_UCM_Core:
    """Structured Knowledge Graph for Caleon Prime X1 state management"""
    def __init__(self, vault_path: Path, ucm_id: str):
        self.vault_path = vault_path
        self.skg_path = vault_path / "skg" / "ucm" / f"{ucm_id}.json"
        self.skg_path.parent.mkdir(parents=True, exist_ok=True)
        self.ucm_id = ucm_id
        
        self.graph = self._load_or_initialize_skg()
    
    def _load_or_initialize_skg(self) -> Dict[str, Any]:
        """Load existing SKG or initialize new one"""
        if self.skg_path.exists():
            with open(self.skg_path, 'r') as f:
                return json.load(f)
        
        # Initialize new SKG
        initial_skg = {
            "ucm_id": self.ucm_id,
            "core_version": "1.0.0",
            "operating_mode": OperatingMode.UCM_STANDALONE.value,
            "timestamp_created": datetime.now().isoformat(),
            "iss_sync": {
                "connected": False,
                "master_iss_id": None,
                "last_sync": None,
                "clock_drift_ms": 0
            },
            "transaction_index": {},  # tx_id -> transaction record
            "trace_index": {},        # trace_id -> trace record
            "module_registry": {},    # connected modules
            "integrity_hashes": {},   # verification hashes
            "sync_queue": {
                "transactions": [],
                "traces": []
            }
        }
        
        self._save_skg(initial_skg)
        return initial_skg
    
    def _save_skg(self, data: Optional[Dict] = None):
        """Persist SKG to vault"""
        data = data or self.graph
        with open(self.skg_path, 'w') as f:
            json.dump(data, f, indent=2)
    
    def add_transaction(self, tx: TransactionRecord):
        """Add transaction to SKG index"""
        tx_dict = tx.__dict__
        self.graph["transaction_index"][tx.transaction_id] = tx_dict
        
        # Add to sync queue if not synced
        if not tx.synced_to_iss:
            self.graph["sync_queue"]["transactions"].append(tx.transaction_id)
        
        self._save_skg()
    
    def add_trace(self, trace_id: str, trace_data: Dict):
        """Add trace record to SKG"""
        self.graph["trace_index"][trace_id] = trace_data
        
        # Add to sync queue if not synced
        if not trace_data.get("synced_to_iss", False):
            self.graph["sync_queue"]["traces"].append(trace_id)
        
        self._save_skg()
    
    def update_sync_status(self, sync_status: SyncStatus):
        """Update ISS sync state"""
        self.graph["iss_sync"] = {
            "connected": sync_status.connected,
            "master_iss_id": sync_status.master_iss_id,
            "last_sync": sync_status.last_sync_timestamp,
            "clock_drift_ms": sync_status.clock_drift_ms
        }
        self.graph["operating_mode"] = OperatingMode.DLAS_ISS_SYNC.value if sync_status.connected else OperatingMode.UCM_STANDALONE.value
        self._save_skg()
    
    def get_pending_sync(self) -> Tuple[List[str], List[str]]:
        """Get pending transactions and traces for sync"""
        return (
            self.graph["sync_queue"]["transactions"].copy(),
            self.graph["sync_queue"]["traces"].copy()
        )
    
    def mark_synced(self, tx_ids: List[str], trace_ids: List[str]):
        """Mark transactions/traces as synced to ISS"""
        for tx_id in tx_ids:
            if tx_id in self.graph["transaction_index"]:
                self.graph["transaction_index"][tx_id]["synced_to_iss"] = True
                if tx_id in self.graph["sync_queue"]["transactions"]:
                    self.graph["sync_queue"]["transactions"].remove(tx_id)
        
        for trace_id in trace_ids:
            if trace_id in self.graph["trace_index"]:
                self.graph["trace_index"][trace_id]["synced_to_iss"] = True
                if trace_id in self.graph["sync_queue"]["traces"]:
                    self.graph["sync_queue"]["traces"].remove(trace_id)
        
        self._save_skg()

class CaleonPrimeX1:
    """Dual-Core UCM Module with ISS Sync Capability"""
    
    def __init__(self, vault_path: Path, ucm_id: Optional[str] = None):
        self.ucm_id = ucm_id or f"Caleon_Prime_X1_{uuid.uuid4().hex[:8]}"
        self.vault_path = Path(vault_path)
        self.vault_path.mkdir(parents=True, exist_ok=True)
        
        # Core components
        self.skg = SKG_UCM_Core(self.vault_path, self.ucm_id)
        self.operating_mode = OperatingMode.UCM_STANDALONE
        self.sync_status = SyncStatus()
        
        # ISS integration
        self.iss_client: Optional[ISS] = None
        self.captains_log: Optional[CaptainLog] = None
        
        # Local timestamping (when in UCM mode)
        self.local_clock_offset = 0.0
        
        # Initialize components
        self._initialize_components()
        
        # Transaction sequence (local when not synced)
        self.local_sequence = 0
    
    def _initialize_components(self):
        """Initialize ISS components if available"""
        if ISS_AVAILABLE:
            self.iss_client = ISS()
            self.captains_log = CaptainLog()
            print(f"Caleon Prime X1 initialized with ISS support: {self.ucm_id}")
        else:
            print(f"Caleon Prime X1 initialized in standalone mode: {self.ucm_id}")
    
    def connect_to_dlas(self, master_iss_url: str, master_iss_id: str) -> bool:
        """
        Connect to DLAS and sync with master ISS
        Like phone connecting to network time
        """
        print(f"Connecting to DLAS master ISS at {master_iss_url}...")
        
        try:
            # Test connection to master ISS
            response = requests.get(f"{master_iss_url}/health", timeout=5)
            if response.status_code != 200:
                raise ConnectionError("Master ISS not responding")
            
            # Initialize ISS sync
            self.sync_status.connected = True
            self.sync_status.master_iss_url = master_iss_url
            self.sync_status.master_iss_id = master_iss_id
            
            # Perform initial sync (like phone getting network time)
            self._perform_initial_sync()
            
            # Update operating mode
            self.operating_mode = OperatingMode.DLAS_ISS_SYNC
            self.skg.update_sync_status(self.sync_status)
            
            print(f"✓ Synced with master ISS: {master_iss_id}")
            print(f"✓ Operating mode: {self.operating_mode.value}")
            
            return True
            
        except Exception as e:
            print(f"✗ Failed to connect to DLAS/ISS: {e}")
            self.operating_mode = OperatingMode.UCM_STANDALONE
            return False
    
    def disconnect_from_dlas(self):
        """Disconnect from DLAS and return to UCM standalone mode"""
        print("Disconnecting from DLAS, returning to UCM standalone mode...")
        self.sync_status.connected = False
        self.operating_mode = OperatingMode.UCM_STANDALONE
        self.skg.update_sync_status(self.sync_status)
        
        # Clear ISS client (will use local timing)
        self.iss_client = None
    
    def _perform_initial_sync(self):
        """Initial sync with master ISS - get authoritative time and sequence"""
        if not ISS_AVAILABLE or not self.sync_status.connected:
            return
        
        try:
            # Get master ISS status
            response = requests.get(
                f"{self.sync_status.master_iss_url}/api/v1/status",
                timeout=5
            )
            iss_status = response.json()
            
            # Calculate clock drift
            local_time = datetime.now().timestamp()
            iss_time = datetime.fromisoformat(iss_status["current_timestamp"]).timestamp()
            self.sync_status.clock_drift_ms = (local_time - iss_time) * 1000
            
            # Get authoritative timestamp
            timecodes = current_timecodes()
            self.sync_status.last_sync_timestamp = timecodes["iso_timestamp"]
            
            print(f"  Clock drift: {self.sync_status.clock_drift_ms:.2f}ms")
            print(f"  Sync timestamp: {self.sync_status.last_sync_timestamp}")
            
        except Exception as e:
            print(f"  Sync warning: {e}")
    
    def _get_authoritative_timestamp(self) -> Tuple[str, str, str]:
        """
        Get timestamp from ISS if connected, otherwise use local
        Returns: (iso_timestamp, stardate, sequence_id)
        """
        if self.operating_mode == OperatingMode.DLAS_ISS_SYNC and ISS_AVAILABLE:
            # Use ISS authoritative time
            timecodes = current_timecodes()
            timestamp = timecodes["iso_timestamp"]
            stardate = get_stardate()
            
            # Get sequence from ISS if possible
            try:
                response = requests.post(
                    f"{self.sync_status.master_iss_url}/api/v1/sequence/next",
                    json={"source": self.ucm_id},
                    timeout=2
                )
                sequence = response.json().get("sequence_id")
            except:
                sequence = f"iss_fallback_{uuid.uuid4().hex[:8]}"
        
        else:
            # Use local clock (UCM standalone mode)
            timestamp = datetime.now().isoformat()
            stardate = f"local_{int(time.time())}"
            self.local_sequence += 1
            sequence = f"{self.ucm_id}_seq_{self.local_sequence}"
        
        return timestamp, stardate, sequence
    
    def _log_transaction(self, action: str, payload: Dict, target_module: Optional[str] = None) -> TransactionRecord:
        """
        Log transaction with proper timestamping and tracing
        This is the core method that ensures every action is recorded
        """
        # Get authoritative timestamp
        timestamp, stardate, sequence = self._get_authoritative_timestamp()
        
        # Create transaction record
        tx = TransactionRecord(
            timestamp=timestamp,
            stardate=stardate,
            source_module=self.ucm_id,
            target_module=target_module,
            action=action,
            payload=payload,
            trace_id=f"trace_{sequence}",
            correlation_id=f"corr_{self.ucm_id}_{int(time.time())}"
        )
        
        # Add to SKG (with sync queue if needed)
        self.skg.add_transaction(tx)
        
        # Log to Captain's Log if ISS available
        if self.captains_log and self.operating_mode == OperatingMode.DLAS_ISS_SYNC:
            try:
                log_id = self.captains_log.add_entry_sync(
                    message=f"UCM Transaction: {action}",
                    category="ucm_transaction",
                    tags=[self.ucm_id, action],
                    metadata={
                        "transaction_id": tx.transaction_id,
                        "target_module": target_module,
                        "payload_hash": tx.hash[:16]
                    }
                )
                tx.iss_confirmation_id = log_id
                tx.synced_to_iss = True
                
                # Update SKG to mark as synced
                self.skg.mark_synced([tx.transaction_id], [])
                
            except Exception as e:
                print(f"Warning: Could not log to ISS Captain's Log: {e}")
        
        return tx
    
    def feed_logic_seeds(self, logic_engine) -> Dict[str, Any]:
        """
        Feed logic seeds to modules - with full transaction logging
        Improved version with ISS integration
        """
        print(f"Feeding logic seeds from {self.ucm_id}...")
        
        # Log the transaction
        tx = self._log_transaction(
            action="feed_logic_seeds",
            payload={
                "logic_type": logic_engine.logic_seed.get("logic_type", "unknown"),
                "seed_count": len(logic_engine.logic_seed.get("entries", [])),
                "source_vault": logic_engine.logic_seed.get("vault_id", "unknown")
            },
            target_module="cognitive_modules"
        )
        
        # Core logic feeding (simulate module connections)
        ucm_response = {
            "feed_id": tx.transaction_id,
            "logic_type": logic_engine.logic_seed["logic_type"],
            "seed_count": len(logic_engine.logic_seed["entries"]),
            "ucm_response": "seeds_integrated",
            "timestamp": tx.timestamp,
            "stardate": tx.stardate,
            "trace_id": tx.trace_id
        }
        
        # Create trace record
        trace_record = {
            "trace_id": tx.trace_id,
            "root_transaction_id": tx.transaction_id,
            "timestamp": tx.timestamp,
            "event": "logic_seeds_distributed",
            "details": ucm_response,
            "synced_to_iss": tx.synced_to_iss
        }
        self.skg.add_trace(tx.trace_id, trace_record)
        
        return ucm_response
    
    def query_moral_authority(self, dilemma: Dict) -> Dict[str, Any]:
        """
        Query moral authority - with ethical trace logging
        """
        print(f"Querying moral authority: {dilemma.get('scenario', 'unknown')}...")
        
        # Log the query transaction
        tx = self._log_transaction(
            action="query_moral_authority",
            payload=dilemma,
            target_module="caleon_core"
        )
        
        # Consult internal ethical framework (must align with Caleon Core)
        verdict = self._internal_ethical_deliberation(dilemma)
        
        # Create response with trace
        response = {
            "verdict": verdict["verdict"],
            "principle": "house_unified",
            "rationale": "A house divided against itself cannot stand",
            "approved": verdict["approved"],
            "transaction_id": tx.transaction_id,
            "trace_id": tx.trace_id,
            "timestamp": tx.timestamp
        }
        
        # Log trace
        trace_record = {
            "trace_id": tx.trace_id,
            "root_transaction_id": tx.transaction_id,
            "timestamp": tx.timestamp,
            "event": "ethical_query_processed",
            "details": response,
            "synced_to_iss": tx.synced_to_iss
        }
        self.skg.add_trace(tx.trace_id, trace_record)
        
        return response
    
    def _internal_ethical_deliberation(self, dilemma: Dict) -> Dict:
        """Internal ethical deliberation (must match Caleon Core standards)"""
        # House divided principle - must be unified
        respects_autonomy = dilemma.get("respects_autonomy", False)
        universalizable = dilemma.get("universalizable", True)
        no_internal_conflict = dilemma.get("no_internal_conflict", True)
        
        approved = respects_autonomy and universalizable and no_internal_conflict
        
        return {
            "verdict": "approved" if approved else "rejected",
            "approved": approved,
            "checks": {
                "respects_autonomy": respects_autonomy,
                "universalizable": universalizable,
                "no_internal_conflict": no_internal_conflict
            }
        }
    
    def sync_with_iss(self) -> Dict[str, Any]:
        """
        Periodic sync with master ISS
        Like phone periodically syncing with network time
        """
        if not self.sync_status.connected:
            return {
                "status": "not_connected",
                "message": "Not connected to DLAS/ISS"
            }
        
        print(f"Syncing with ISS... (pending: {len(self.skg.graph['sync_queue']['transactions'])} txs)")
        
        # Get pending items
        pending_txs, pending_traces = self.skg.get_pending_sync()
        
        if not pending_txs and not pending_traces:
            return {
                "status": "synced",
                "message": "Nothing to sync"
            }
        
        try:
            # Send batch sync request to ISS
            sync_payload = {
                "source_ucm": self.ucm_id,
                "transactions": [self.skg.graph["transaction_index"][tx_id] for tx_id in pending_txs],
                "traces": [self.skg.graph["trace_index"][trace_id] for trace_id in pending_traces],
                "sync_timestamp": datetime.now().isoformat()
            }
            
            response = requests.post(
                f"{self.sync_status.master_iss_url}/api/v1/vault/batch",
                json=sync_payload,
                timeout=10
            )
            
            if response.status_code == 200:
                iss_response = response.json()
                
                # Mark as synced in SKG
                self.skg.mark_synced(pending_txs, pending_traces)
                
                # Update sync timestamp
                self.sync_status.last_sync_timestamp = datetime.now().isoformat()
                self.skg.update_sync_status(self.sync_status)
                
                return {
                    "status": "sync_success",
                    "synced_transactions": len(pending_txs),
                    "synced_traces": len(pending_traces),
                    "iss_response": iss_response
                }
            else:
                raise Exception(f"ISS sync failed: {response.status_code}")
        
        except Exception as e:
            print(f"Sync error: {e}")
            return {
                "status": "sync_failed",
                "error": str(e),
                "pending_transactions": len(pending_txs),
                "pending_traces": len(pending_traces)
            }
    
    def connect_module(self, module_id: str, module_type: str, connection_params: Dict) -> Dict:
        """Connect to another module in one-on-one UCM mode"""
        print(f"UCM connecting to module: {module_id} ({module_type})")
        
        # Log connection transaction
        tx = self._log_transaction(
            action="module_connect",
            payload={
                "module_id": module_id,
                "module_type": module_type,
                "connection_params": connection_params
            },
            target_module=module_id
        )
        
        # Register module in SKG
        self.skg.graph["module_registry"][module_id] = {
            "module_type": module_type,
            "connected_at": tx.timestamp,
            "connection_params": connection_params,
            "active": True,
            "last_interaction": tx.timestamp
        }
        self.skg._save_skg()
        
        return {
            "status": "connected",
            "module_id": module_id,
            "ucm_id": self.ucm_id,
            "transaction_id": tx.transaction_id,
            "timestamp": tx.timestamp,
            "trace_id": tx.trace_id,
            "mode": self.operating_mode.value
        }
    
    def get_status(self) -> Dict[str, Any]:
        """Get comprehensive UCM status"""
        pending_txs, pending_traces = self.skg.get_pending_sync()
        
        return {
            "ucm_id": self.ucm_id,
            "operating_mode": self.operating_mode.value,
            "iss_sync": {
                "connected": self.sync_status.connected,
                "master_iss_id": self.sync_status.master_iss_id,
                "clock_drift_ms": self.sync_status.clock_drift_ms,
                "last_sync": self.sync_status.last_sync_timestamp,
                "pending_sync": {
                    "transactions": len(pending_txs),
                    "traces": len(pending_traces)
                }
            },
            "transaction_count": len(self.skg.graph["transaction_index"]),
            "trace_count": len(self.skg.graph["trace_index"]),
            "connected_modules": len(self.skg.graph["module_registry"]),
            "skg_path": str(self.skg.skg_path),
            "ethical_alignment": "caleon_core_standard",
            "house_principle": "unified"
        }

class UCMDualCoreManager:
    """
    Manager for dual-core operation
    Like a phone managing its own clock vs network clock
    """
    def __init__(self, vault_path: Path):
        self.vault_path = Path(vault_path)
        self.primary_core = CaleonPrimeX1(self.vault_path, "Caleon_Prime_X1_Primary")
        self.secondary_core = CaleonPrimeX1(self.vault_path, "Caleon_Prime_X1_Secondary")
        self.sync_redundancy = True
    
    def deploy_to_dlas(self, master_iss_url: str, master_iss_id: str) -> Dict:
        """Deploy both cores to DLAS with ISS sync"""
        print("Deploying Caleon Prime X1 Dual Core to DLAS...")
        
        primary_connected = self.primary_core.connect_to_dlas(master_iss_url, master_iss_id)
        secondary_connected = self.secondary_core.connect_to_dlas(master_iss_url, master_iss_id)
        
        if primary_connected and secondary_connected:
            print("✓ Dual cores deployed and synced with ISS")
            return {
                "status": "deployed",
                "primary_core": self.primary_core.ucm_id,
                "secondary_core": self.secondary_core.ucm_id,
                "iss_id": master_iss_id,
                "sync_mode": "dual_core_redundant"
            }
        else:
            print("✗ Deployment failed - falling back to UCM mode")
            return {
                "status": "failed",
                "primary_connected": primary_connected,
                "secondary_connected": secondary_connected
            }
    
    def periodic_sync(self):
        """Periodic sync of both cores (like phone checking network time)"""
        print("Running periodic ISS sync for dual cores...")
        
        primary_sync = self.primary_core.sync_with_iss()
        secondary_sync = self.secondary_core.sync_with_iss()
        
        return {
            "primary_core_sync": primary_sync,
            "secondary_core_sync": secondary_sync,
            "timestamp": datetime.now().isoformat()
        }
    
    def get_combined_status(self) -> Dict:
        """Get status of both cores"""
        return {
            "primary_core": self.primary_core.get_status(),
            "secondary_core": self.secondary_core.get_status(),
            "sync_redundancy": self.sync_redundancy,
            "manager_timestamp": datetime.now().isoformat()
        }

def initialize_dlas_connection(vault_path: Path, master_iss_url: str, master_iss_id: str):
    """
    Factory function to initialize Caleon Prime X1 in DLAS mode
    Like connecting phone to network for the first time
    """
    print("Initializing Caleon Prime X1 DLAS connection...")
    
    # Initialize dual core manager
    manager = UCMDualCoreManager(vault_path)
    
    # Deploy to DLAS
    deployment = manager.deploy_to_dlas(master_iss_url, master_iss_id)
    
    if deployment["status"] == "deployed":
        print("Caleon Prime X1 operational in DLAS mode")
        return manager
    
    print("Falling back to UCM standalone mode")
    return manager

if __name__ == "__main__":
    # Example usage
    vault_path = Path("vault_system_1.0")
    
    # Initialize UCM
    ucm = CaleonPrimeX1(vault_path)
    
    # Example: UCM standalone mode (one-on-one connections)
    print("=== UCM Standalone Mode Example ===")
    ucm.connect_module("Super_Worker_001", "recon_worker", {"mission": "system_scan"})
    
    # Example: Connect to DLAS
    print("\n=== DLAS Connection Example ===")
    ucm.connect_to_dlas(
        master_iss_url="http://dals-iss:8003",
        master_iss_id="ISS_Master_DALS_001"
    )
    
    # Example: Sync (like phone checking network time)
    print("\n=== Periodic Sync Example ===")
    sync_result = ucm.sync_with_iss()
    print(f"Sync result: {sync_result['status']}")
    
    # Final status
    print("\n=== Final Status ===")
    print(json.dumps(ucm.get_status(), indent=2))