"""High-level RAG Question Generator orchestrating retrieval, generation, and validation-guided retries."""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

from athenaprep.generation.llm_providers import (
    BaseQuestionProvider,
    GeminiQuestionProvider,
    OpenAIQuestionProvider,
)
from athenaprep.generation.offline_bank import OfflineProceduralProvider
from athenaprep.retrieval import HybridCATRetriever
from athenaprep.schemas import (
    GeneratedQuestion,
    QuestionRequest,
    RetrievedReference,
    ValidationResult,
)


def create_provider(provider_name: Optional[str] = None) -> BaseQuestionProvider:
    """Factory that instantiates the configured LLM provider with safe offline fallback."""
    chosen = (provider_name or os.environ.get("ATHENAPREP_PROVIDER", "offline")).lower().strip()
    if chosen == "openai" and os.environ.get("OPENAI_API_KEY"):
        return OpenAIQuestionProvider(model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))
    if chosen == "gemini" and (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        return GeminiQuestionProvider(model=os.environ.get("GEMINI_MODEL", "gemini-2.0-flash"))
    return OfflineProceduralProvider()


class CATQuestionGenerator:
    """
    End-to-end RAG-grounded CAT Question Generator with optional validation-guided
    self-correction loop.
    """

    def __init__(
        self,
        retriever: HybridCATRetriever,
        provider: Optional[BaseQuestionProvider] = None,
    ) -> None:
        self.retriever = retriever
        self.provider = provider or create_provider()
        self._seq = 0

    def _next_id(self, section_code: str) -> str:
        self._seq += 1
        return f"CAT-{section_code}-{self._seq:03d}"

    def generate_one(
        self,
        request: QuestionRequest,
        validator=None,
        max_retries: int = 2,
    ) -> Tuple[GeneratedQuestion, List[RetrievedReference], Optional[ValidationResult]]:
        query = f"{request.section.value} {request.topic} {request.subtopic or ''} {request.difficulty.value}"
        references = self.retriever.retrieve(
            query=query,
            top_k=request.top_k_references,
            section=request.section,
            difficulty=request.difficulty,
        )

        sec_code = {"Quantitative Aptitude": "QA", "Verbal Ability & Reading Comprehension": "VARC", "Data Interpretation & Logical Reasoning": "DILR"}[
            request.section.value
        ]
        qid = self._next_id(sec_code)

        prior_issues = None
        last_question: Optional[GeneratedQuestion] = None
        last_validation: Optional[ValidationResult] = None

        for attempt in range(1, max_retries + 2):
            question = self.provider.generate(
                request=request,
                references=references,
                question_id=qid,
                attempt=attempt,
                prior_issues=prior_issues,
            )
            last_question = question
            if validator is None:
                return question, references, None

            val_result: ValidationResult = validator.validate(question, references=references)
            last_validation = val_result
            if val_result.passed:
                return question, references, val_result
            prior_issues = val_result.issues

        assert last_question is not None
        return last_question, references, last_validation
