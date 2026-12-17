"""Unit and integration test suite for AthenaPrep."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from athenaprep.evaluation import (
    build_24_question_plan,
    evaluate_retrieval_benchmark,
    run_adversarial_validation_benchmark,
)
from athenaprep.generation import CATQuestionGenerator
from athenaprep.retrieval import HybridCATRetriever
from athenaprep.schemas import CATSection, DifficultyLevel, QuestionRequest, ReviewRoutingDecision
from athenaprep.validation import QuestionValidator


class TestAthenaPrepPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb_path = ROOT / "data" / "knowledge_base" / "cat_reference_corpus.json"
        cls.retriever = HybridCATRetriever.from_json(cls.kb_path)

    def test_hybrid_retriever_returns_relevant_docs(self) -> None:
        refs = self.retriever.retrieve(
            query="markup discount profit percentage successive change",
            top_k=3,
            section=CATSection.QA,
        )
        self.assertEqual(len(refs), 3)
        ids = [r.doc.doc_id for r in refs]
        self.assertIn("KB-QA-ARITH-01", ids)

    def test_retrieval_benchmark_quality(self) -> None:
        metrics = evaluate_retrieval_benchmark(self.retriever)
        self.assertGreaterEqual(metrics["hybrid_rrf"]["mrr"], 0.95)
        self.assertGreaterEqual(metrics["hybrid_rrf"]["recall_at_3"], 0.95)
        self.assertGreaterEqual(metrics["hybrid_rrf"]["ndcg_at_3"], 0.95)

    def test_qa_generation_and_sympy_validation(self) -> None:
        validator = QuestionValidator(reference_docs=self.retriever.documents)
        gen = CATQuestionGenerator(retriever=self.retriever)
        req = QuestionRequest(
            section=CATSection.QA,
            topic="Algebra",
            subtopic="AM-GM Inequalities",
            difficulty=DifficultyLevel.HARD,
            seed=42,
        )
        q, refs, val = gen.generate_one(req, validator=validator)
        self.assertIsNotNone(val)
        assert val is not None
        self.assertTrue(val.passed)
        self.assertTrue(val.answer_key_verified)
        self.assertEqual(len(q.options), 4)
        self.assertEqual(len(refs), 3)

    def test_validator_catches_wrong_sympy_answer_key(self) -> None:
        validator = QuestionValidator(reference_docs=self.retriever.documents)
        gen = CATQuestionGenerator(retriever=self.retriever)
        req = QuestionRequest(section=CATSection.QA, topic="Arithmetic", subtopic="Profit", difficulty=DifficultyLevel.EASY, seed=11)
        q, _, val = gen.generate_one(req, validator=validator)
        assert val is not None and val.passed

        corrupted = copy.deepcopy(q)
        corrupted.correct_answer = next(o.label for o in q.options if o.label != q.correct_answer)
        res = validator.validate(corrupted)
        self.assertFalse(res.passed)
        self.assertFalse(res.answer_key_verified)
        self.assertEqual(res.routing_decision, ReviewRoutingDecision.AUTO_REJECT_REGENERATE)
        self.assertIn("answer_key_mismatch", [i.check_name for i in res.issues])

    def test_validator_catches_missing_math_domain_ambiguity(self) -> None:
        validator = QuestionValidator(reference_docs=self.retriever.documents)
        gen = CATQuestionGenerator(retriever=self.retriever)
        req = QuestionRequest(section=CATSection.QA, topic="Algebra", subtopic="AM-GM", difficulty=DifficultyLevel.HARD, seed=12)
        q, _, _ = gen.generate_one(req, validator=validator)

        ambiguous = copy.deepcopy(q)
        ambiguous.question_stem = "What is the minimum possible value of f(x) = 4x + 9/x + 5?"
        res = validator.validate(ambiguous)
        self.assertFalse(res.passed)
        self.assertIn("missing_math_domain", [i.check_name for i in res.issues])

    def test_validator_catches_duplicate_question(self) -> None:
        validator = QuestionValidator(reference_docs=self.retriever.documents)
        gen = CATQuestionGenerator(retriever=self.retriever)
        req = QuestionRequest(section=CATSection.DILR, topic="Games", subtopic="Round Robin", difficulty=DifficultyLevel.HARD, seed=15)
        q, _, val = gen.generate_one(req, validator=validator)
        assert val is not None and val.passed
        validator.register_accepted_question(q)

        dup = copy.deepcopy(q)
        dup.question_id = "CAT-DUP-999"
        res = validator.validate(dup)
        self.assertFalse(res.passed)
        self.assertIn("duplicate_content", [i.check_name for i in res.issues])

    def test_adversarial_benchmark_f1(self) -> None:
        validator = QuestionValidator(reference_docs=self.retriever.documents)
        gen = CATQuestionGenerator(retriever=self.retriever)
        questions = []
        for req in build_24_question_plan():
            q, _, val = gen.generate_one(req, validator=validator)
            assert val is not None and val.passed
            validator.register_accepted_question(q)
            questions.append(q)

        adv = run_adversarial_validation_benchmark(self.retriever.documents, questions)
        self.assertGreaterEqual(adv["f1_score"], 0.90)
        self.assertEqual(adv["confusion_matrix"]["FP"], 0)

    def test_exported_deliverables_exist_and_valid(self) -> None:
        json_path = ROOT / "data" / "outputs" / "generated_questions_24.json"
        md_path = ROOT / "data" / "outputs" / "generated_questions_24.md"
        pdf_path = ROOT / "docs" / "AthenaPrep_Technical_Documentation.pdf"
        self.assertTrue(json_path.exists())
        self.assertTrue(md_path.exists())
        self.assertTrue(pdf_path.exists())
        data = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data), 20)


if __name__ == "__main__":
    unittest.main()
