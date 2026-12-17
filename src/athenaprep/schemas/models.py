"""Core Pydantic v2 data schemas for AthenaPrep."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class CATSection(str, Enum):
    QA = "Quantitative Aptitude"
    VARC = "Verbal Ability & Reading Comprehension"
    DILR = "Data Interpretation & Logical Reasoning"


class DifficultyLevel(str, Enum):
    EASY = "Easy"
    MEDIUM = "Medium"
    HARD = "Hard"


class QuestionFormat(str, Enum):
    MCQ = "MCQ"
    TITA = "TITA"  # Type In The Answer (standard CAT format)


class AnswerOption(BaseModel):
    label: Literal["A", "B", "C", "D"]
    text: str = Field(..., min_length=1)
    distractor_rationale: Optional[str] = Field(
        default=None,
        description="Academic explanation of the common student error that leads to this distractor.",
    )


class SolutionStep(BaseModel):
    step_number: int = Field(..., ge=1)
    description: str = Field(..., min_length=3)
    expression: Optional[str] = Field(
        default=None, description="Optional mathematical or logical expression."
    )


class VerificationSpec(BaseModel):
    """Structured machine-verifiable specification attached to generated questions."""

    verifier_type: Literal["sympy_expr", "dilr_constraints", "varc_grounding", "none"] = "none"
    sympy_expression: Optional[str] = Field(
        default=None,
        description="Python/SymPy expression evaluating to the exact expected numerical answer.",
    )
    expected_numeric_value: Optional[float] = None
    tolerance: float = Field(default=1e-4, ge=0.0)
    constraints_code: Optional[str] = Field(
        default=None,
        description="Structured verification payload for DILR constraint checking.",
    )
    grounding_evidence_spans: List[str] = Field(
        default_factory=list,
        description="Key supporting phrases from the passage/reference for VARC grounding.",
    )


class QuestionRequest(BaseModel):
    """Input specification for generating a CAT-style question."""

    section: CATSection
    topic: str = Field(..., min_length=2)
    subtopic: Optional[str] = None
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    question_format: QuestionFormat = QuestionFormat.MCQ
    seed: Optional[int] = None
    top_k_references: int = Field(default=3, ge=1, le=10)


class GeneratedQuestion(BaseModel):
    """Structured output schema for a single generated CAT question."""

    question_id: str
    section: CATSection
    topic: str
    subtopic: str
    difficulty: DifficultyLevel
    question_format: QuestionFormat = QuestionFormat.MCQ
    passage_or_context: Optional[str] = Field(
        default=None,
        description="Reading passage (VARC) or data table/scenario (DILR) when applicable.",
    )
    question_stem: str = Field(..., min_length=15)
    options: List[AnswerOption] = Field(default_factory=list)
    correct_answer: str = Field(
        ..., description="Option label ('A'-'D') for MCQ, or exact value for TITA."
    )
    explanation_summary: str = Field(..., min_length=20)
    solution_steps: List[SolutionStep] = Field(..., min_length=2)
    concepts_tested: List[str] = Field(default_factory=list)
    estimated_time_seconds: int = Field(default=120, ge=30, le=600)
    retrieved_reference_ids: List[str] = Field(default_factory=list)
    verification_spec: VerificationSpec = Field(default_factory=VerificationSpec)
    generator_backend: str = "offline_procedural"
    generation_attempt: int = Field(default=1, ge=1)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @field_validator("options")
    @classmethod
    def validate_options_labels(cls, v: List[AnswerOption]) -> List[AnswerOption]:
        if v:
            labels = [opt.label for opt in v]
            if len(labels) != len(set(labels)):
                raise ValueError("Duplicate option labels detected.")
        return v


class ValidationIssueSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class ValidationIssue(BaseModel):
    check_name: str
    severity: ValidationIssueSeverity
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class ReviewRoutingDecision(str, Enum):
    AUTO_APPROVE_AUDIT_SAMPLE = "AUTO_APPROVE_AUDIT_SAMPLE"
    SME_REVIEW_REQUIRED = "SME_REVIEW_REQUIRED"
    AUTO_REJECT_REGENERATE = "AUTO_REJECT_REGENERATE"


class ValidationResult(BaseModel):
    """Comprehensive output of the multi-layer validation pipeline."""

    question_id: str
    passed: bool
    overall_confidence: float = Field(..., ge=0.0, le=1.0)
    answer_key_verified: Optional[bool] = None
    ambiguity_score: float = Field(..., ge=0.0, le=1.0, description="0=clear, 1=highly ambiguous")
    max_duplicate_similarity: float = Field(..., ge=0.0, le=1.0)
    most_similar_id: Optional[str] = None
    curriculum_alignment_score: float = Field(..., ge=0.0, le=1.0)
    predicted_difficulty: DifficultyLevel
    difficulty_match: bool
    issues: List[ValidationIssue] = Field(default_factory=list)
    routing_decision: ReviewRoutingDecision


class RubricScores(BaseModel):
    """5-dimension academic quality evaluation rubric (1-5 scale)."""

    factual_accuracy: float = Field(..., ge=1.0, le=5.0)
    syllabus_alignment: float = Field(..., ge=1.0, le=5.0)
    explanation_quality: float = Field(..., ge=1.0, le=5.0)
    distractor_and_clarity: float = Field(..., ge=1.0, le=5.0)
    difficulty_calibration: float = Field(..., ge=1.0, le=5.0)
    weighted_score: float = Field(..., ge=1.0, le=5.0)


class ReferenceDocument(BaseModel):
    """Document stored in the CAT reference knowledge base."""

    doc_id: str
    doc_type: Literal["syllabus_concept", "exemplar_question", "difficulty_rubric", "distractor_pattern"]
    section: CATSection
    topic: str
    difficulty: Optional[DifficultyLevel] = None
    title: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievedReference(BaseModel):
    doc: ReferenceDocument
    bm25_score: float
    dense_score: float
    rrf_score: float
