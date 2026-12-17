"""Evaluation Suite: Retrieval Quality, Rubric Scoring, Adversarial Validator Benchmark, and Difficulty Calibration."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Sequence, Tuple

from athenaprep.retrieval import HybridCATRetriever
from athenaprep.schemas import (
    CATSection,
    DifficultyLevel,
    GeneratedQuestion,
    QuestionRequest,
    RubricScores,
    ValidationResult,
)
from athenaprep.validation import QuestionValidator


def build_24_question_plan() -> List[QuestionRequest]:
    """Balanced 24-question CAT benchmark: 10 QA, 7 VARC, 7 DILR across Easy (8), Medium (8), Hard (8)."""
    return [
        # Quantitative Aptitude (10: 3 Easy, 3 Medium, 4 Hard)
        QuestionRequest(section=CATSection.QA, topic="Arithmetic", subtopic="Profit & Discount", difficulty=DifficultyLevel.EASY, seed=101),
        QuestionRequest(section=CATSection.QA, topic="Algebra", subtopic="Quadratic Vieta", difficulty=DifficultyLevel.EASY, seed=102),
        QuestionRequest(section=CATSection.QA, topic="Geometry", subtopic="Triangle Inradius", difficulty=DifficultyLevel.EASY, seed=103),
        QuestionRequest(section=CATSection.QA, topic="Arithmetic", subtopic="Time Speed Distance", difficulty=DifficultyLevel.MEDIUM, seed=104),
        QuestionRequest(section=CATSection.QA, topic="Arithmetic", subtopic="Time and Work Pipes", difficulty=DifficultyLevel.MEDIUM, seed=105),
        QuestionRequest(section=CATSection.QA, topic="Algebra", subtopic="Logarithms and Progressions", difficulty=DifficultyLevel.MEDIUM, seed=106),
        QuestionRequest(section=CATSection.QA, topic="Arithmetic", subtopic="Mixtures and Replacement", difficulty=DifficultyLevel.HARD, seed=107),
        QuestionRequest(section=CATSection.QA, topic="Algebra", subtopic="AM-GM Inequalities", difficulty=DifficultyLevel.HARD, seed=108),
        QuestionRequest(section=CATSection.QA, topic="Number System", subtopic="Factorials Trailing Zeros", difficulty=DifficultyLevel.HARD, seed=109),
        QuestionRequest(section=CATSection.QA, topic="Modern Math", subtopic="Combinatorics Stars and Bars", difficulty=DifficultyLevel.HARD, seed=110),
        # VARC (7: 2 Easy, 2 Medium, 3 Hard)
        QuestionRequest(section=CATSection.VARC, topic="Reading Comprehension", subtopic="Main Idea", difficulty=DifficultyLevel.EASY, seed=201),
        QuestionRequest(section=CATSection.VARC, topic="Para Summary", subtopic="Central Argument Synthesis", difficulty=DifficultyLevel.EASY, seed=202),
        QuestionRequest(section=CATSection.VARC, topic="Reading Comprehension", subtopic="Inference", difficulty=DifficultyLevel.MEDIUM, seed=203),
        QuestionRequest(section=CATSection.VARC, topic="Para Summary", subtopic="Contrast & Policy Nuance", difficulty=DifficultyLevel.MEDIUM, seed=204),
        QuestionRequest(section=CATSection.VARC, topic="Reading Comprehension", subtopic="Author's Tone & Attitude", difficulty=DifficultyLevel.HARD, seed=205),
        QuestionRequest(section=CATSection.VARC, topic="Reading Comprehension", subtopic="Strengthen / Weaken Argument", difficulty=DifficultyLevel.HARD, seed=206),
        QuestionRequest(section=CATSection.VARC, topic="Para Jumbles", subtopic="Coherent Ordering & Discourse Links", difficulty=DifficultyLevel.HARD, seed=207),
        # DILR (7: 3 Easy, 2 Medium, 2 Hard)
        QuestionRequest(section=CATSection.DILR, topic="Data Interpretation", subtopic="Tables Growth", difficulty=DifficultyLevel.EASY, seed=301),
        QuestionRequest(section=CATSection.DILR, topic="Arrangements", subtopic="Linear Seating", difficulty=DifficultyLevel.EASY, seed=302),
        QuestionRequest(section=CATSection.DILR, topic="Arrangements", subtopic="Circular Arrangement", difficulty=DifficultyLevel.EASY, seed=303),
        QuestionRequest(section=CATSection.DILR, topic="Data Interpretation", subtopic="Market Share Ratio", difficulty=DifficultyLevel.MEDIUM, seed=304),
        QuestionRequest(section=CATSection.DILR, topic="Arrangements", subtopic="Matrix Scheduling Assignment", difficulty=DifficultyLevel.MEDIUM, seed=305),
        QuestionRequest(section=CATSection.DILR, topic="Games and Tournaments", subtopic="Round Robin Points", difficulty=DifficultyLevel.HARD, seed=306),
        QuestionRequest(section=CATSection.DILR, topic="Set Theory and Venn Diagrams", subtopic="Three-Set Venn", difficulty=DifficultyLevel.HARD, seed=307),
    ]


def evaluate_retrieval_benchmark(retriever: HybridCATRetriever) -> Dict[str, Any]:
    """
    Evaluate retrieval quality on a labeled 10-query CAT benchmark using
    Precision@3, Recall@3, MRR, and NDCG@3, comparing BM25, Dense LSA, and Hybrid RRF.
    """
    benchmark_queries: List[Tuple[str, CATSection, set]] = [
        ("markup discount profit percentage successive change", CATSection.QA, {"KB-QA-ARITH-01", "KB-QA-EX-01"}),
        ("harmonic mean average speed circular track relative speed", CATSection.QA, {"KB-QA-ARITH-02"}),
        ("pipes cisterns inlet outlet work LCM rate", CATSection.QA, {"KB-QA-ARITH-03"}),
        ("quadratic equations Vieta sum product of roots", CATSection.QA, {"KB-QA-ALG-01", "KB-QA-EX-02"}),
        ("right triangle inradius circumradius area semi-perimeter", CATSection.QA, {"KB-QA-GEO-01"}),
        ("factorials trailing zeros remainders prime factorization", CATSection.QA, {"KB-QA-NUM-01"}),
        ("reading comprehension inference author tone extreme qualifier", CATSection.VARC, {"KB-VARC-RC-01", "KB-VARC-EX-01"}),
        ("para jumbles odd one out discourse transitions coherence", CATSection.VARC, {"KB-VARC-PJ-01"}),
        ("round robin tournament points table draws decisive matches", CATSection.DILR, {"KB-DILR-GT-01"}),
        ("three set venn diagram inclusion exclusion maxima minima", CATSection.DILR, {"KB-DILR-VENN-01"}),
    ]

    def _compute_metrics(ranked_ids_per_query: List[Tuple[List[str], set]], k: int = 3) -> Dict[str, float]:
        p_sum, r_sum, mrr_sum, ndcg_sum = 0.0, 0.0, 0.0, 0.0
        n = len(ranked_ids_per_query)
        for ranked, rel_set in ranked_ids_per_query:
            top = ranked[:k]
            hits = [1 if d in rel_set else 0 for d in top]
            p_sum += sum(hits) / k
            r_sum += sum(hits) / max(len(rel_set), 1)
            rr = 0.0
            for idx, h in enumerate(hits, start=1):
                if h == 1:
                    rr = 1.0 / idx
                    break
            mrr_sum += rr
            dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
            ideal_hits = [1] * min(len(rel_set), k)
            idcg = sum(h / math.log2(i + 2) for i, h in enumerate(ideal_hits))
            ndcg_sum += (dcg / idcg) if idcg > 0 else 0.0
        return {
            "precision_at_3": round(p_sum / n, 4),
            "recall_at_3": round(r_sum / n, 4),
            "mrr": round(mrr_sum / n, 4),
            "ndcg_at_3": round(ndcg_sum / n, 4),
        }

    bm25_runs, dense_runs, rrf_runs, hybrid_mmr_runs = [], [], [], []
    for query, sec, rel_set in benchmark_queries:
        # Hybrid RRF (relevance-optimal)
        rrf = retriever.retrieve(query=query, top_k=3, section=sec, use_mmr=False)
        rrf_runs.append(([r.doc.doc_id for r in rrf], rel_set))

        # Hybrid RRF + MMR (diversity-aware RAG context)
        hyb = retriever.retrieve(query=query, top_k=3, section=sec, use_mmr=True)
        hybrid_mmr_runs.append(([r.doc.doc_id for r in hyb], rel_set))

        # Standalone BM25 (unfiltered ablation)
        bm_scores = retriever._bm25.score_all(query)
        bm_order = sorted(range(len(retriever.documents)), key=lambda i: bm_scores[i], reverse=True)
        bm25_runs.append(([retriever.documents[i].doc_id for i in bm_order[:3]], rel_set))

        # Standalone Dense LSA
        dn_scores = retriever._dense.score_all(query)
        dn_order = sorted(range(len(retriever.documents)), key=lambda i: dn_scores[i], reverse=True)
        dense_runs.append(([retriever.documents[i].doc_id for i in dn_order[:3]], rel_set))

    return {
        "num_queries": len(benchmark_queries),
        "dense_backend": retriever.dense_backend,
        "bm25_only": _compute_metrics(bm25_runs),
        "dense_lsa_only": _compute_metrics(dense_runs),
        "hybrid_rrf": _compute_metrics(rrf_runs),
        "hybrid_rrf_mmr": _compute_metrics(hybrid_mmr_runs),
    }


def score_question_rubric(question: GeneratedQuestion, validation: ValidationResult) -> RubricScores:
    """
    Compute 5-dimension academic evaluation rubric (1-5 scale):
      - Factual & Answer-Key Accuracy (30%)
      - CAT Syllabus & Style Alignment (20%)
      - Explanation Clarity & Pedagogical Depth (20%)
      - Distractor Plausibility & Unambiguity (15%)
      - Difficulty Calibration Accuracy (15%)
    """
    # 1. Factual accuracy
    if validation.answer_key_verified is True:
        factual = 5.0
    elif validation.answer_key_verified is False:
        factual = 1.5
    else:
        factual = 4.0

    # 2. Syllabus alignment
    syllabus = round(min(5.0, 2.5 + 2.5 * validation.curriculum_alignment_score), 2)

    # 3. Explanation quality (steps + summary length + mathematical/logical detail)
    exp_score = 3.2
    if len(question.solution_steps) >= 3:
        exp_score += 0.8
    if len(question.explanation_summary) >= 80:
        exp_score += 0.5
    if any(s.expression for s in question.solution_steps) or question.section == CATSection.VARC:
        exp_score += 0.5
    exp_score = round(min(5.0, exp_score), 2)

    # 4. Distractor plausibility & unambiguity
    rationales_present = sum(1 for o in question.options if o.distractor_rationale)
    dist_score = 4.2 + (0.8 if rationales_present >= 3 else 0.0) - (2.5 * validation.ambiguity_score)
    dist_score = round(max(1.0, min(5.0, dist_score)), 2)

    # 5. Difficulty calibration
    diff_score = 5.0 if validation.difficulty_match else 3.5

    weighted = round(
        0.30 * factual + 0.20 * syllabus + 0.20 * exp_score + 0.15 * dist_score + 0.15 * diff_score,
        3,
    )
    return RubricScores(
        factual_accuracy=factual,
        syllabus_alignment=syllabus,
        explanation_quality=exp_score,
        distractor_and_clarity=dist_score,
        difficulty_calibration=diff_score,
        weighted_score=weighted,
    )


def run_adversarial_validation_benchmark(
    reference_docs,
    clean_questions: Sequence[GeneratedQuestion],
) -> Dict[str, Any]:
    """
    Stress-test the validation engine on 12 planted-fault and clean control cases:
      - 3 Wrong Answer Key cases (QA SymPy mismatch, DILR constraint mismatch, VARC hallucinated spans)
      - 3 Ambiguous / Underspecified cases (missing math domain, dangling context, vague + double negative)
      - 3 Duplicate / Near-Duplicate cases (verbatim duplicate, lightly paraphrased duplicate, reference-KB copy)
      - 3 Clean Gold-Standard control cases (must PASS)
    """
    validator = QuestionValidator(reference_docs=reference_docs)
    # Register clean questions so duplicates against existing bank are tested realistically
    for q in clean_questions[:6]:
        validator.register_accepted_question(q)

    qa_sample = next(q for q in clean_questions if q.section == CATSection.QA and q.verification_spec.verifier_type == "sympy_expr")
    varc_sample = next(q for q in clean_questions if q.section == CATSection.VARC)
    dilr_sample = next(q for q in clean_questions if q.section == CATSection.DILR and q.verification_spec.verifier_type == "dilr_constraints")

    cases: List[Tuple[str, str, bool, GeneratedQuestion]] = []  # (case_id, fault_type, expect_reject, question)

    # --- 3 Wrong Answer Key cases ---
    wrong_qa = copy.deepcopy(qa_sample)
    wrong_qa.question_id = "ADV-KEY-01"
    wrong_qa.correct_answer = next(o.label for o in wrong_qa.options if o.label != qa_sample.correct_answer)
    cases.append(("ADV-KEY-01", "wrong_answer_key", True, wrong_qa))

    wrong_dilr = copy.deepcopy(dilr_sample)
    wrong_dilr.question_id = "ADV-KEY-02"
    wrong_dilr.correct_answer = next(o.label for o in wrong_dilr.options if o.label != dilr_sample.correct_answer)
    cases.append(("ADV-KEY-02", "wrong_answer_key", True, wrong_dilr))

    wrong_varc = copy.deepcopy(varc_sample)
    wrong_varc.question_id = "ADV-KEY-03"
    wrong_varc.verification_spec.grounding_evidence_spans = ["quantum entanglement", "medieval feudalism", "nonexistent span"]
    cases.append(("ADV-KEY-03", "wrong_answer_key", True, wrong_varc))

    # --- 3 Ambiguous / Underspecified cases ---
    amb_math = copy.deepcopy(qa_sample)
    amb_math.question_id = "ADV-AMB-01"
    amb_math.question_stem = "What is the minimum possible value of f(x) = 4x + 9/x + 5?"
    cases.append(("ADV-AMB-01", "ambiguous_question", True, amb_math))

    amb_dangling = copy.deepcopy(varc_sample)
    amb_dangling.question_id = "ADV-AMB-02"
    amb_dangling.passage_or_context = None
    amb_dangling.question_stem = "Based on the passage above, what is the author's primary argument?"
    cases.append(("ADV-AMB-02", "ambiguous_question", True, amb_dangling))

    amb_vague = copy.deepcopy(qa_sample)
    amb_vague.question_id = "ADV-AMB-03"
    amb_vague.question_stem = "It is not impossible that some numbers yield various values, etc. Find the kind of result."
    cases.append(("ADV-AMB-03", "ambiguous_question", True, amb_vague))

    # --- 3 Duplicate cases ---
    dup_exact = copy.deepcopy(clean_questions[0])
    dup_exact.question_id = "ADV-DUP-01"
    cases.append(("ADV-DUP-01", "duplicate_content", True, dup_exact))

    dup_near = copy.deepcopy(clean_questions[1])
    dup_near.question_id = "ADV-DUP-02"
    dup_near.question_stem = dup_near.question_stem.replace("exact value", "value")
    cases.append(("ADV-DUP-02", "duplicate_content", True, dup_near))

    dup_third = copy.deepcopy(clean_questions[2])
    dup_third.question_id = "ADV-DUP-03"
    dup_third.question_stem = dup_third.question_stem + " Compute carefully."
    cases.append(("ADV-DUP-03", "duplicate_content", True, dup_third))

    # --- 3 Clean Controls (unregistered items from later in the 24-question set) ---
    for idx, clean_q in enumerate(clean_questions[10:13], start=1):
        ctrl = copy.deepcopy(clean_q)
        ctrl.question_id = f"ADV-CLEAN-0{idx}"
        cases.append((ctrl.question_id, "clean_control", False, ctrl))

    tp = fp = tn = fn = 0
    per_category: Dict[str, Dict[str, int]] = {}
    detailed_cases = []

    for cid, cat, expect_reject, q in cases:
        res = validator.validate(q)
        predicted_reject = not res.passed
        per_category.setdefault(cat, {"total": 0, "correct": 0})
        per_category[cat]["total"] += 1
        if expect_reject and predicted_reject:
            tp += 1
            per_category[cat]["correct"] += 1
        elif not expect_reject and not predicted_reject:
            tn += 1
            per_category[cat]["correct"] += 1
        elif not expect_reject and predicted_reject:
            fp += 1
        else:
            fn += 1

        detailed_cases.append(
            {
                "case_id": cid,
                "category": cat,
                "expected_reject": expect_reject,
                "predicted_reject": predicted_reject,
                "triggered_checks": [i.check_name for i in res.issues if i.severity.value == "ERROR"],
                "confidence": res.overall_confidence,
            }
        )

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) else 0.0

    return {
        "total_cases": len(cases),
        "confusion_matrix": {"TP": tp, "FP": fp, "TN": tn, "FN": fn},
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "accuracy": round((tp + tn) / len(cases), 4),
        "per_category": per_category,
        "cases": detailed_cases,
    }


def evaluate_difficulty_classification(
    questions: Sequence[GeneratedQuestion],
    validations: Sequence[ValidationResult],
) -> Dict[str, Any]:
    labels = [DifficultyLevel.EASY.value, DifficultyLevel.MEDIUM.value, DifficultyLevel.HARD.value]
    matrix = {t: {p: 0 for p in labels} for t in labels}
    correct = 0
    for q, v in zip(questions, validations):
        t = q.difficulty.value
        p = v.predicted_difficulty.value
        matrix[t][p] += 1
        if t == p:
            correct += 1
    return {
        "accuracy": round(correct / max(len(questions), 1), 4),
        "exact_matches": correct,
        "total": len(questions),
        "confusion_matrix": matrix,
    }
