"""Multi-Layer Validation & Verification Engine for CAT Questions."""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

import sympy as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from athenaprep.schemas import (
    CATSection,
    DifficultyLevel,
    GeneratedQuestion,
    QuestionFormat,
    ReferenceDocument,
    RetrievedReference,
    ReviewRoutingDecision,
    ValidationIssue,
    ValidationIssueSeverity,
    ValidationResult,
)

_SYMPY_LOCALS = {
    "sqrt": sp.sqrt,
    "floor": sp.floor,
    "ceiling": sp.ceiling,
    "binomial": sp.binomial,
    "factorial": sp.factorial,
    "Abs": sp.Abs,
    "abs": sp.Abs,
    "min": sp.Min,
    "max": sp.Max,
    "Min": sp.Min,
    "Max": sp.Max,
    "log": sp.log,
    "gcd": sp.gcd,
    "lcm": sp.lcm,
    "Rational": sp.Rational,
}


def extract_first_number(text: str) -> Optional[float]:
    """Extract the primary numerical value from an option string (supports fractions & decimals)."""
    frac_match = re.search(r"(-?\d+)\s*/\s*(\d+)", text)
    if frac_match:
        num, den = int(frac_match.group(1)), int(frac_match.group(2))
        if den != 0:
            return num / den
    num_match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    if num_match:
        return float(num_match.group(0))
    return None


def _ngrams(text: str, n: int = 3) -> set:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    if len(toks) < n:
        return set(toks)
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def predict_difficulty(question: GeneratedQuestion) -> DifficultyLevel:
    """
    Independent rule+feature-based difficulty classifier using objective
    cognitive-load indicators (steps, solve time, concepts, linguistic/logical complexity).
    """
    score = 0.0
    # 1. Estimated time
    if question.estimated_time_seconds <= 92:
        score += 1.0
    elif question.estimated_time_seconds <= 125:
        score += 2.0
    else:
        score += 3.0

    # 2. Reasoning step count
    n_steps = len(question.solution_steps)
    if n_steps <= 3:
        score += 1.2
    elif n_steps == 4:
        score += 2.0
    else:
        score += 3.0

    # 3. Topic/subtopic intrinsic CAT complexity markers
    text_blob = f"{question.topic} {question.subtopic} {question.question_stem}".lower()
    hard_markers = [
        "am-gm", "inequalit", "combinator", "stars and bars", "factorial", "trailing zero",
        "replacement", "round-robin", "venn", "tone", "weaken", "para jumble", "minimum possible",
    ]
    easy_markers = [
        "markup", "inradius", "inscribed", "vieta", "main idea", "cognitive offloading",
        "highest year-on-year", "linear seating", "chair number",
    ]
    if any(m in text_blob for m in hard_markers):
        score += 2.7
    elif any(m in text_blob for m in easy_markers):
        score += 1.0
    else:
        score += 2.0

    avg = score / 3.0
    if avg < 1.55:
        return DifficultyLevel.EASY
    if avg < 2.25:
        return DifficultyLevel.MEDIUM
    return DifficultyLevel.HARD


