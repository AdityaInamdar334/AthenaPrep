# AthenaPrep — AI-Powered CAT Question Generation & Validation System

**AthenaPrep** is an end-to-end Python prototype for generating, retrieving reference grounding for, and rigorously validating **CAT-style (Common Admission Test)** practice questions across **Quantitative Aptitude (QA)**, **Verbal Ability & Reading Comprehension (VARC)**, and **Data Interpretation & Logical Reasoning (DILR)** at **Easy, Medium, and Hard** difficulty levels.

![AthenaPrep System Architecture](docs/figures/architecture_diagram.png)

---

## Key Capabilities & Deliverables

| Deliverable | Location | Highlights |
| :--- | :--- | :--- |
| **Working AI Prototype** | [`src/athenaprep/`](src/athenaprep/) | Modular Python package with Hybrid RAG, pluggable LLM/Offline-SymPy generators, and 5-layer validator |
| **24 Validated CAT Questions** | [`data/outputs/generated_questions_24.json`](data/outputs/generated_questions_24.json) & [`.md`](data/outputs/generated_questions_24.md) | 10 QA, 7 VARC, 7 DILR across Easy (8), Medium (8), Hard (8) with step-by-step solutions & distractor rationales |
| **CAT Reference Knowledge Base** | [`data/knowledge_base/cat_reference_corpus.json`](data/knowledge_base/cat_reference_corpus.json) | 21 curated syllabus, exemplar, difficulty rubric, and distractor-taxonomy reference documents |
| **Evaluation Report & Rubric** | [`data/outputs/evaluation_report.json`](data/outputs/evaluation_report.json) | Retrieval ablation (MRR/NDCG@3), 5-dimension rubric scores, 12-case adversarial validator benchmark, difficulty confusion matrix |
| **PDF Technical Documentation** | [`docs/AthenaPrep_Technical_Documentation.pdf`](docs/AthenaPrep_Technical_Documentation.pdf) | Full architecture, evaluation charts, error analysis, HITL QA workflow, limitations, and sample solutions |
| **Unit & Integration Tests** | [`tests/test_pipeline.py`](tests/test_pipeline.py) | Automated verification of retrieval, generation, SymPy key verification, ambiguity, deduplication, and end-to-end flow |
| **Sample Inputs & CLI Demo** | [`data/samples/sample_input_requests.json`](data/samples/sample_input_requests.json) & [`scripts/run_demo.py`](scripts/run_demo.py) | One-command runnable demonstration |

---

## Technical Architecture

1. **Hybrid Retrieval Engine (`src/athenaprep/retrieval/hybrid_retriever.py`)**:
   - **Sparse**: Okapi BM25 with CAT-aware tokenization (preserving math symbols like `40%`, `x^2`, `gcd`).
   - **Dense**: TF-IDF + TruncatedSVD (LSA) normalized embeddings with automatic **FAISS `IndexFlatIP`** acceleration when `faiss-cpu` is installed (seamless NumPy cosine fallback otherwise).
   - **Fusion & Diversity**: Reciprocal Rank Fusion (**RRF**, `k=60`) with section metadata gating and **Maximal Marginal Relevance (MMR, `lambda=0.85`)**.
2. **Structured AI Question Generator (`src/athenaprep/generation/`)**:
   - Enforces strict **Pydantic v2** output contracts (`GeneratedQuestion`, `AnswerOption`, `SolutionStep`, `VerificationSpec`).
   - Supports **OpenAI (`gpt-4o-mini`)**, **Google Gemini (`gemini-2.0-flash`)**, and a deterministic **Offline Procedural + SymPy** engine (zero API keys required for reproducible evaluation).
   - Includes a **validation-guided repair loop** (up to 2 retries feeding `ValidationIssue` diagnostics back to the generator).
3. **5-Layer Validation & Verification Engine (`src/athenaprep/validation/validator.py`)**:
   - **Layer 1 (Structural & Option Integrity)**: 4 unique options, valid key, duplicate-option check, and option-length giveaway bias (`>2.2x`).
   - **Layer 2 (Independent Answer-Key Verification)**:
     - **QA & Numerical DILR**: Independent **SymPy** symbolic evaluation verifying the stated key matches the computed answer and no distractor collides with it.
     - **DILR Puzzles**: Deterministic constraint-rule & context-sufficiency check.
     - **VARC**: Grounding-evidence span verification against the passage (`>=60%` coverage) and explanation-answer alignment.
   - **Layer 3 (Ambiguity & Domain Detector)**: Flags missing math positivity/integer domains (e.g., `4x + 9/x` without `x > 0`), dangling context references, vague phrases, double negatives, and unsupported extreme VARC qualifiers.
   - **Layer 4 (Duplicate & Near-Duplicate Gate)**: TF-IDF `(1,2)`-gram cosine similarity + 3-gram Jaccard overlap against both the Reference KB and accepted questions (`>=0.80` error, `>=0.65` warning).
   - **Layer 5 (Curriculum Alignment & Difficulty Classifier)**: Reference overlap check + independent cognitive-load difficulty classifier (`Easy` / `Medium` / `Hard`).

---

## Evaluation Results

### Summary Metrics (24-Question Dataset + Benchmarks)

