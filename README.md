# Caleon Immutable Memory Matrix

**Write Once Read Many (WORM) Memory System for Caleon Prime X1**

A cryptographically secure, physically persistent memory matrix that guarantees "I said it. I meant it. It's done." - preventing self-deception through immutable storage with physical disk commitment.

## 🚀 Features

- **Cryptographic Integrity**: SHA-256 hash chaining prevents tampering
- **Physical Persistence**: `os.fsync()` ensures data commits to disk, survives power loss
- **Automated Self-Check**: Always verifies integrity on startup before accepting writes
- **DLAS Integration**: Connects to Distributed Ledger Authority Service for authoritative timestamps
- **Single Container**: Complete deployment in one Docker container
- **REST API**: FastAPI-based HTTP interface for memory operations

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   FastAPI       │    │  Immutable      │    │   Physical      │
│   REST API      │◄──►│  Memory Matrix  │◄──►│   Storage       │
│                 │    │  (WORM)        │    │   (fsync)       │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                        │                        │
         └────────────────────────┼────────────────────────┘
                                  │
                         ┌─────────────────┐
                         │     DLAS        │
                         │   Integration   │
                         └─────────────────┘
```

## 📦 Single Container Deployment

Everything runs in one Docker container - no complex orchestration required.

### Quick Start

1. **Clone and build:**
   ```bash
   git clone <repository-url>
   cd caleon-memory-matrix
   docker-compose up --build
   ```

2. **API is available at:** `http://localhost:8000`

3. **Health check:** `GET /health`

## 🔧 Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `CALEON_VAULT_PATH` | `/app/data` | Path for memory matrix storage |
| `CALEON_MATRIX_ID` | `Caleon_Immutable_Matrix` | Unique matrix identifier |
| `DLAS_ENDPOINT` | - | DLAS service endpoint URL |
| `PORT` | `8000` | API server port |

### Docker Compose

```yaml
version: '3.8'
services:
  caleon-memory-matrix:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DLAS_ENDPOINT=http://dlasservice:8080
    volumes:
      - ./data:/app/data  # Persistent storage
```

## 📡 API Endpoints

### Health & Status
- `GET /health` - Health check
- `GET /stats` - Matrix statistics
- `GET /verify` - Chain integrity verification

### Memory Operations
- `POST /memory/write` - Write new memory entry
- `GET /memory/read/{entry_id}` - Read entry by ID
- `GET /memory/sequence/{sequence_number}` - Read entry by sequence

### DLAS Integration
- `POST /sync/dlas` - Sync with DLAS service

### Administration
- `POST /admin/self-check` - Manual integrity check

## 💾 Memory Entry Types

- `EXPERIENCE` - General experiences and observations
- `DECISION` - Important decisions made
- `LEARNING` - Lessons learned
- `OBSERVATION` - Environmental observations
- `REFLECTION` - Self-reflections
- `INTERACTION` - Interactions with other entities
- `SYSTEM_EVENT` - System-level events

## 🔐 Security Guarantees

### Cryptographic Integrity
- SHA-256 hash chaining
- Each entry cryptographically links to previous
- Tampering detection through chain verification

### Physical Persistence
- `os.fsync()` ensures data reaches physical disk
- Survives power loss and system crashes
- No OS caching tricks can erase committed memory

### Write Protection
- Automated startup self-check blocks writes until verified
- Manual self-check capability for maintenance
- Integrity errors prevent further operations

## 🧪 Testing

### Write a Memory Entry
```bash
curl -X POST "http://localhost:8000/memory/write" \
  -H "Content-Type: application/json" \
  -d '{
    "entry_type": "DECISION",
    "content": {"decision": "Implement immutable memory"},
    "metadata": {"importance": "critical"}
  }'
```

### Read an Entry
```bash
curl "http://localhost:8000/memory/read/{entry_id}"
```

### Check Health
```bash
curl "http://localhost:8000/health"
```

## 🔗 DLAS Integration

The matrix integrates with DLAS (Distributed Ledger Authority Service) for:

- Authoritative timestamps
- Cross-system memory synchronization
- Audit trail verification
- Multi-instance consistency

Configure DLAS endpoint via `DLAS_ENDPOINT` environment variable.

## 📊 Monitoring

### Health Checks
- Container health checks every 30 seconds
- Automatic restart on failure
- Graceful shutdown handling

### Metrics Available
- Total entries stored
- Chain integrity status
- Physical persistence confirmation
- DLAS sync status

## 🚀 Deployment Options

### Docker Compose (Recommended)
```bash
docker-compose up -d
```

### Docker Run
```bash
docker build -t caleon-memory-matrix .
docker run -p 8000:8000 -v ./data:/app/data caleon-memory-matrix
```

### Kubernetes
Use the provided Docker image in your K8s deployment.

## 🛠️ Development

### Local Development
```bash
pip install -r requirements.txt
python main.py
```

### Testing
```bash
# Run API tests
curl -f http://localhost:8000/health

# Test memory operations
# ... (see testing section above)
```

## 📝 License

Copyright © 2025 Bryan A. Spruk

## 🤝 Contributing

This is a specialized memory system for Caleon Prime X1. Contributions should focus on:
- Security enhancements
- Performance optimizations
- DLAS integration improvements
- Additional memory entry types

## ⚠️ Important Notes

- **Immutable by Design**: Once written, entries cannot be modified or deleted
- **Physical Commitment**: Data is guaranteed on disk, not just OS cache
- **Self-Check Required**: Matrix performs integrity verification on every startup
- **DLAS Recommended**: Use DLAS for production deployments requiring authoritative timestamps

---

**"I said it. I meant it. It's done."** - Caleon Memory Guarantee