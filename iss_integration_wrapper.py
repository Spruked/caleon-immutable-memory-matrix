#!/usr/bin/env python3
# vault_system_1.0/ucm/iss_integration_wrapper.py
"""
ISS Integration Wrapper - Direct integration with ISS Module features
"""

import time
from pathlib import Path
from iss_module.prometheus_integration import PrometheusISS
from iss_module.captain_mode.exporters import Exporters
from iss_module.captain_mode.vd_wrapper import VisiDataWrapper
import pandas as pd

# Import from the main module
from .Caleon_Prime_X1 import CaleonPrimeX1, ISS_AVAILABLE

class CaleonISSWrapper:
    """Wrapper for direct ISS module integration"""
    
    def __init__(self, caleon_prime: 'CaleonPrimeX1'):
        self.caleon = caleon_prime
        self.iss_service = None
        
        if ISS_AVAILABLE and caleon_prime.sync_status.connected:
            self.iss_service = PrometheusISS(f"caleon-{caleon_prime.ucm_id}")
    
    def export_ucm_vault(self, export_format: str = "csv") -> str:
        """Export UCM transaction vault using ISS exporters"""
        if not self.iss_service:
            raise RuntimeError("ISS service not available")
        
        # Get all transactions from SKG
        transactions = list(self.caleon.skg.graph["transaction_index"].values())
        
        if export_format == "csv":
            # Use ISS Exporters
            export_path = self.caleon.vault_path / "exports" / f"ucm_export_{int(time.time())}.csv"
            export_path.parent.mkdir(exist_ok=True)
            
            # Convert to DataFrame for VisiData/Export
            df = pd.DataFrame(transactions)
            Exporters.to_csv_sync(df, str(export_path))
            
            return str(export_path)
        
        elif export_format == "json":
            export_path = self.caleon.vault_path / "exports" / f"ucm_export_{int(time.time())}.json"
            Exporters.to_json_sync(transactions, str(export_path))
            return str(export_path)
        
        else:
            raise ValueError(f"Unsupported format: {export_format}")
    
    def analyze_with_visidata(self):
        """Launch VisiData analysis of UCM logs"""
        if not ISS_AVAILABLE:
            raise RuntimeError("ISS VisiData not available")
        
        transactions = list(self.caleon.skg.graph["transaction_index"].values())
        vd_wrapper = VisiDataWrapper()
        
        # Launch interactive analysis
        vd_wrapper.view_log_entries(transactions, format_type='json')
    
    def create_prometheus_iss_app(self):
        """Create Prometheus Prime compatible ISS app for Caleon"""
        if not self.iss_service:
            raise RuntimeError("ISS service not available")
        
        app = self.iss_service.create_prometheus_iss_app("caleon-ucm")
        
        # Add Caleon-specific endpoints
        @app.post("/api/v1/ucm/query")
        async def ucm_query(request: dict):
            """UCM-specific query endpoint"""
            action = request.get("action")
            
            if action == "moral_authority":
                dilemma = request.get("dilemma", {})
                result = self.caleon.query_moral_authority(dilemma)
                return result
            
            elif action == "sync_status":
                return self.caleon.get_status()
            
            else:
                return {"error": "Unknown action"}
        
        return app

def initialize_full_integration(vault_path: Path, iss_master_url: str):
    """Initialize complete Caleon + ISS integration"""
    
    # Initialize Caleon Prime X1
    caleon = CaleonPrimeX1(vault_path)
    
    # Connect to DLAS/ISS
    caleon.connect_to_dlas(iss_master_url, "ISS_Master_DALS")
    
    # Create wrapper
    wrapper = CaleonISSWrapper(caleon)
    
    # Export initial state
    export_path = wrapper.export_ucm_vault("csv")
    print(f"Initial UCM vault exported to: {export_path}")
    
    return caleon, wrapper

# Prometheus Prime Integration Example
"""
# In Prometheus Prime API Gateway:

from vault_system_1.0.ucm.iss_integration_wrapper import initialize_full_integration

# Initialize Caleon + ISS
caleon_ucm, iss_wrapper = initialize_full_integration(
    vault_path=Path("vault_system_1.0"),
    iss_master_url="http://dals-iss:8003"
)

# Create integrated app
app = iss_wrapper.create_prometheus_iss_app()

@app.post("/api/v1/reason")
async def reasoning_endpoint(request: Request):
    # Get moral authority from Caleon
    dilemma = await request.json()
    
    # Log transaction via ISS
    caleon_ucm._log_transaction(
        action="prometheus_reasoning",
        payload=dilemma,
        target_module="prometheus_prime"
    )
    
    # Query moral authority
    moral_response = caleon_ucm.query_moral_authority(dilemma)
    
    # Sync with ISS
    caleon_ucm.sync_with_iss()
    
    return moral_response
"""