| Metric | Observed Result |
| :--- | :--- |
| **Questions Generated** | **24** (10 QA, 7 VARC, 7 DILR) |
| **Automated Validation Pass Rate** | **100.0%** (24 / 24) |
| **Independent Answer-Key Verified Rate** | **100.0%** (24 / 24) |
| **Mean 5-Dimension Academic Rubric Score** | **4.94 / 5.00** |
| **Hybrid RRF Retrieval (MRR / Recall@3 / NDCG@3)** | **1.000 / 1.000 / 0.992** |
| **Hybrid RRF + MMR Retrieval (MRR / Recall@3 / NDCG@3)** | **1.000 / 0.850 / 0.884** *(diversity trade-off)* |
| **Adversarial Fault Detection (12 cases: 9 faulty, 3 clean)** | **Precision = 1.00, Recall = 1.00, F1 = 1.00** |
| **Difficulty Classification Exact Accuracy** | **79.2%** (19/24 exact; **100%** within ±1 tier, 0 Easy↔Hard inversions) |

![Retrieval Quality Ablation](docs/figures/retrieval_ablation.png)
![Adversarial Validation and Difficulty Calibration](docs/figures/validation_and_difficulty.png)
![5-Dimension Rubric Scores](docs/figures/rubric_scores.png)

---

## Error Analysis & Key Findings

1. **Difficulty Drift on Adjacent Tiers (5/24 items)**: 4-step Easy arithmetic and arrangement items (`CAT-QA-001`, `CAT-DILR-019`, `CAT-DILR-020`) were classified as `Medium` by the cognitive-load heuristic. *Improvement*: Calibrate difficulty with historical student accuracy (`p`-values) and IRT item parameters.
2. **VARC Option-Length Giveaway Bias (1/24 items)**: On `CAT-VARC-014` (Para Summary), the validator flagged an `option_length_bias` warning because the nuanced correct summary was `>2.2x` longer than distractors. *Improvement*: Enforce ±20% option word-count parity in generation prompts.
3. **Relevance vs. Diversity Trade-off in MMR**: Pure Hybrid RRF achieves `1.00` Recall@3, while MMR (`lambda=0.85`) intentionally trades `0.15` recall on redundant concept+exemplar pairs to surface global distractor and difficulty rubrics in a 3-document prompt budget.
4. **Human-in-the-Loop (HITL) QA Workflow**: Items are routed into 3 tiers — **Auto-Reject & Regenerate** (any `ERROR`), **Mandatory SME Review Queue** (confidence `<0.82` or `>=2` warnings), and **Auto-Approve + 15% Stratified Weekly Audit** (2 SMEs, target Cohen's $\kappa \ge 0.80$, followed by post-pilot CTT/IRT calibration).

---

## Setup & Usage

### 1. Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

*(Optional)* Configure live LLM generation by copying `.env.example` to `.env` and setting `ATHENAPREP_PROVIDER=openai` (with `OPENAI_API_KEY`) or `ATHENAPREP_PROVIDER=gemini` (with `GEMINI_API_KEY`). Without API keys, AthenaPrep runs 100% offline using the deterministic SymPy-backed engine.

### 2. Run the Interactive CLI Demo
```bash
python3 scripts/run_demo.py
```

### 3. Regenerate the 24-Question Dataset, Evaluation Report & PDF Docs
```bash
python3 scripts/generate_dataset_and_eval.py
python3 scripts/generate_charts_and_pdf.py
```

### 4. Run Automated Unit & Integration Tests
```bash
python3 -m unittest discover -s tests -v
```

---

## Sample Input & Structured Output

**Sample Input (`QuestionRequest`)**:
```json
{
  "section": "Quantitative Aptitude",
  "topic": "Algebra",
  "subtopic": "AM-GM Inequalities",
  "difficulty": "Hard",
  "question_format": "MCQ",
  "seed": 108,
  "top_k_references": 3
}
```

**Sample Validated Output (abbreviated)**:
```json
{
  "question_id": "CAT-QA-008",
  "section": "Quantitative Aptitude",
  "topic": "Algebra",
  "subtopic": "Inequalities & AM-GM Optimization",
  "difficulty": "Hard",
  "question_stem": "For all positive real numbers x > 0, what is the minimum possible value of the expression f(x) = 4x + 9/x + 5?",
  "correct_answer": "C",
  "verification_spec": {
    "verifier_type": "sympy_expr",
    "sympy_expression": "2 * sqrt(4 * 9) + 5",
    "expected_numeric_value": 17.0
  },
  "validation": {
    "passed": true,
    "answer_key_verified": true,
    "overall_confidence": 1.0,
    "routing_decision": "AUTO_APPROVE_AUDIT_SAMPLE"
  }
}
```

---

## Assumptions, Limitations & Dependencies

- **Reference Data**: Uses an original 21-document educational corpus modeled on the official CAT syllabus (avoiding copyrighted past-exam reproduction); designed to scale to larger institutional corpora via FAISS or ChromaDB.
- **Verification Scope**: SymPy provides exact symbolic verification for algebraic/numeric QA and DI; complex multi-table DILR uniqueness and subtle VARC inference would further benefit from a Z3/SAT solver and a cross-model NLI entailment judge in production.
- **Core Dependencies**: Python `>=3.10`, `pydantic`, `numpy`, `scipy`, `scikit-learn`, `sympy`, `matplotlib`, `reportlab`. Optional: `openai`, `google-genai`, `langchain`, `faiss-cpu`, `chromadb`.
