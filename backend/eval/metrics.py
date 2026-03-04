"""
Evaluation metrics for RCA hypothesis quality.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EvalResult:
    """Evaluation result for a single benchmark incident."""
    benchmark_name: str
    ground_truth_cause: str
    top1_match: bool = False
    top3_match: bool = False
    hypotheses_count: int = 0
    evidence_citations_total: int = 0
    evidence_citations_valid: int = 0
    hallucination_count: int = 0
    avg_confidence: float = 0.0
    top1_confidence: float = 0.0


@dataclass
class EvalSummary:
    """Aggregated evaluation metrics across all benchmarks."""
    total_benchmarks: int = 0
    top1_accuracy: float = 0.0
    top3_accuracy: float = 0.0
    avg_evidence_precision: float = 0.0
    avg_hallucination_rate: float = 0.0
    avg_confidence_calibration: float = 0.0
    results: list[EvalResult] = field(default_factory=list)

    def compute(self) -> None:
        """Compute aggregate metrics from individual results."""
        if not self.results:
            return
        n = len(self.results)
        self.total_benchmarks = n
        self.top1_accuracy = sum(1 for r in self.results if r.top1_match) / n
        self.top3_accuracy = sum(1 for r in self.results if r.top3_match) / n

        precisions = []
        hallucination_rates = []
        for r in self.results:
            if r.evidence_citations_total > 0:
                precisions.append(
                    r.evidence_citations_valid / r.evidence_citations_total
                )
                hallucination_rates.append(
                    r.hallucination_count / r.evidence_citations_total
                )

        self.avg_evidence_precision = (
            sum(precisions) / len(precisions) if precisions else 0
        )
        self.avg_hallucination_rate = (
            sum(hallucination_rates) / len(hallucination_rates)
            if hallucination_rates
            else 0
        )

        # Confidence calibration: correlation between confidence and correctness
        correct_confs = [r.top1_confidence for r in self.results if r.top1_match]
        incorrect_confs = [r.top1_confidence for r in self.results if not r.top1_match]
        avg_correct = sum(correct_confs) / len(correct_confs) if correct_confs else 0
        avg_incorrect = (
            sum(incorrect_confs) / len(incorrect_confs) if incorrect_confs else 0
        )
        self.avg_confidence_calibration = avg_correct - avg_incorrect

    def to_dict(self) -> dict:
        return {
            "total_benchmarks": self.total_benchmarks,
            "top1_accuracy": round(self.top1_accuracy, 3),
            "top3_accuracy": round(self.top3_accuracy, 3),
            "avg_evidence_precision": round(self.avg_evidence_precision, 3),
            "avg_hallucination_rate": round(self.avg_hallucination_rate, 3),
            "avg_confidence_calibration": round(
                self.avg_confidence_calibration, 3
            ),
        }
