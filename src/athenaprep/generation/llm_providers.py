"""Pluggable LLM Provider Abstraction: OpenAI, Google Gemini, and Offline Procedural+SymPy."""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import List, Optional

from athenaprep.generation.prompts import SYSTEM_PROMPT, build_generation_prompt
from athenaprep.schemas import (
    GeneratedQuestion,
    QuestionRequest,
    RetrievedReference,
    ValidationIssue,
)


class BaseQuestionProvider(ABC):
    """Abstract interface for CAT question generation backends."""

    backend_name: str = "base"

    @abstractmethod
    def generate(
        self,
        request: QuestionRequest,
        references: List[RetrievedReference],
        question_id: str,
        attempt: int = 1,
        prior_issues: Optional[List[ValidationIssue]] = None,
    ) -> GeneratedQuestion:
        raise NotImplementedError


class OpenAIQuestionProvider(BaseQuestionProvider):
    """Live OpenAI structured JSON question generator."""

    def __init__(self, model: str = "gpt-4o-mini", api_key: Optional[str] = None) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.backend_name = f"openai:{model}"
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is required for OpenAIQuestionProvider.")
        from openai import OpenAI

        self._client = OpenAI(api_key=self.api_key)

    def generate(
        self,
        request: QuestionRequest,
        references: List[RetrievedReference],
        question_id: str,
        attempt: int = 1,
        prior_issues: Optional[List[ValidationIssue]] = None,
    ) -> GeneratedQuestion:
        user_prompt = build_generation_prompt(request, references, prior_issues)
        response = self._client.chat.completions.create(
            model=self.model,
            temperature=0.35 if attempt == 1 else 0.55,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        raw_text = response.choices[0].message.content or "{}"
        data = json.loads(raw_text)
        data["question_id"] = question_id
        data["retrieved_reference_ids"] = [r.doc.doc_id for r in references]
        data["generator_backend"] = self.backend_name
        data["generation_attempt"] = attempt
        return GeneratedQuestion.model_validate(data)


class GeminiQuestionProvider(BaseQuestionProvider):
    """Live Google Gemini structured JSON question generator."""

    def __init__(self, model: str = "gemini-2.0-flash", api_key: Optional[str] = None) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.backend_name = f"gemini:{model}"
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY or GOOGLE_API_KEY is required for GeminiQuestionProvider.")
        from google import genai
        from google.genai import types

        self._client = genai.Client(api_key=self.api_key)
        self._types = types

    def generate(
        self,
        request: QuestionRequest,
        references: List[RetrievedReference],
        question_id: str,
        attempt: int = 1,
        prior_issues: Optional[List[ValidationIssue]] = None,
    ) -> GeneratedQuestion:
        user_prompt = build_generation_prompt(request, references, prior_issues)
        resp = self._client.models.generate_content(
            model=self.model,
            contents=f"{SYSTEM_PROMPT}\n\n{user_prompt}",
            config=self._types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.35 if attempt == 1 else 0.55,
            ),
        )
        data = json.loads(resp.text or "{}")
        data["question_id"] = question_id
        data["retrieved_reference_ids"] = [r.doc.doc_id for r in references]
        data["generator_backend"] = self.backend_name
        data["generation_attempt"] = attempt
        return GeneratedQuestion.model_validate(data)
