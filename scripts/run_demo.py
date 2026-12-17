"""Short end-to-end CLI demonstration of AthenaPrep (Retrieval -> Generation -> 5-Layer Validation)."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from athenaprep.evaluation import score_question_rubric
from athenaprep.generation import CATQuestionGenerator
from athenaprep.retrieval import HybridCATRetriever
from athenaprep.schemas import CATSection, DifficultyLevel, QuestionRequest
from athenaprep.validation import QuestionValidator


def main() -> None:
    print("=" * 78)
    print("  AthenaPrep — AI-Powered CAT Question Generation & Validation Demo")
    print("=" * 78)

    kb_path = ROOT / "data" / "knowledge_base" / "cat_reference_corpus.json"
    retriever = HybridCATRetriever.from_json(kb_path)
    validator = QuestionValidator(reference_docs=retriever.documents)
    generator = CATQuestionGenerator(retriever=retriever)
    print(f"\n[1] Loaded CAT Reference KB: {len(retriever.documents)} documents")
    print(f"    Dense Retrieval Backend: {retriever.dense_backend}")
    print(f"    Generator Provider:      {generator.provider.backend_name}")

    # Step 2: Demonstrate Hybrid Retrieval
    query = "AM-GM inequality optimization positive real numbers minimum value"
    refs = retriever.retrieve(query=query, top_k=3, section=CATSection.QA, difficulty=DifficultyLevel.HARD)
    print(f"\n[2] Hybrid Retrieval Top-3 for query: '{query}'")
    for idx, r in enumerate(refs, start=1):
        print(
            f"    {idx}. {r.doc.doc_id} | {r.doc.title} "
            f"(BM25={r.bm25_score:.2f}, Dense={r.dense_score:.2f}, RRF={r.rrf_score:.4f})"
        )

    # Step 3: Generate & Validate 3 Questions (QA Hard, VARC Medium, DILR Hard)
    demo_requests = [
        QuestionRequest(section=CATSection.QA, topic="Algebra", subtopic="AM-GM Inequalities", difficulty=DifficultyLevel.HARD, seed=77),
        QuestionRequest(section=CATSection.VARC, topic="Reading Comprehension", subtopic="Inference", difficulty=DifficultyLevel.MEDIUM, seed=88),
        QuestionRequest(section=CATSection.DILR, topic="Games and Tournaments", subtopic="Round Robin Points", difficulty=DifficultyLevel.HARD, seed=99),
    ]

    generated_samples = []
    print("\n[3] Generating & Validating Sample CAT Questions Across All 3 Sections:")
    for req in demo_requests:
        q, _, val = generator.generate_one(req, validator=validator)
        assert val is not None
        rub = score_question_rubric(q, val)
        validator.register_accepted_question(q)
        generated_samples.append(q)

        print("-" * 78)
        print(f"ID: {q.question_id} | {q.section.value} | {q.subtopic} ({q.difficulty.value})")
        if q.passage_or_context:
            preview = q.passage_or_context.replace("\n", " ")[:180]
            print(f"Context: {preview}...")
        print(f"Q: {q.question_stem}")
        for opt in q.options:
            mark = " <-- CORRECT" if opt.label == q.correct_answer else ""
            print(f"   {opt.label}. {opt.text}{mark}")
        print(f"Explanation: {q.explanation_summary}")
        print(
            f"Validation: PASS={val.passed} | KeyVerified={val.answer_key_verified} | "
            f"Confidence={val.overall_confidence:.2f} | Rubric={rub.weighted_score:.2f}/5.00 | "
            f"Routing={val.routing_decision.value}"
        )

    # Step 4: Demonstrate Automated Fault Catching (Wrong Answer Key + Duplicate)
    print("\n" + "=" * 78)
    print("[4] Live Fault-Injection Verification Demo (Catching Bad Keys & Duplicates)")
    print("=" * 78)

    corrupted_qa = copy.deepcopy(generated_samples[0])
    corrupted_qa.question_id = "DEMO-BAD-KEY"
    corrupted_qa.correct_answer = next(o.label for o in corrupted_qa.options if o.label != generated_samples[0].correct_answer)
    bad_val = validator.validate(corrupted_qa)
    print(f"Case A (Corrupted QA Key + Duplicate): PASS={bad_val.passed} | Routing={bad_val.routing_decision.value}")
    for iss in bad_val.issues:
        print(f"   - [{iss.severity.value}] {iss.check_name}: {iss.message}")

    print("\nDemo complete! Full 24-question bank: data/outputs/generated_questions_24.md")


if __name__ == "__main__":
    main()
