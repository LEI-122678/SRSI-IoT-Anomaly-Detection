"""Static checks for the academic planning increment."""
import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/experiments"
CONFIG = ROOT / "configs/phase_5d2_minimal_plan.json"

class AcademicAuditTests(unittest.TestCase):
    def test_planned_design_requires_separate_authorization(self):
        plan = json.loads(CONFIG.read_bytes())
        self.assertEqual(plan["status"], "proposed-not-authorized")
        train, inference = plan["training"], plan["inference"]
        pairs = len(train["models"]) * len(train["seeds"])
        self.assertEqual(train["local_runs"], pairs * train["clients"])
        self.assertEqual(train["centralized_runs"], pairs)
        self.assertEqual(train["reused_fedavg_runs"], pairs)
        self.assertFalse(train["reserved_ip_evaluation"])
        self.assertEqual(inference["batches"], [1, 32])
        self.assertEqual(inference["window_shape"], [5, 6])
        self.assertEqual(len(inference["models"]) * len(inference["batches"]) *
                         inference["process_repetitions"], 18)
        self.assertIn("no checkpoints", inference["model_weights"])

    def test_documents_and_vector_diagram_present(self):
        audit = (DOCS / "phase-5d-academic-objective-audit.md").read_text(encoding="utf-8")
        for state in ("Cumprido no âmbito experimental definido", "Parcialmente cumprido",
                      "Não avaliado", "Evidência insuficiente", "Dependente de autorização"):
            self.assertIn(state, audit)
        for name in ("final-iot-architecture-proposal.md", "phase-5d2-minimal-evaluation-plan.md",
                     "final-academic-objective-matrix.md"):
            self.assertTrue((DOCS / name).is_file())
        matrix = (DOCS / "final-academic-objective-matrix.md").read_text(encoding="utf-8")
        disclosure = next(line for line in matrix.splitlines()
                          if line.startswith("| Divulgar métricas reais restritas"))
        self.assertIn("| Parcialmente cumprido |", disclosure)
        for identifier in ("A06", "B07", "B03"):
            self.assertIn(identifier, disclosure)
        self.assertTrue((DOCS / "figures/final-iot-architecture.pdf").read_bytes().startswith(b"%PDF-"))

    def test_review_uses_standard_sha256_for_every_file(self):
        manifest = ROOT / "REVIEW_SHA256.json"
        if not manifest.is_file():
            self.skipTest("Run also against the extracted incremental review")
        expected = json.loads(manifest.read_bytes())
        for name, value in expected.items():
            path = Path(name)
            self.assertFalse(path.is_absolute() or ".." in path.parts)
            self.assertIsNotNone(re.fullmatch(r"[a-f0-9]{64}", value))
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(),value,name)

if __name__ == "__main__":
    unittest.main()

