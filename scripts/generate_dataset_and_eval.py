"""End-to-end pipeline script: generate 24 CAT questions, validate, evaluate, and export outputs."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from athenaprep.evaluation import (
    build_24_question_plan,
    evaluate_difficulty_classification,
    evaluate_retrieval_benchmark,
    run_adversarial_validation_benchmark,
    score_question_rubric,
)
from athenaprep.generation import CATQuestionGenerator
from athenaprep.retrieval import HybridCATRetriever
from athenaprep.validation import QuestionValidator


def render_markdown_bank(records: list[dict]) -> str:
    lines = [
        "# AthenaPrep — 24 Generated CAT Practice Questions & Validated Solutions",
        "",
        "This dataset was automatically generated using the AthenaPrep Hybrid-RAG + SymPy/Constraint Validation Pipeline.",
        "",
    ]
    for rec in records:
        q = rec["question"]
        v = rec["validation"]
        r = rec["rubric"]
        lines.append(f"## {q['question_id']} | {q['section']} — {q['topic']} ({q['difficulty']})")
        lines.append(
            f"- **Subtopic:** {q['subtopic']} | **Est. Time:** {q['estimated_time_seconds']}s | "
            f"**Validation:** `{'PASS' if v['passed'] else 'FAIL'}` (Confidence: `{v['overall_confidence']:.2f}`, "
            f"Rubric: `{r['weighted_score']:.2f}/5.00`, Routing: `{v['routing_decision']}`)"
        )
        lines.append(f"- **Retrieved References:** `{', '.join(q['retrieved_reference_ids'])}`")
        lines.append("")
        if q.get("passage_or_context"):
            lines.append("**Context / Passage / Data:**")
            lines.append("")
            lines.append(q["passage_or_context"])
            lines.append("")
        lines.append(f"**Question:** {q['question_stem']}")
        lines.append("")
        for opt in q["options"]:
            marker = " *(Correct)*" if opt["label"] == q["correct_answer"] else ""
            lines.append(f"- **{opt['label']}.** {opt['text']}{marker}")
        lines.append("")
        lines.append(f"**Correct Answer:** `{q['correct_answer']}`")
        lines.append("")
        lines.append(f"**Explanation:** {q['explanation_summary']}")
        lines.append("")
        lines.append("**Step-by-Step Solution:**")
        for st in q["solution_steps"]:
            expr = f" (`{st['expression']}`)" if st.get("expression") else ""
            lines.append(f"{st['step_number']}. {st['description']}{expr}")
        lines.append("")
        lines.append("**Distractor Rationales:**")
        for opt in q["options"]:
            if opt.get("distractor_rationale"):
                lines.append(f"- Option **{opt['label']}**: {opt['distractor_rationale']}")
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    kb_path = ROOT / "data" / "knowledge_base" / "cat_reference_corpus.json"
    retriever = HybridCATRetriever.from_json(kb_path)
    validator = QuestionValidator(reference_docs=retriever.documents)
    generator = CATQuestionGenerator(retriever=retriever)

    plan = build_24_question_plan()

    # Save sample input requests
    sample_inputs_path = ROOT / "data" / "samples" / "sample_input_requests.json"
    sample_inputs_path.write_text(
        json.dumps([req.model_dump(mode="json") for req in plan[:6]], indent=2),
        encoding="utf-8",
    )

    records = []
    questions = []
    validations = []
    rubrics = []

    for req in plan:
        q, refs, val = generator.generate_one(req, validator=validator, max_retries=2)
        assert val is not None
        if val.passed:
            validator.register_accepted_question(q)
        rub = score_question_rubric(q, val)
        questions.append(q)
        validations.append(val)
        rubrics.append(rub)
        records.append(
            {
                "question": q.model_dump(mode="json"),
                "retrieved_references": [
                    {
                        "doc_id": r.doc.doc_id,
                        "title": r.doc.title,
                        "bm25_score": r.bm25_score,
                        "dense_score": r.dense_score,
                        "rrf_score": r.rrf_score,
                    }
                    for r in refs
                ],
                "validation": val.model_dump(mode="json"),
                "rubric": rub.model_dump(mode="json"),
            }
        )

    # Run benchmarks
    retrieval_eval = evaluate_retrieval_benchmark(retriever)
    adversarial_eval = run_adversarial_validation_benchmark(retriever.documents, questions)
    difficulty_eval = evaluate_difficulty_classification(questions, validations)

    # Aggregate summary metrics
    by_section = {}
    for sec in ["Quantitative Aptitude", "Verbal Ability & Reading Comprehension", "Data Interpretation & Logical Reasoning"]:
        sec_recs = [r for r in records if r["question"]["section"] == sec]
        by_section[sec] = {
            "count": len(sec_recs),
            "pass_rate": round(sum(1 for r in sec_recs if r["validation"]["passed"]) / len(sec_recs), 4),
            "avg_confidence": round(mean(r["validation"]["overall_confidence"] for r in sec_recs), 4),
            "avg_rubric_score": round(mean(r["rubric"]["weighted_score"] for r in sec_recs), 4),
        }

    routing_counts = {}
    for v in validations:
        routing_counts[v.routing_decision.value] = routing_counts.get(v.routing_decision.value, 0) + 1

    evaluation_report = {
        "dataset_summary": {
            "total_questions": len(questions),
            "overall_pass_rate": round(sum(1 for v in validations if v.passed) / len(validations), 4),
            "answer_key_verified_rate": round(
                sum(1 for v in validations if v.answer_key_verified is True) / len(validations), 4
            ),
            "avg_confidence": round(mean(v.overall_confidence for v in validations), 4),
            "avg_ambiguity_score": round(mean(v.ambiguity_score for v in validations), 4),
            "avg_curriculum_alignment": round(mean(v.curriculum_alignment_score for v in validations), 4),
            "avg_rubric_scores": {
                "factual_accuracy": round(mean(r.factual_accuracy for r in rubrics), 3),
                "syllabus_alignment": round(mean(r.syllabus_alignment for r in rubrics), 3),
                "explanation_quality": round(mean(r.explanation_quality for r in rubrics), 3),
                "distractor_and_clarity": round(mean(r.distractor_and_clarity for r in rubrics), 3),
                "difficulty_calibration": round(mean(r.difficulty_calibration for r in rubrics), 3),
                "weighted_score": round(mean(r.weighted_score for r in rubrics), 3),
            },
            "by_section": by_section,
            "routing_distribution": routing_counts,
        },
        "retrieval_benchmark": retrieval_eval,
        "adversarial_validation_benchmark": adversarial_eval,
        "difficulty_classification": difficulty_eval,
    }

    out_dir = ROOT / "data" / "outputs"
    (out_dir / "generated_questions_24.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    (out_dir / "generated_questions_24.md").write_text(render_markdown_bank(records), encoding="utf-8")
    (out_dir / "evaluation_report.json").write_text(json.dumps(evaluation_report, indent=2), encoding="utf-8")

    print("=== AthenaPrep 24-Question Generation & Evaluation Complete ===")
    print(f"Total Questions Generated: {len(questions)}")
    print(f"Overall Validation Pass Rate: {evaluation_report['dataset_summary']['overall_pass_rate']*100:.1f}%")
    print(f"Answer-Key Verified Rate: {evaluation_report['dataset_summary']['answer_key_verified_rate']*100:.1f}%")
    print(f"Mean Composite Rubric Score: {evaluation_report['dataset_summary']['avg_rubric_scores']['weighted_score']:.2f} / 5.00")
    print(f"Hybrid Retrieval MRR / NDCG@3: {retrieval_eval['hybrid_rrf_mmr']['mrr']:.3f} / {retrieval_eval['hybrid_rrf_mmr']['ndcg_at_3']:.3f}")
    print(f"Adversarial Validator F1: {adversarial_eval['f1_score']:.3f} (TP={adversarial_eval['confusion_matrix']['TP']}, FP={adversarial_eval['confusion_matrix']['FP']}, TN={adversarial_eval['confusion_matrix']['TN']}, FN={adversarial_eval['confusion_matrix']['FN']})")
    print(f"Difficulty Classification Accuracy: {difficulty_eval['accuracy']*100:.1f}%")


if __name__ == "__main__":
    main()
