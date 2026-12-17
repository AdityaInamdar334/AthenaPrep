"""RAG Prompt Templates for CAT Question Generation and Validation-Guided Repair."""

from __future__ import annotations

from typing import List, Optional

from athenaprep.schemas import GeneratedQuestion, QuestionRequest, RetrievedReference, ValidationIssue

SYSTEM_PROMPT = """You are a senior CAT (Common Admission Test, IIM) academic item writer and psychometrician.
Your job is to author original, mathematically/logically airtight CAT-style practice questions strictly aligned with the retrieved CAT syllabus references and difficulty calibration rubrics.

Strict Academic Rules:
1. Every MCQ must have exactly 4 distinct options labeled A, B, C, D with exactly ONE unambiguously correct answer.
2. Every distractor must correspond to a plausible student cognitive error (never random numbers or obviously absurd text).
3. For Quantitative Aptitude and numerical DILR, include a machine-verifiable SymPy arithmetic expression in `verification_spec.sympy_expression` that evaluates to the exact answer.
4. For VARC, ensure the correct answer is strictly entailed by the passage without external assumptions, and include exact supporting `grounding_evidence_spans`.
5. Avoid absolute/extreme giveaway words ('always', 'never', 'solely') in the correct option unless explicitly justified by the text.
6. Return ONLY valid JSON matching the exact GeneratedQuestion schema."""


def format_retrieved_context(references: List[RetrievedReference]) -> str:
    blocks = []
    for idx, ref in enumerate(references, start=1):
        d = ref.doc
        blocks.append(
            f"[REF {idx} | ID={d.doc_id} | Type={d.doc_type} | Topic={d.topic} | RRF={ref.rrf_score:.4f}]\n"
            f"Title: {d.title}\n"
            f"Content: {d.content}"
        )
    return "\n\n".join(blocks)


def build_generation_prompt(
    request: QuestionRequest,
    references: List[RetrievedReference],
    prior_issues: Optional[List[ValidationIssue]] = None,
) -> str:
    ref_text = format_retrieved_context(references)
    schema_hint = GeneratedQuestion.model_json_schema()

    repair_section = ""
    if prior_issues:
        issue_lines = "\n".join(
            f"- [{iss.severity.value}] {iss.check_name}: {iss.message}"
            for iss in prior_issues
        )
        repair_section = (
            "\n\n### PREVIOUS ATTEMPT VALIDATION FEEDBACK (MUST FIX ALL ISSUES):\n"
            f"{issue_lines}\n"
            "Generate a fresh, corrected question that resolves every issue above."
        )

    return (
        f"### TARGET SPECIFICATION\n"
        f"- Section: {request.section.value}\n"
        f"- Topic: {request.topic}\n"
        f"- Subtopic: {request.subtopic or 'Representative CAT subtopic'}\n"
        f"- Difficulty: {request.difficulty.value}\n"
        f"- Format: {request.question_format.value}\n\n"
        f"### RETRIEVED CAT REFERENCE CONTEXT\n"
        f"{ref_text}"
        f"{repair_section}\n\n"
        f"### OUTPUT JSON SCHEMA (Return valid JSON only)\n"
        f"{schema_hint}"
    )
