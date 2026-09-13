# Agnostic Immutable Memory Layer

A local-first, model-agnostic template for durable append-only memory, audit evidence, and chain-of-custody records.

This repository began as the **Caleon Immutable Memory Matrix**. The current version separates the memory primitive from any specific assistant, LLM, agent, governance framework, blockchain, cloud service, or product. Caleon-named files remain only as compatibility shims.

## What it does

The canonical core is `memory_matrix.py`. Each record contains a UUID, sequence number, UTC timestamp, namespace, free-form record type, JSON content/metadata, writer identity, previous-record hash, and its own SHA-256 hash.

Records are stored as canonical JSON Lines. On startup the complete chain is replayed and verified before writes are accepted.

### Defensible guarantees

- Append-only public API
- Canonical JSON serialization
- SHA-256 hash chaining
- Sequence continuity
- Durable `flush()` + `os.fsync()` writes
- Full startup verification
- Tamper detection
- Chain-tip checkpoint suitable for optional independent anchoring

This is **tamper-evident durable storage**, not hardware-enforced WORM. `fsync()` improves durability; it does not make an ordinary filesystem physically immutable.

## Design doctrine

1. **Local-first** — no cloud service required.
2. **Model-agnostic** — no LLM or agent framework required.
3. **Integration-agnostic** — no DLAS, ISS, Prometheus, blockchain, vector DB, or vendor required.
4. **Free-form semantics** — record types are strings, not a hard-coded cognitive taxonomy.
5. **Verify before write** — a corrupted chain blocks write readiness.
6. **No silent mutation** — the core exposes append/read, not update/delete.
7. **Portable evidence** — checkpoints can be externally anchored without exposing record contents.

## Repository layout

```text
.
├── memory_matrix.py              # canonical generic memory core
├── main.py                       # optional FastAPI service
├── iss_integration_wrapper.py    # optional generic external-anchor adapter
├── Caleon_Immutable_Matrix.py    # legacy compatibility shim
├── Caleon_Prime_X1.py            # legacy compatibility adapter
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .env.example
├── test-docker.sh
└── tests/
    └── test_memory_matrix.py
```

## Core usage

```python
from memory_matrix import ImmutableMemoryMatrix

matrix = ImmutableMemoryMatrix(
    storage_root="./data",
    matrix_id="primary-memory",
    namespace="default",
)

record = matrix.append(
    record_type="decision",
    content={"decision": "Promote verified memory to the canonical store"},
    metadata={"project": "example"},
    writer_id="example-agent",
)

print(record.record_id)
print(record.record_hash)
print(matrix.checkpoint())
```

Applications define their own ontology above this layer. The core does not decide what a decision, observation, artifact, interaction, checkpoint, or other record type means.

## HTTP service

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Default: `http://127.0.0.1:8000`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | readiness and chain tip |
| POST | `/records` | append a record |
| GET | `/records/{record_id}` | read by UUID |
| GET | `/sequence/{sequence_number}` | read by sequence |
| GET | `/records` | list/filter |
| GET | `/verify` | verify complete chain |
| GET | `/stats` | implementation/status details |
| GET | `/checkpoint` | external-anchor payload |
| POST | `/admin/self-check` | reload and verify from disk |

Legacy `/memory/...` aliases remain available during migration.

## Chain-of-custody model

```text
canonical(record N fields)
        |
      SHA-256
        |
  record_hash(N)
        |
        +----------------------+
                               |
previous_hash(N+1) <-----------+
```

The first record points to 64 zeroes. Every later record points to the immediately preceding record hash.

The verifier checks sequence continuity, previous-hash continuity, deterministic re-hash equality, and duplicate record identifiers.

## External anchoring

`GET /checkpoint` returns the matrix ID, record count, last sequence, chain-tip hash, verification status, and verification timestamp. That payload can be independently timestamped or anchored without sending the underlying memory contents.

`iss_integration_wrapper.py` now contains a generic `AnchorAdapter` protocol plus local/no-op and HTTP examples. No external authority is mandatory.

## Security boundary

This template intentionally does **not** implement authentication, tenant authorization, secrets management, encryption-key custody, semantic retrieval, embeddings/vector search, retention policy, consensus, distributed replication, or multi-process write coordination. Those are higher layers and should remain replaceable.

If confidentiality is required, encrypt sensitive content before append or place authenticated encryption directly above the matrix. Hashing is not encryption.

## Concurrency

The core is thread-safe for one Python process. If multiple processes may write the same matrix file, use a single-writer service or add process/distributed locking at the deployment boundary.

## Configuration

```text
IMMUTABLE_MEMORY_PATH=./data
IMMUTABLE_MEMORY_ID=immutable-memory
IMMUTABLE_MEMORY_NAMESPACE=default
HOST=127.0.0.1
PORT=8000
IMMUTABLE_MEMORY_CORS_ORIGINS=
```

Legacy `CALEON_VAULT_PATH` and `CALEON_MATRIX_ID` are accepted as migration fallbacks. CORS is disabled unless explicit origins are configured.

## Tests

```bash
python -m unittest discover -s tests -v
chmod +x test-docker.sh
./test-docker.sh
```

## Docker

```bash
docker build -t agnostic-immutable-memory .
docker run --rm -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" agnostic-immutable-memory
```

The container runs as a non-root user.

## Compatibility

Historical imports remain available:

```python
from Caleon_Immutable_Matrix import ImmutableMemoryMatrix
from Caleon_Prime_X1 import CaleonPrimeX1
```

New integrations should use:

```python
from memory_matrix import ImmutableMemoryMatrix
```

The old Caleon-specific cognition, moral-authority, DLAS/ISS, Prometheus, VisiData, and product-bound behavior is no longer part of the memory core.

## Intended role

This repository is a **memory substrate template**, not an AI personality and not an application. Systems above it decide what deserves memory, who may read it, whether it is encrypted, whether it is semantically indexed, and whether its checkpoint is anchored externally.

The matrix answers one narrower question:

> What exactly was committed, in what order, and has the committed chain changed?

Original architecture and implementation lineage: **Bryan A. Spruk**.
