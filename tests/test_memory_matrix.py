import json
import tempfile
import unittest
from pathlib import Path

from memory_matrix import GENESIS_HASH, ImmutableMemoryMatrix, IntegrityError


class ImmutableMemoryMatrixTests(unittest.TestCase):
    def test_append_reopen_and_verify(self):
        with tempfile.TemporaryDirectory() as directory:
            matrix = ImmutableMemoryMatrix(directory, "test", "alpha")
            first = matrix.append(
                "decision",
                {"value": 1},
                {"source": "unit-test"},
                writer_id="tester",
            )
            second = matrix.append(
                "observation",
                {"value": 2},
                writer_id="tester",
            )

            self.assertEqual(first.sequence_number, 1)
            self.assertEqual(first.previous_hash, GENESIS_HASH)
            self.assertEqual(second.sequence_number, 2)
            self.assertEqual(second.previous_hash, first.record_hash)

            valid, corrupted = matrix.verify_chain()
            self.assertTrue(valid)
            self.assertEqual(corrupted, [])

            reopened = ImmutableMemoryMatrix(directory, "test", "alpha")
            self.assertEqual(reopened.total_records, 2)
            self.assertEqual(reopened.chain_tip_hash, second.record_hash)
            self.assertEqual(
                reopened.get(sequence_number=1).record_id,
                first.record_id,
            )

    def test_checkpoint_is_anchor_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            matrix = ImmutableMemoryMatrix(directory, "test")
            matrix.append("artifact", {"sha256": "abc"}, writer_id="tester")
            checkpoint = matrix.checkpoint()

            self.assertTrue(checkpoint["chain_valid"])
            self.assertEqual(checkpoint["total_records"], 1)
            self.assertEqual(checkpoint["last_sequence"], 1)
            self.assertEqual(len(checkpoint["chain_tip_hash"]), 64)

    def test_tampering_is_detected_on_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            matrix = ImmutableMemoryMatrix(directory, "test")
            matrix.append("event", {"status": "original"}, writer_id="tester")

            path = Path(directory) / "immutable-memory" / "test.jsonl"
            row = json.loads(path.read_text(encoding="utf-8"))
            row["content"]["status"] = "tampered"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")

            with self.assertRaises(IntegrityError):
                ImmutableMemoryMatrix(directory, "test")


if __name__ == "__main__":
    unittest.main()