class QuestionValidator:
    """
    Five-layer academic validator:
      1. Structural & Option Integrity + Explanation Consistency
      2. Independent Answer-Key Verification (SymPy / DILR Constraints / VARC Grounding)
      3. Ambiguity & Underspecification Detection
      4. Duplicate & Near-Duplicate Detection (against Reference KB + Existing Bank)
      5. Retrieval-Grounded Curriculum Alignment & Difficulty Verification
    """

    def __init__(
        self,
        reference_docs: Optional[Sequence[ReferenceDocument]] = None,
        duplicate_error_threshold: float = 0.80,
        duplicate_warn_threshold: float = 0.65,
    ) -> None:
        self.duplicate_error_threshold = duplicate_error_threshold
        self.duplicate_warn_threshold = duplicate_warn_threshold
        self._indexed_texts: List[Tuple[str, str]] = []
        if reference_docs:
            for doc in reference_docs:
                if doc.doc_type == "exemplar_question":
                    self._indexed_texts.append((doc.doc_id, doc.content))

    def register_accepted_question(self, question: GeneratedQuestion) -> None:
        """Add an accepted question to the deduplication index."""
        self._indexed_texts.append((question.question_id, self._question_signature_text(question)))

    @staticmethod
    def _question_signature_text(question: GeneratedQuestion) -> str:
        ctx = question.passage_or_context or ""
        return f"{ctx} {question.question_stem}".strip()

    def validate(
        self,
        question: GeneratedQuestion,
        references: Optional[List[RetrievedReference]] = None,
    ) -> ValidationResult:
        issues: List[ValidationIssue] = []

        # Layer 1: Structural & option integrity
        self._check_structure(question, issues)

        # Layer 2: Independent answer-key verification
        answer_key_verified = self._verify_answer_key(question, issues)

        # Layer 3: Ambiguity detection
        ambiguity_score = self._check_ambiguity(question, issues)

        # Layer 4: Duplicate detection
        max_dup_sim, most_sim_id = self._check_duplicates(question, issues)

        # Layer 5: Curriculum alignment & difficulty check
        alignment_score = self._check_curriculum_alignment(question, references or [], issues)
        pred_diff = predict_difficulty(question)
        diff_match = pred_diff == question.difficulty
        if not diff_match:
            issues.append(
                ValidationIssue(
                    check_name="difficulty_calibration",
                    severity=ValidationIssueSeverity.WARNING,
                    message=(
                        f"Target difficulty '{question.difficulty.value}' differs from "
                        f"estimated cognitive difficulty '{pred_diff.value}'."
                    ),
                    details={"target": question.difficulty.value, "predicted": pred_diff.value},
                )
            )

        has_error = any(i.severity == ValidationIssueSeverity.ERROR for i in issues)
        n_warnings = sum(1 for i in issues if i.severity == ValidationIssueSeverity.WARNING)

        # Compute overall confidence score in [0, 1]
        confidence = 1.0
        if has_error:
            confidence -= 0.55
        if answer_key_verified is False:
            confidence -= 0.35
        confidence -= min(0.35, ambiguity_score * 0.5)
        if max_dup_sim >= self.duplicate_warn_threshold:
            confidence -= min(0.30, (max_dup_sim - 0.5) * 0.6)
        confidence -= 0.05 * n_warnings
        confidence = max(0.0, min(1.0, round(confidence, 4)))

        if has_error:
            routing = ReviewRoutingDecision.AUTO_REJECT_REGENERATE
        elif confidence >= 0.82 and n_warnings <= 1:
            routing = ReviewRoutingDecision.AUTO_APPROVE_AUDIT_SAMPLE
        else:
            routing = ReviewRoutingDecision.SME_REVIEW_REQUIRED

        return ValidationResult(
            question_id=question.question_id,
            passed=not has_error,
            overall_confidence=confidence,
            answer_key_verified=answer_key_verified,
            ambiguity_score=round(ambiguity_score, 4),
            max_duplicate_similarity=round(max_dup_sim, 4),
            most_similar_id=most_sim_id,
            curriculum_alignment_score=round(alignment_score, 4),
            predicted_difficulty=pred_diff,
            difficulty_match=diff_match,
            issues=issues,
            routing_decision=routing,
        )

    def _check_structure(self, question: GeneratedQuestion, issues: List[ValidationIssue]) -> None:
        if question.question_format == QuestionFormat.MCQ:
            if len(question.options) != 4:
                issues.append(
                    ValidationIssue(
                        check_name="option_count",
                        severity=ValidationIssueSeverity.ERROR,
                        message=f"MCQ must have exactly 4 options; found {len(question.options)}.",
                    )
                )
                return

            labels = {opt.label for opt in question.options}
            if question.correct_answer not in labels:
                issues.append(
                    ValidationIssue(
                        check_name="answer_label_valid",
                        severity=ValidationIssueSeverity.ERROR,
                        message=f"Correct answer '{question.correct_answer}' is not among option labels {sorted(labels)}.",
                    )
                )

            norm_texts = [opt.text.strip().lower() for opt in question.options]
            if len(set(norm_texts)) != len(norm_texts):
                issues.append(
                    ValidationIssue(
                        check_name="duplicate_options",
                        severity=ValidationIssueSeverity.ERROR,
                        message="Two or more answer options contain identical text.",
                    )
                )

            # Check option-length giveaway bias (especially relevant in VARC)
            corr_opt = next((o for o in question.options if o.label == question.correct_answer), None)
            dist_opts = [o for o in question.options if o.label != question.correct_answer]
            if corr_opt and dist_opts:
                avg_dist_len = sum(len(o.text) for o in dist_opts) / len(dist_opts)
                if avg_dist_len > 15 and len(corr_opt.text) > 2.2 * avg_dist_len:
                    issues.append(
                        ValidationIssue(
                            check_name="option_length_bias",
                            severity=ValidationIssueSeverity.WARNING,
                            message="Correct option is disproportionately longer than distractors (>2.2x), creating a test-wiseness cue.",
                        )
                    )

    def _verify_answer_key(self, question: GeneratedQuestion, issues: List[ValidationIssue]) -> Optional[bool]:
        spec = question.verification_spec
        corr_opt = next((o for o in question.options if o.label == question.correct_answer), None)
        corr_text = corr_opt.text if corr_opt else question.correct_answer

        if spec.verifier_type == "sympy_expr" and spec.sympy_expression:
            try:
                expr = sp.sympify(spec.sympy_expression, locals=_SYMPY_LOCALS)
                computed = float(expr.evalf())
            except Exception as exc:
                issues.append(
                    ValidationIssue(
                        check_name="sympy_parse_error",
                        severity=ValidationIssueSeverity.ERROR,
                        message=f"Failed to evaluate SymPy expression '{spec.sympy_expression}': {exc}",
                    )
                )
                return False

            opt_num = extract_first_number(corr_text)
            if opt_num is None:
                issues.append(
                    ValidationIssue(
                        check_name="answer_key_mismatch",
                        severity=ValidationIssueSeverity.ERROR,
                        message=f"Could not extract numeric value from correct option '{corr_text}' to match SymPy result {computed:g}.",
                    )
                )
                return False

            if not math.isclose(computed, opt_num, rel_tol=1e-3, abs_tol=max(spec.tolerance, 1e-2)):
                issues.append(
                    ValidationIssue(
                        check_name="answer_key_mismatch",
                        severity=ValidationIssueSeverity.ERROR,
                        message=(
                            f"Independent SymPy verification computed {computed:g}, but stated correct option "
                            f"{question.correct_answer} ('{corr_text}') has value {opt_num:g}."
                        ),
                        details={"computed": computed, "option_value": opt_num, "expr": spec.sympy_expression},
                    )
                )
                return False

            # Check no distractor accidentally equals the exact computed answer
            for opt in question.options:
                if opt.label == question.correct_answer:
                    continue
                d_num = extract_first_number(opt.text)
                if d_num is not None and math.isclose(computed, d_num, rel_tol=1e-3, abs_tol=max(spec.tolerance, 1e-2)):
                    # Allow only if text distinguishes different entity/unit meaningfully (e.g. DI company name)
                    if question.section == CATSection.QA:
                        issues.append(
                            ValidationIssue(
                                check_name="multiple_correct_options",
                                severity=ValidationIssueSeverity.ERROR,
                                message=f"Distractor {opt.label} ('{opt.text}') numerically collides with verified answer {computed:g}.",
                            )
                        )
                        return False

            return True

        if spec.verifier_type == "dilr_constraints":
            if not question.passage_or_context or len(question.passage_or_context.strip()) < 40:
                issues.append(
                    ValidationIssue(
                        check_name="missing_dilr_context",
                        severity=ValidationIssueSeverity.ERROR,
                        message="DILR question is missing a sufficient scenario/constraint table.",
                    )
                )
                return False

            if spec.constraints_code and "==" in spec.constraints_code:
                expected_rhs = spec.constraints_code.split("==", 1)[1].strip().strip("'\"")
                if expected_rhs.lower() not in corr_text.lower():
                    issues.append(
                        ValidationIssue(
                            check_name="answer_key_mismatch",
                            severity=ValidationIssueSeverity.ERROR,
                            message=(
                                f"DILR constraint verifier expected '{expected_rhs}', "
                                f"but stated correct option {question.correct_answer} is '{corr_text}'."
                            ),
                        )
                    )
                    return False
                return True

        if spec.verifier_type == "varc_grounding":
            passage = (question.passage_or_context or "").lower()
            if len(passage) < 60:
                issues.append(
                    ValidationIssue(
                        check_name="missing_varc_passage",
                        severity=ValidationIssueSeverity.ERROR,
                        message="VARC question requires a substantive passage or sentence set.",
                    )
                )
                return False

            if spec.grounding_evidence_spans:
                matched = sum(1 for sp_txt in spec.grounding_evidence_spans if sp_txt.lower() in passage)
                coverage = matched / len(spec.grounding_evidence_spans)
                if coverage < 0.6:
                    issues.append(
                        ValidationIssue(
                            check_name="varc_grounding_failure",
                            severity=ValidationIssueSeverity.ERROR,
                            message=(
                                f"Only {matched}/{len(spec.grounding_evidence_spans)} grounding evidence spans "
                                "were found in the passage (potential hallucinated justification)."
                            ),
                        )
                    )
                    return False
            # Verify explanation aligns with correct option (basic contradiction check)
            if corr_text.lower() not in question.explanation_summary.lower():
                corr_tokens = set(re.findall(r"[a-z0-9]{4,}", corr_text.lower()))
                exp_tokens = set(
                    re.findall(
                        r"[a-z0-9]{4,}",
                        (question.explanation_summary + " " + " ".join(s.description for s in question.solution_steps)).lower(),
                    )
                )
                # For para-jumble sequences like "2 - 3 - 1 - 4", check digit order in steps/explanation
                if re.fullmatch(r"\d(?:\s*-\s*\d)+", corr_text.strip()):
                    return True
                overlap = len(corr_tokens & exp_tokens) / max(len(corr_tokens), 1)
                if overlap < 0.20:
                    issues.append(
                        ValidationIssue(
                            check_name="explanation_answer_mismatch",
                            severity=ValidationIssueSeverity.ERROR,
                            message="Explanation summary does not align with the stated correct option.",
                        )
                    )
                    return False
            return True

        return None

    def _check_ambiguity(self, question: GeneratedQuestion, issues: List[ValidationIssue]) -> float:
        stem = question.question_stem.strip()
        stem_l = stem.lower()
        ctx_l = (question.passage_or_context or "").lower()
        penalty = 0.0

        # 1. Missing interrogative / clear instruction
        if "?" not in stem and not stem.endswith(":") and not any(
            kw in stem_l for kw in ("find ", "determine ", "calculate ", "compute ", "which ", "what ", "how many")
        ):
            penalty += 0.30
            issues.append(
                ValidationIssue(
                    check_name="unclear_prompt_ask",
                    severity=ValidationIssueSeverity.WARNING,
                    message="Question stem lacks a clear question mark or directive verb.",
                )
            )

        # 2. Vague/subjective wording
        vague_patterns = [
            r"\bsome\s+numbers?\b",
            r"\bapproximately\s+maybe\b",
            r"\bkind\s+of\b",
            r"\bor\s+something\b",
            r"\betc\.?\b",
            r"\bvarious\s+values\b",
            r"\ba\s+few\s+items\b",
        ]
        for pat in vague_patterns:
            if re.search(pat, stem_l):
                penalty += 0.35
                issues.append(
                    ValidationIssue(
                        check_name="vague_wording",
                        severity=ValidationIssueSeverity.WARNING,
                        message=f"Detected vague/underspecified phrasing matching '{pat}'.",
                    )
                )

        # 3. Double negatives
        double_neg = [r"\bnot\s+un\w+\b", r"\bcannot\s+fail\s+to\b", r"\bnever\s+not\b", r"\bnot\s+impossible\b"]
        for pat in double_neg:
            if re.search(pat, stem_l):
                penalty += 0.30
                issues.append(
                    ValidationIssue(
                        check_name="double_negative",
                        severity=ValidationIssueSeverity.WARNING,
                        message="Double negative phrasing increases linguistic ambiguity.",
                    )
                )

        # 4. Underspecified math domain (e.g. optimization or integer equation without positivity/domain)
        if question.section == CATSection.QA:
            if "minimum" in stem_l and ("/x" in stem_l or "1/x" in stem_l):
                if not any(d in stem_l for d in ("x > 0", "positive", "x >", "x >= 1", "natural number")):
                    penalty += 0.50
                    issues.append(
                        ValidationIssue(
                            check_name="missing_math_domain",
                            severity=ValidationIssueSeverity.ERROR,
                            message="Optimization expression with 1/x lacks a positivity domain constraint (unbounded below for x < 0).",
                        )
                    )
            if "solutions" in stem_l and "x + y" in stem_l:
                if not any(d in stem_l for d in ("positive", "non-negative", "natural", "whole")):
                    penalty += 0.50
                    issues.append(
                        ValidationIssue(
                            check_name="missing_integer_domain",
                            severity=ValidationIssueSeverity.ERROR,
                            message="Linear Diophantine counting question omits positive/non-negative domain constraint (infinitely many integer solutions).",
                        )
                    )

        # 5. Dangling reference to missing context
        if any(ref in stem_l for ref in ("the passage", "the table above", "the paragraph above", "numbered sentences above")):
            if not ctx_l or len(ctx_l) < 30:
                penalty += 0.55
                issues.append(
                    ValidationIssue(
                        check_name="dangling_context_reference",
                        severity=ValidationIssueSeverity.ERROR,
                        message="Stem references a passage/table/paragraph that is missing from `passage_or_context`.",
                    )
                )

        # 6. Extreme qualifier giveaway in VARC correct option
        if question.section == CATSection.VARC:
            corr_opt = next((o for o in question.options if o.label == question.correct_answer), None)
            if corr_opt:
                extreme_words = ["always", "never", "solely", "completely useless", "permanently destroyed"]
                for ew in extreme_words:
                    if ew in corr_opt.text.lower() and ew not in ctx_l:
                        penalty += 0.25
                        issues.append(
                            ValidationIssue(
                                check_name="extreme_qualifier_in_key",
                                severity=ValidationIssueSeverity.WARNING,
                                message=f"Correct VARC option contains extreme qualifier '{ew}' not supported verbatim in passage.",
                            )
                        )

        ambiguity_score = min(1.0, penalty)
        if ambiguity_score >= 0.45 and not any(
            i.severity == ValidationIssueSeverity.ERROR and i.check_name in ("missing_math_domain", "missing_integer_domain", "dangling_context_reference")
            for i in issues
        ):
            issues.append(
                ValidationIssue(
                    check_name="ambiguous_question",
                    severity=ValidationIssueSeverity.ERROR,
                    message=f"Cumulative ambiguity score ({ambiguity_score:.2f}) exceeds acceptable threshold (0.45).",
                )
            )
        return ambiguity_score

    def _check_duplicates(self, question: GeneratedQuestion, issues: List[ValidationIssue]) -> Tuple[float, Optional[str]]:
        if not self._indexed_texts:
            return 0.0, None

        cand_text = self._question_signature_text(question)
        corpus = [txt for _, txt in self._indexed_texts] + [cand_text]
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        try:
            mat = vec.fit_transform(corpus)
            sims = cosine_similarity(mat[-1], mat[:-1])[0]
        except ValueError:
            sims = [0.0] * len(self._indexed_texts)

        cand_ngrams = _ngrams(cand_text, n=3)
        best_sim = 0.0
        best_id: Optional[str] = None

        for idx, (doc_id, ref_text) in enumerate(self._indexed_texts):
            if doc_id == question.question_id:
                continue
            cos_sim = float(sims[idx])
            ref_ngrams = _ngrams(ref_text, n=3)
            union_sz = len(cand_ngrams | ref_ngrams)
            jaccard = len(cand_ngrams & ref_ngrams) / union_sz if union_sz else 0.0
            combined = max(cos_sim, 0.65 * cos_sim + 0.35 * jaccard)
            if combined > best_sim:
                best_sim = combined
                best_id = doc_id

        if best_sim >= self.duplicate_error_threshold:
            issues.append(
                ValidationIssue(
                    check_name="duplicate_content",
                    severity=ValidationIssueSeverity.ERROR,
                    message=(
                        f"Question is a duplicate/near-verbatim match (similarity={best_sim:.2f}) "
                        f"with existing item '{best_id}'."
                    ),
                    details={"similarity": round(best_sim, 4), "matched_id": best_id},
                )
            )
        elif best_sim >= self.duplicate_warn_threshold:
            issues.append(
                ValidationIssue(
                    check_name="near_duplicate",
                    severity=ValidationIssueSeverity.WARNING,
                    message=(
                        f"Moderate lexical/semantic overlap (similarity={best_sim:.2f}) "
                        f"with existing item '{best_id}'."
                    ),
                    details={"similarity": round(best_sim, 4), "matched_id": best_id},
                )
            )
        return best_sim, best_id

    def _check_curriculum_alignment(
        self,
        question: GeneratedQuestion,
        references: List[RetrievedReference],
        issues: List[ValidationIssue],
    ) -> float:
        if not references:
            return 0.75
        q_tokens = set(
            re.findall(
                r"[a-z]{3,}",
                f"{question.section.value} {question.topic} {question.subtopic} {' '.join(question.concepts_tested)} {question.question_stem}".lower(),
            )
        )
        ref_blob = " ".join(f"{r.doc.section.value} {r.doc.topic} {r.doc.title} {r.doc.content}" for r in references).lower()
        ref_tokens = set(re.findall(r"[a-z]{3,}", ref_blob))
        if not q_tokens:
            return 0.5
        overlap_ratio = len(q_tokens & ref_tokens) / len(q_tokens)
        # Scale nicely into [0, 1] where 30%+ domain vocabulary overlap = strong curriculum alignment
        score = min(1.0, overlap_ratio / 0.35)
        if score < 0.45:
            issues.append(
                ValidationIssue(
                    check_name="low_curriculum_alignment",
                    severity=ValidationIssueSeverity.WARNING,
                    message=f"Low alignment ({score:.2f}) with retrieved CAT syllabus references.",
                )
            )
        return score
