"""Offline Procedural & SymPy-Backed CAT Question Provider (QA, VARC, DILR)."""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Callable, Dict, List, Optional, Tuple

from athenaprep.generation.llm_providers import BaseQuestionProvider
from athenaprep.schemas import (
    AnswerOption,
    CATSection,
    DifficultyLevel,
    GeneratedQuestion,
    QuestionFormat,
    QuestionRequest,
    RetrievedReference,
    SolutionStep,
    ValidationIssue,
    VerificationSpec,
)


def _shuffle_options(
    correct_text: str,
    distractors: List[Tuple[str, str]],
    rng: random.Random,
) -> Tuple[List[AnswerOption], str]:
    """Shuffle correct answer + 3 distractors into A-D labels without duplicates."""
    entries: List[Tuple[str, Optional[str], bool]] = [(correct_text, None, True)]
    seen = {correct_text.strip().lower()}
    for d_text, rationale in distractors:
        if d_text.strip().lower() not in seen:
            entries.append((d_text, rationale, False))
            seen.add(d_text.strip().lower())
    rng.shuffle(entries)
    labels = ["A", "B", "C", "D"]
    options: List[AnswerOption] = []
    correct_label = "A"
    for lbl, (txt, rat, is_corr) in zip(labels, entries):
        options.append(AnswerOption(label=lbl, text=txt, distractor_rationale=rat))
        if is_corr:
            correct_label = lbl
    return options, correct_label


# =============================================================================
# QUANTITATIVE APTITUDE (10 Parametric SymPy-Verified Builders)
# =============================================================================

def _qa_profit_loss(rng: random.Random, diff: DifficultyLevel) -> Dict:
    markup = rng.choice([30, 40, 50, 60])
    discount = rng.choice([10, 15, 20, 25])
    # Exact profit % = markup - discount - markup*discount/100
    ans_val = Fraction(markup - discount) - Fraction(markup * discount, 100)
    ans_float = float(ans_val)
    fmt = lambda x: f"{int(x)}%" if float(x).is_integer() else f"{x:.2f}%"

    naive = markup - discount
    wrong_base = round((ans_float / (100 + ans_float)) * 100, 2) if (100 + ans_float) != 0 else naive + 2
    alt_trap = round(markup - discount + (markup * discount) / 100.0, 2)

    options, corr = _shuffle_options(
        fmt(ans_float),
        [
            (fmt(naive), "Naive subtraction (markup% - discount%) ignoring that discount applies to marked price."),
            (fmt(wrong_base), "Computed profit margin on selling price instead of cost price."),
            (fmt(alt_trap), "Added the interaction term instead of subtracting it."),
        ],
        rng,
    )
    return {
        "topic": "Arithmetic",
        "subtopic": "Profit, Loss & Successive Discounts",
        "question_stem": (
            f"A wholesale retailer marks up the price of an electronic component by {markup}% above its cost price "
            f"and subsequently offers a seasonal discount of {discount}% on the marked price. "
            f"What is the retailer's net percentage profit on the transaction?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Assuming a cost price of Rs. 100, the marked price becomes Rs. {100 + markup}. "
            f"Applying a {discount}% discount on Rs. {100 + markup} yields a selling price of Rs. {100 + ans_float:g}, "
            f"giving a net profit of {fmt(ans_float)}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Assume Cost Price (CP) = 100 for clean percentage scaling.", expression="CP = 100"),
            SolutionStep(step_number=2, description=f"Compute Marked Price (MP) after a {markup}% markup.", expression=f"MP = 100 * (1 + {markup}/100) = {100 + markup}"),
            SolutionStep(step_number=3, description=f"Apply the {discount}% discount on MP to obtain Selling Price (SP).", expression=f"SP = {100 + markup} * (1 - {discount}/100) = {100 + ans_float:g}"),
            SolutionStep(step_number=4, description="Calculate net profit percentage over CP.", expression=f"Profit% = ({100 + ans_float:g} - 100) = {fmt(ans_float)}"),
        ],
        "concepts_tested": ["Markup and Discount", "Successive Percentage Change", "Cost Price Base"],
        "estimated_time_seconds": 75,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"{markup} - {discount} - ({markup}*{discount})/100",
            expected_numeric_value=ans_float,
        ),
    }


def _qa_tsd_harmonic(rng: random.Random, diff: DifficultyLevel) -> Dict:
    v1, v2 = rng.choice([(40, 60), (30, 60), (45, 90), (20, 30), (60, 90)])
    ans_val = Fraction(2 * v1 * v2, v1 + v2)
    ans_float = float(ans_val)
    fmt = lambda x: f"{int(x)} km/h" if float(x).is_integer() else f"{x:.1f} km/h"

    arith_mean = (v1 + v2) / 2.0
    geom_mean = round(math.sqrt(v1 * v2), 1)
    diff_trap = round(ans_float + 4.0, 1)

    options, corr = _shuffle_options(
        fmt(ans_float),
        [
            (fmt(arith_mean), "Used simple arithmetic mean (v1+v2)/2 instead of harmonic mean for equal distances."),
            (fmt(geom_mean), "Used geometric mean sqrt(v1*v2) instead of total distance divided by total time."),
            (fmt(diff_trap), "Miscomputed combined travel time fraction."),
        ],
        rng,
    )
    return {
        "topic": "Arithmetic",
        "subtopic": "Time, Speed & Distance",
        "question_stem": (
            f"An express logistics truck travels from City P to City Q along a fixed highway at a uniform speed of {v1} km/h "
            f"and immediately returns from City Q to City P along the exact same route at a uniform speed of {v2} km/h. "
            f"What is the truck's average speed (in km/h) for the entire round trip?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Because the onward and return distances are identical, average speed equals the harmonic mean "
            f"2*v1*v2/(v1+v2) = 2*{v1}*{v2}/({v1}+{v2}) = {fmt(ans_float)}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Let the one-way distance between City P and City Q be D km.", expression="Total Distance = 2D"),
            SolutionStep(step_number=2, description="Express total travel time as the sum of onward and return times.", expression=f"T = D/{v1} + D/{v2} = D*({v1 + v2})/({v1 * v2})"),
            SolutionStep(step_number=3, description="Divide total distance by total time to get average speed.", expression=f"Avg Speed = 2D / T = (2 * {v1} * {v2}) / ({v1} + {v2}) = {ans_float:g}"),
        ],
        "concepts_tested": ["Average Speed", "Harmonic Mean", "Constant Distance"],
        "estimated_time_seconds": 80,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"(2 * {v1} * {v2}) / ({v1} + {v2})",
            expected_numeric_value=ans_float,
        ),
    }


def _qa_time_work_pipes(rng: random.Random, diff: DifficultyLevel) -> Dict:
    a, b, c = rng.choice([(12, 15, 20), (10, 15, 30), (12, 18, 36), (15, 20, 60)])
    # Pipe A and B fill, Pipe C empties. Net rate = 1/a + 1/b - 1/c
    net_rate = Fraction(1, a) + Fraction(1, b) - Fraction(1, c)
    ans_val = Fraction(1, net_rate)
    ans_float = float(ans_val)
    fmt = lambda x: f"{int(x)} hours" if float(x).is_integer() else f"{x:.2f} hours"

    all_add = float(Fraction(1, Fraction(1, a) + Fraction(1, b) + Fraction(1, c)))
    only_ab = float(Fraction(1, Fraction(1, a) + Fraction(1, b)))
    off_by_one = round(ans_float + 2.0, 2)

    options, corr = _shuffle_options(
        fmt(ans_float),
        [
            (fmt(all_add), "Added the outlet pipe's rate instead of subtracting it."),
            (fmt(only_ab), "Ignored the outlet pipe C while computing combined filling rate."),
            (fmt(off_by_one), "Arithmetic slip while inverting the combined LCM rate."),
        ],
        rng,
    )
    lcm_val = math.lcm(a, b, c)
    return {
        "topic": "Arithmetic",
        "subtopic": "Time & Work (Pipes and Cisterns)",
        "question_stem": (
            f"Two inlet pipes A and B can independently fill an industrial storage tank in {a} hours and {b} hours respectively, "
            f"while an outlet drain pipe C can completely empty the full tank in {c} hours. "
            f"If all three pipes are opened simultaneously when the tank is empty, in how many hours will the tank be completely full?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Taking tank capacity as LCM({a}, {b}, {c}) = {lcm_val} units, the net filling rate is "
            f"{lcm_val // a} + {lcm_val // b} - {lcm_val // c} = {lcm_val // a + lcm_val // b - lcm_val // c} units/hour, "
            f"filling the tank in {fmt(ans_float)}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Let total tank capacity equal LCM of individual times.", expression=f"Capacity = LCM({a}, {b}, {c}) = {lcm_val} units"),
            SolutionStep(step_number=2, description="Compute hourly work rate for each pipe (outlet is negative).", expression=f"Rate_A = +{lcm_val // a}, Rate_B = +{lcm_val // b}, Rate_C = -{lcm_val // c}"),
            SolutionStep(step_number=3, description="Sum the rates to get net hourly inflow.", expression=f"Net Rate = {lcm_val // a + lcm_val // b - lcm_val // c} units/hour"),
            SolutionStep(step_number=4, description="Divide total capacity by net hourly inflow.", expression=f"Time = {lcm_val} / {lcm_val // a + lcm_val // b - lcm_val // c} = {ans_float:g} hours"),
        ],
        "concepts_tested": ["Pipes and Cisterns", "LCM Work Method", "Net Rate"],
        "estimated_time_seconds": 100,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"1 / (1/{a} + 1/{b} - 1/{c})",
            expected_numeric_value=ans_float,
        ),
    }


def _qa_mixtures_replacement(rng: random.Random, diff: DifficultyLevel) -> Dict:
    vol, draw, n = rng.choice([(80, 16, 3), (100, 20, 3), (50, 10, 3), (125, 25, 3)])
    ans_val = vol * (Fraction(vol - draw, vol) ** n)
    ans_float = float(ans_val)
    fmt = lambda x: f"{int(x)} liters" if float(x).is_integer() else f"{x:.2f} liters"

    linear_trap = vol - draw * n
    two_step_trap = float(vol * (Fraction(vol - draw, vol) ** (n - 1)))
    water_trap = vol - ans_float

    options, corr = _shuffle_options(
        fmt(ans_float),
        [
            (fmt(linear_trap), "Assumed a constant amount of pure acid is removed in every iteration (linear subtraction)."),
            (fmt(two_step_trap), "Applied the replacement formula only twice instead of three times."),
            (fmt(water_trap), "Reported the volume of water instead of the remaining pure acid."),
        ],
        rng,
    )
    return {
        "topic": "Arithmetic",
        "subtopic": "Mixtures & Repeated Replacement",
        "question_stem": (
            f"A laboratory vessel initially contains {vol} liters of pure acid. "
            f"{draw} liters of the liquid are drawn out and replaced with an equal volume of pure water. "
            f"This exact process of drawing {draw} liters of the resulting mixture and replacing it with water is performed "
            f"a total of {n} times. How many liters of pure acid remain in the vessel after the {n}th operation?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Each operation retains a fraction ({vol}-{draw})/{vol} = {Fraction(vol - draw, vol)} of the existing acid. "
            f"After {n} operations, remaining acid = {vol} * ({Fraction(vol - draw, vol)})^{n} = {fmt(ans_float)}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Identify the retention factor per replacement operation.", expression=f"Retention factor = ({vol} - {draw}) / {vol} = {Fraction(vol - draw, vol)}"),
            SolutionStep(step_number=2, description=f"Apply the multiplicative factor across {n} independent cycles.", expression=f"Acid_final = {vol} * ({Fraction(vol - draw, vol)})^{n}"),
            SolutionStep(step_number=3, description="Evaluate the exact remaining volume of pure acid.", expression=f"Acid_final = {ans_float:g} liters"),
        ],
        "concepts_tested": ["Repeated Replacement", "Geometric Decay", "Mixtures"],
        "estimated_time_seconds": 135,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"{vol} * ((({vol} - {draw}) / {vol}) ** {n})",
            expected_numeric_value=ans_float,
        ),
    }


def _qa_quadratic_vieta(rng: random.Random, diff: DifficultyLevel) -> Dict:
    s, p = rng.choice([(7, 10), (9, 14), (11, 24), (8, 12)])
    # x^2 - s*x + p = 0 -> find alpha^2 + beta^2 = s^2 - 2p
    ans = s * s - 2 * p
    options, corr = _shuffle_options(
        str(ans),
        [
            (str(s * s), "Computed (alpha + beta)^2 without subtracting 2*alpha*beta."),
            (str(s * s + 2 * p), "Added 2*alpha*beta instead of subtracting it."),
            (str(s * s - p), "Subtracted only 1*alpha*beta instead of 2*alpha*beta."),
        ],
        rng,
    )
    return {
        "topic": "Algebra",
        "subtopic": "Quadratic Equations & Vieta's Formulas",
        "question_stem": (
            f"If alpha and beta are the two roots of the quadratic equation x^2 - {s}x + {p} = 0, "
            f"what is the exact value of alpha^2 + beta^2?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"By Vieta's formulas, alpha + beta = {s} and alpha*beta = {p}. "
            f"Therefore, alpha^2 + beta^2 = (alpha + beta)^2 - 2*alpha*beta = {s}^2 - 2({p}) = {ans}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Extract sum and product of roots using Vieta's formulas.", expression=f"alpha + beta = {s}, alpha * beta = {p}"),
            SolutionStep(step_number=2, description="Rewrite alpha^2 + beta^2 using the algebraic identity.", expression="alpha^2 + beta^2 = (alpha + beta)^2 - 2*alpha*beta"),
            SolutionStep(step_number=3, description="Substitute values and simplify.", expression=f"{s}^2 - 2*{p} = {s*s} - {2*p} = {ans}"),
        ],
        "concepts_tested": ["Quadratic Equations", "Vieta's Formulas", "Symmetric Root Identities"],
        "estimated_time_seconds": 65,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"({s})**2 - 2*({p})",
            expected_numeric_value=float(ans),
        ),
    }


def _qa_algebra_log_gp(rng: random.Random, diff: DifficultyLevel) -> Dict:
    base, k_terms = rng.choice([(2, 6), (2, 8), (3, 5), (2, 7)])
    # Sum_{i=1}^{k} log_base(base^i) = 1 + 2 + ... + k = k(k+1)/2
    ans = k_terms * (k_terms + 1) // 2
    options, corr = _shuffle_options(
        str(ans),
        [
            (str(k_terms * (k_terms - 1) // 2), "Summed from 0 to k-1 instead of 1 to k (off-by-one error)."),
            (str(base ** k_terms), "Confused the sum of logarithms with the product term itself."),
            (str(k_terms * k_terms), "Used k^2 instead of k(k+1)/2 for the arithmetic sum."),
        ],
        rng,
    )
    return {
        "topic": "Algebra",
        "subtopic": "Logarithms & Progressions",
        "question_stem": (
            f"A geometric progression has first term a_1 = {base} and common ratio r = {base}. "
            f"What is the value of the sum S = log_{base}(a_1) + log_{base}(a_2) + ... + log_{base}(a_{k_terms})?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"The i-th term is a_i = {base}^i, so log_{base}(a_i) = i. "
            f"The sum reduces to 1 + 2 + ... + {k_terms} = {k_terms}*{k_terms + 1}/2 = {ans}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Write the general term of the geometric progression.", expression=f"a_i = a_1 * r^(i-1) = {base}^i"),
            SolutionStep(step_number=2, description=f"Apply logarithm base {base} to each term.", expression=f"log_{base}(a_i) = log_{base}({base}^i) = i"),
            SolutionStep(step_number=3, description=f"Sum the first {k_terms} positive integers.", expression=f"S = {k_terms} * ({k_terms} + 1) / 2 = {ans}"),
        ],
        "concepts_tested": ["Logarithms", "Geometric Progression", "Arithmetic Series Sum"],
        "estimated_time_seconds": 95,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"{k_terms} * ({k_terms} + 1) / 2",
            expected_numeric_value=float(ans),
        ),
    }


def _qa_algebra_am_gm(rng: random.Random, diff: DifficultyLevel) -> Dict:
    a, b, c = rng.choice([(4, 9, 5), (9, 16, 3), (4, 25, 7), (16, 9, 6)])
    # Minimize f(x) = a*x + b/x + c for x > 0 -> 2*sqrt(a*b) + c
    ans = int(2 * math.isqrt(a * b) + c)
    options, corr = _shuffle_options(
        str(ans),
        [
            (str(int(math.isqrt(a * b) + c)), "Omitted the factor of 2 in the AM-GM inequality a*x + b/x >= 2*sqrt(a*b)."),
            (str(a + b + c), "Evaluated f(1) assuming minimum always occurs at x = 1."),
            (str(int(2 * math.isqrt(a * b))), "Forgot to add the constant term c after applying AM-GM."),
        ],
        rng,
    )
    return {
        "topic": "Algebra",
        "subtopic": "Inequalities & AM-GM Optimization",
        "question_stem": (
            f"For all positive real numbers x > 0, what is the minimum possible value of the expression "
            f"f(x) = {a}x + {b}/x + {c}?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Since x > 0, both {a}x and {b}/x are positive. By AM-GM, ({a}x + {b}/x)/2 >= sqrt({a}*{b}) = {math.isqrt(a*b)}, "
            f"so {a}x + {b}/x >= {2*math.isqrt(a*b)}. Adding {c} gives the minimum value {ans}, attained at x = {Fraction(math.isqrt(b), math.isqrt(a))}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Verify positivity of terms for x > 0 so AM-GM applies.", expression=f"{a}x > 0 and {b}/x > 0"),
            SolutionStep(step_number=2, description="Apply AM-GM inequality to the variable terms.", expression=f"{a}x + {b}/x >= 2 * sqrt({a}x * {b}/x) = 2 * sqrt({a*b}) = {2*math.isqrt(a*b)}"),
            SolutionStep(step_number=3, description="Check equality condition to ensure attainability.", expression=f"{a}x = {b}/x => x = {Fraction(math.isqrt(b), math.isqrt(a))} > 0"),
            SolutionStep(step_number=4, description=f"Add the constant term {c} to obtain the global minimum.", expression=f"min f(x) = {2*math.isqrt(a*b)} + {c} = {ans}"),
        ],
        "concepts_tested": ["AM-GM Inequality", "Optimization", "Domain Verification"],
        "estimated_time_seconds": 140,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"2 * sqrt({a} * {b}) + {c}",
            expected_numeric_value=float(ans),
        ),
    }


def _qa_geometry_inradius(rng: random.Random, diff: DifficultyLevel) -> Dict:
    a, b, c = rng.choice([(6, 8, 10), (9, 12, 15), (5, 12, 13), (8, 15, 17), (12, 16, 20)])
    # Inradius of right triangle = (a + b - c) / 2
    r = Fraction(a + b - c, 2)
    ans_float = float(r)
    fmt = lambda x: f"{int(x)} cm" if float(x).is_integer() else f"{x:.1f} cm"

    circumradius = c / 2.0
    perimeter_trap = (a + b + c) / 2.0
    double_r = ans_float * 2

    options, corr = _shuffle_options(
        fmt(ans_float),
        [
            (fmt(circumradius), "Computed circumradius (c/2) instead of inradius ((a+b-c)/2)."),
            (fmt(double_r), "Forgot to divide by 2 in the right-triangle inradius formula."),
            (fmt(perimeter_trap), "Computed semi-perimeter s instead of Area/s."),
        ],
        rng,
    )
    area = (a * b) // 2
    s = (a + b + c) // 2
    return {
        "topic": "Geometry",
        "subtopic": "Triangles & Incircle",
        "question_stem": (
            f"A right-angled triangle has perpendicular sides measuring {a} cm and {b} cm, and a hypotenuse of {c} cm. "
            f"What is the radius (in cm) of the largest circle that can be inscribed inside this triangle?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"The largest inscribed circle is the incircle. Its radius is r = Area / s = {area} / {s} = {fmt(ans_float)} "
            f"(equivalently, r = (a + b - c)/2 = ({a} + {b} - {c})/2 = {fmt(ans_float)})."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Compute the area of the right-angled triangle.", expression=f"Area = (1/2) * {a} * {b} = {area} cm^2"),
            SolutionStep(step_number=2, description="Compute the semi-perimeter s.", expression=f"s = ({a} + {b} + {c}) / 2 = {s} cm"),
            SolutionStep(step_number=3, description="Compute inradius r = Area / s.", expression=f"r = {area} / {s} = {ans_float:g} cm"),
        ],
        "concepts_tested": ["Right Triangles", "Inradius", "Area and Semi-Perimeter"],
        "estimated_time_seconds": 70,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"({a} + {b} - {c}) / 2",
            expected_numeric_value=ans_float,
        ),
    }


def _qa_number_system_factors(rng: random.Random, diff: DifficultyLevel) -> Dict:
    # Trailing zeros in n!
    n = rng.choice([125, 150, 200, 250])
    ans = 0
    k = 5
    terms = []
    while k <= n:
        q = n // k
        terms.append(f"floor({n}/{k})={q}")
        ans += q
        k *= 5
    options, corr = _shuffle_options(
        str(ans),
        [
            (str(n // 5), "Counted only multiples of 5 and ignored higher powers (25, 125)."),
            (str(ans - 1), "Missed the highest power of 5 contribution."),
            (str(ans + 5), "Double-counted multiples of 10 in addition to factors of 5."),
        ],
        rng,
    )
    return {
        "topic": "Number System",
        "subtopic": "Factorials & Highest Power of a Prime",
        "question_stem": (
            f"How many consecutive trailing zeros appear at the end of the decimal representation of {n}! "
            f"(i.e., the factorial of {n})?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Trailing zeros equal the highest power of 5 dividing {n}! (since factors of 2 are abundant). "
            f"Using Legendre's formula: {' + '.join(terms)} = {ans}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Each trailing zero comes from a factor of 10 = 2 * 5; 5 is the limiting prime.", expression=f"Zeros = v_5({n}!)"),
            SolutionStep(step_number=2, description="Apply Legendre's formula summing floor(n / 5^k).", expression=" + ".join(terms)),
            SolutionStep(step_number=3, description="Sum all quotients to obtain the exact number of trailing zeros.", expression=f"Total = {ans}"),
        ],
        "concepts_tested": ["Legendre's Formula", "Factorials", "Prime Factorization"],
        "estimated_time_seconds": 120,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"floor({n}/5) + floor({n}/25) + floor({n}/125)",
            expected_numeric_value=float(ans),
        ),
    }


def _qa_modern_math_combinatorics(rng: random.Random, diff: DifficultyLevel) -> Dict:
    # Number of positive integer solutions to x1 + x2 + x3 = N -> C(N-1, 2)
    n = rng.choice([12, 14, 15, 16])
    ans = math.comb(n - 1, 2)
    non_neg_trap = math.comb(n + 2, 2)
    perm_trap = (n - 1) * (n - 2)
    off_trap = math.comb(n, 2)

    options, corr = _shuffle_options(
        str(ans),
        [
            (str(non_neg_trap), "Used non-negative integer formula C(n+r-1, r-1) instead of positive integer formula C(n-1, r-1)."),
            (str(perm_trap), "Forgot to divide by 2! when computing combinations."),
            (str(off_trap), "Used C(n, 2) instead of C(n-1, 2) for divider placement."),
        ],
        rng,
    )
    return {
        "topic": "Modern Math",
        "subtopic": "Combinatorics (Stars and Bars)",
        "question_stem": (
            f"How many ordered triples of strictly positive integers (x, y, z) satisfy the equation x + y + z = {n}?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"By the Stars-and-Bars theorem for strictly positive integers, placing 2 dividers among {n - 1} gaps "
            f"yields C({n - 1}, 2) = {ans} ordered triples."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Because x, y, z >= 1, pre-assign 1 unit to each variable: x'=x-1, y'=y-1, z'=z-1 >= 0.", expression=f"x' + y' + z' = {n - 3}"),
            SolutionStep(step_number=2, description="Apply Stars-and-Bars for 3 non-negative variables summing to N-3.", expression=f"Count = C(({n - 3}) + 3 - 1, 3 - 1) = C({n - 1}, 2)"),
            SolutionStep(step_number=3, description="Compute the binomial coefficient.", expression=f"C({n - 1}, 2) = ({n - 1} * {n - 2}) / 2 = {ans}"),
        ],
        "concepts_tested": ["Stars and Bars", "Positive Integer Solutions", "Binomial Coefficients"],
        "estimated_time_seconds": 130,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"binomial({n - 1}, 2)",
            expected_numeric_value=float(ans),
        ),
    }


# =============================================================================
# VARC (7 High-Rigor CAT Passages & Verbal Items)
# =============================================================================

_VARC_BANK: List[Dict] = [
    {
        "topic": "Reading Comprehension",
        "subtopic": "Main Idea",
        "difficulty": DifficultyLevel.EASY,
        "passage": (
            "Choice architecture—the way options are presented to decision-makers—exerts a measurable influence on everyday "
            "economic behavior without restricting freedom of choice. When employers automatically enroll workers into retirement "
            "savings plans while preserving an effortless opt-out mechanism, participation rates routinely climb from under 50% "
            "to above 85%. Behavioral economists attribute this shift not to coercion, but to status-quo bias and cognitive inertia: "
            "individuals tend to accept pre-selected defaults when evaluating complex financial trade-offs feels taxing. "
            "Yet default nudges are no panacea; when employees' optimal savings rates vary widely, a uniform default can leave "
            "lower-income households over-committed or higher-income earners under-saved unless paired with active periodic review."
        ),
        "question_stem": "Which of the following best captures the primary purpose of the passage?",
        "correct": "To explain how default choice architecture increases participation through behavioral inertia while noting the limits of one-size-fits-all defaults.",
        "distractors": [
            ("To argue that mandatory retirement contributions should completely replace voluntary opt-out schemes.", "Distorts the passage: the author emphasizes preserving freedom of choice, not mandates."),
            ("To prove that behavioral economics has refuted all classical models of rational financial planning.", "Extreme overgeneralization unsupported by the text."),
            ("To demonstrate that lower-income workers benefit more from automatic enrollment than higher-income workers.", "Reverses/misstates the closing caveat, which notes both groups face mismatched defaults."),
        ],
        "explanation_summary": "The passage introduces default nudges, explains their mechanism (status-quo bias and cognitive inertia), and concludes with a balanced caveat about heterogeneous optimal savings rates.",
        "steps": [
            SolutionStep(step_number=1, description="Identify the opening thesis: choice architecture shapes decisions via defaults without removing choice."),
            SolutionStep(step_number=2, description="Note the causal mechanism cited: status-quo bias and cognitive inertia."),
            SolutionStep(step_number=3, description="Capture the closing contrast ('Yet default nudges are no panacea'): uniform defaults have limitations across income levels."),
        ],
        "concepts": ["Main Idea", "Balanced Nuance", "Scope Identification"],
        "spans": ["choice architecture", "status-quo bias", "no panacea", "uniform default"],
        "time": 100,
    },
    {
        "topic": "Reading Comprehension",
        "subtopic": "Inference",
        "difficulty": DifficultyLevel.MEDIUM,
        "passage": (
            "Urban planners have long observed a counterintuitive phenomenon termed 'induced demand': expanding highway lanes to "
            "relieve congestion rarely produces lasting reductions in commute times. Within three to five years of widening an "
            "arterial corridor, traffic volumes typically expand to consume the added capacity as commuters shift away from public "
            "transit, reschedule off-peak trips to peak hours, or relocate to more distant suburbs made temporarily attractive by "
            "faster roads. Consequently, cities that treat congestion purely as a supply deficit often enter an expensive cycle of "
            "asphalt expansion. By contrast, dynamic congestion pricing and dedicated rapid-transit corridors address peak-hour "
            "demand directly, stabilizing travel times without continually enlarging road footprints."
        ),
        "question_stem": "Based on the passage, which of the following can be most reliably inferred about highway widening projects?",
        "correct": "Their congestion-relief benefits are typically eroded over time by behavioral shifts in travel mode, timing, and residential location.",
        "distractors": [
            ("They immediately increase commute times on the day the new lanes open.", "Contradicts the passage: roads are 'made temporarily attractive' before volumes expand over 3-5 years."),
            ("They are universally less expensive than building dedicated rapid-transit networks.", "Out-of-scope cost comparison not stated in the passage."),
            ("They eliminate the need for public transit in suburban corridors.", "Directly contradicts the argument that shifting away from transit worsens congestion."),
        ],
        "explanation_summary": "The passage explicitly traces how added highway capacity is absorbed within 3-5 years via mode shift, trip rescheduling, and suburban relocation.",
        "steps": [
            SolutionStep(step_number=1, description="Locate the passage's explanation of induced demand over a 3-5 year horizon."),
            SolutionStep(step_number=2, description="Verify the three behavioral drivers cited: shifting from transit, rescheduling trips, and relocating farther out."),
            SolutionStep(step_number=3, description="Eliminate distractors that invert the timeline or introduce unsupported cost comparisons."),
        ],
        "concepts": ["Inference", "Causal Reasoning", "Eliminating Out-of-Scope Traps"],
        "spans": ["induced demand", "three to five years", "shift away from public transit", "reschedule off-peak trips"],
        "time": 125,
    },
    {
        "topic": "Reading Comprehension",
        "subtopic": "Author's Tone & Attitude",
        "difficulty": DifficultyLevel.HARD,
        "passage": (
            "Gross Domestic Product (GDP) remains an indispensable gauge of market activity, yet treating it as a proxy for "
            "enduring national prosperity commits a subtle accounting error. When a country harvests an old-growth forest or "
            "depletes an aquifer to boost quarterly output, standard national accounts record the commercial sale as pure income "
            "without deducting the depreciation of natural capital. No corporate chief financial officer would celebrate a surge in "
            "cash flow generated by liquidating factory machinery while ignoring asset write-downs on the balance sheet. "
            "Natural-capital accounting does not propose discarding GDP; rather, it seeks to pair flow metrics with ecological "
            "balance sheets so policymakers can distinguish genuine wealth creation from disguised asset liquidation."
        ),
        "question_stem": "The author's attitude toward Gross Domestic Product (GDP) is best described as:",
        "correct": "Acknowledging its utility for measuring market output while critiquing its blindness to natural-capital depreciation.",
        "distractors": [
            ("Wholly dismissive, advocating that governments abolish GDP reporting altogether.", "Extreme trap: the author explicitly states natural-capital accounting 'does not propose discarding GDP'."),
            ("Uncritically enthusiastic, viewing GDP as a complete measure of ecological and economic well-being.", "Directly contradicts the central critique of the passage."),
            ("Indifferent, suggesting that neither GDP nor ecological balance sheets influence policy decisions.", "Misrepresents the author's constructive policy proposal."),
        ],
        "explanation_summary": "The author calls GDP 'an indispensable gauge of market activity' while arguing it must be paired with ecological balance sheets—a balanced, qualified critique.",
        "steps": [
            SolutionStep(step_number=1, description="Note the positive concession: GDP is 'an indispensable gauge of market activity'."),
            SolutionStep(step_number=2, description="Note the core critique: omitting depreciation of natural capital confuses asset liquidation with income."),
            SolutionStep(step_number=3, description="Confirm the constructive conclusion: pairing GDP with ecological balance sheets rather than discarding it."),
        ],
        "concepts": ["Author's Tone", "Qualified Critique", "Rejecting Extreme Qualifiers"],
        "spans": ["indispensable gauge", "depreciation of natural capital", "does not propose discarding GDP"],
        "time": 145,
    },
    {
        "topic": "Reading Comprehension",
        "subtopic": "Strengthen / Weaken Argument",
        "difficulty": DifficultyLevel.HARD,
        "passage": (
            "Several enterprises have deployed automated resume-screening models in the hope of removing human subjectivity from "
            "initial hiring stages. Proponents argue that because algorithms evaluate candidates against uniform mathematical "
            "weights, they necessarily produce fairer shortlists than fatigued human recruiters. However, supervised machine-learning "
            "models trained on a decade of historical hiring decisions inevitably absorb the implicit preferences embedded in those "
            "past outcomes—even when explicit demographic attributes are removed, correlated proxies such as postal codes or "
            "extracurricular vocabulary can quietly reconstruct historical disparities."
        ),
        "question_stem": "Which of the following, if true, would most strongly WEAKEN the proponents' claim that automated screening necessarily yields fairer shortlists?",
        "correct": "An audit reveals that a model trained on ten years of legacy hiring logs systematically downgrades qualified applicants from underrepresented neighborhoods via zip-code proxies.",
        "distractors": [
            ("Human recruiters spend an average of less than thirty seconds reviewing each incoming resume.", "Irrelevant to whether the algorithm itself is fairer; actually supports the fatigue premise."),
            ("Automated screening reduces the firm's per-hire administrative software cost by 40%.", "Addresses operational cost, not hiring fairness."),
            ("Candidates prefer receiving faster automated status updates during the recruitment process.", "Addresses candidate experience speed, not shortlist fairness."),
        ],
        "explanation_summary": "Empirical audit evidence showing proxy-based downgrading of qualified applicants directly refutes the claim that uniform mathematical weights guarantee fairer shortlists.",
        "steps": [
            SolutionStep(step_number=1, description="Isolate the proponents' conclusion: uniform mathematical weights necessarily produce fairer shortlists."),
            SolutionStep(step_number=2, description="Identify the causal vulnerability: models trained on biased historical logs can replicate disparities through proxy features."),
            SolutionStep(step_number=3, description="Select the option providing concrete empirical evidence of proxy-driven unfairness."),
        ],
        "concepts": ["Critical Reasoning", "Weakening an Argument", "Proxy Bias"],
        "spans": ["uniform mathematical weights", "historical hiring decisions", "correlated proxies"],
        "time": 150,
    },
    {
        "topic": "Para Summary",
        "subtopic": "Central Argument Synthesis",
        "difficulty": DifficultyLevel.EASY,
        "passage": (
            "Search engines and smartphones have transformed how people store information, encouraging 'cognitive offloading'—"
            "remembering where to find a fact rather than memorizing the fact itself. Critics fear this habit erodes deep "
            "knowledge, yet cognitive scientists observe that external memory aids, from clay tablets to printed encyclopedias, "
            "have always freed human working memory for higher-order synthesis. The real educational challenge is not banning "
            "digital retrieval, but teaching students how to evaluate source reliability and integrate retrieved facts into "
            "coherent mental models."
        ),
        "question_stem": "Which option best summarizes the essence of the paragraph above?",
        "correct": "Like earlier external memory tools, digital cognitive offloading frees mental capacity, so education should focus on source evaluation and synthesis rather than banning digital lookup.",
        "distractors": [
            ("Smartphones have permanently destroyed human working memory and should be prohibited in classrooms.", "Contradicts the author's conclusion against banning digital retrieval."),
            ("Clay tablets and printed encyclopedias were more reliable information sources than modern search engines.", "Invents a comparison not made in the paragraph."),
            ("Memorizing isolated facts is completely unnecessary once students learn how to use search engines.", "Overstates the claim; the paragraph still emphasizes building coherent mental models."),
        ],
        "explanation_summary": "The correct summary preserves both the historical continuity of external memory aids and the prescriptive shift toward evaluation and mental-model synthesis.",
        "steps": [
            SolutionStep(step_number=1, description="Extract core premise: cognitive offloading via digital tools continues a long history of external memory aids."),
            SolutionStep(step_number=2, description="Extract core conclusion: education should emphasize source evaluation and synthesis rather than bans."),
            SolutionStep(step_number=3, description="Verify distractors either distort the conclusion or introduce unsupported comparisons."),
        ],
        "concepts": ["Para Summary", "Essential Nuance", "Avoiding Distortion"],
        "spans": ["cognitive offloading", "external memory aids", "evaluate source reliability", "coherent mental models"],
        "time": 90,
    },
    {
        "topic": "Para Summary",
        "subtopic": "Contrast & Policy Nuance",
        "difficulty": DifficultyLevel.MEDIUM,
        "passage": (
            "Renewed enthusiasm for domestic green-technology subsidies reflects a legitimate desire to accelerate decarbonization "
            "and insulate supply chains from geopolitical shocks. Nonetheless, when subsidies are tied to rigid local-content "
            "quotas that exclude lower-cost foreign components, they can raise the upfront price of solar panels and grid batteries, "
            "paradoxically slowing deployment in the short run. Effective industrial policy must therefore calibrate resilience "
            "targets against deployment speed, investing in domestic innovation bottlenecks without choking off affordable global "
            "inputs during the transition."
        ),
        "question_stem": "Which of the following best summarizes the author's central point?",
        "correct": "While green subsidies support supply-chain resilience, overly rigid local-content rules can raise costs and slow decarbonization, requiring a balance between domestic capability and affordable global inputs.",
        "distractors": [
            ("Governments should abandon all green-technology subsidies because free markets always decarbonize faster.", "Extreme distortion: the author advocates calibrating subsidies, not abandoning them."),
            ("Geopolitical shocks have no meaningful effect on renewable-energy supply chains.", "Contradicts the opening acknowledgment of legitimate resilience concerns."),
            ("Local-content quotas are the fastest way to lower the upfront cost of grid batteries.", "Inverts the passage's explicit causal claim that rigid quotas raise upfront prices."),
        ],
        "explanation_summary": "The summary captures the tension between supply-chain resilience and short-run deployment speed, ending with the author's balanced calibration recommendation.",
        "steps": [
            SolutionStep(step_number=1, description="Identify the opening rationale: green subsidies aim at decarbonization and supply-chain resilience."),
            SolutionStep(step_number=2, description="Identify the 'Nonetheless' pivot: rigid local-content quotas raise costs and slow short-run deployment."),
            SolutionStep(step_number=3, description="Match the option that synthesizes both halves into the author's balanced policy conclusion."),
        ],
        "concepts": ["Para Summary", "Discourse Pivot ('Nonetheless')", "Policy Trade-off"],
        "spans": ["green-technology subsidies", "local-content quotas", "calibrate resilience targets"],
        "time": 115,
    },
    {
        "topic": "Para Jumbles",
        "subtopic": "Coherent Ordering & Discourse Links",
        "difficulty": DifficultyLevel.HARD,
        "passage": (
            "1. Yet this very conservatism also serves as a vital quality filter, preventing speculative claims from overturning "
            "well-tested theories without robust replication.\n"
            "2. Scientific revolutions rarely unfold as instant epiphanies; instead, novel hypotheses typically encounter years of "
            "skeptical resistance from established peer-review communities.\n"
            "3. Historians of science note that ideas such as continental drift were dismissed for decades before seafloor-spreading "
            "data provided an undeniable physical mechanism.\n"
            "4. Consequently, the tension between institutional skepticism and bold theorizing is not a flaw in science, but the "
            "engine that keeps cumulative knowledge both innovative and reliable."
        ),
        "question_stem": "The four numbered sentences above form a coherent paragraph when rearranged. Which sequence represents the most logical order?",
        "correct": "2 - 3 - 1 - 4",
        "distractors": [
            ("2 - 1 - 3 - 4", "Breaks the flow: sentence 3 illustrates the 'skeptical resistance' introduced in 2 before 1 pivots with 'Yet this very conservatism'."),
            ("3 - 2 - 1 - 4", "Opens with a specific historical example before introducing the general thesis."),
            ("2 - 3 - 4 - 1", "Places the concluding synthesis ('Consequently') before the contrasting premise ('Yet')."),
        ],
        "explanation_summary": "Sentence 2 introduces the general thesis (skeptical resistance); 3 provides the concrete historical example (continental drift); 1 pivots ('Yet this very conservatism') to explain its positive role; 4 synthesizes both sides ('Consequently').",
        "steps": [
            SolutionStep(step_number=1, description="Identify Sentence 2 as the standalone topic sentence introducing skeptical resistance in science."),
            SolutionStep(step_number=2, description="Link Sentence 3 immediately after 2 as a concrete historical illustration (continental drift)."),
            SolutionStep(step_number=3, description="Place Sentence 1 next: 'Yet this very conservatism' refers back to the resistance shown in 2-3 and introduces its benefit."),
            SolutionStep(step_number=4, description="Close with Sentence 4 ('Consequently'), synthesizing skepticism and innovation."),
        ],
        "concepts": ["Para Jumbles", "General-to-Specific Flow", "Discourse Markers ('Yet', 'Consequently')"],
        "spans": ["skeptical resistance", "continental drift", "Yet this very conservatism", "Consequently"],
        "time": 140,
    },
]


# =============================================================================
# DILR (7 High-Rigor CAT Data Interpretation & Logical Reasoning Items)
# =============================================================================

def _dilr_di_table_growth(rng: random.Random, diff: DifficultyLevel) -> Dict:
    # Parametric revenue table across 4 firms in FY24 and FY25 (Rs. Crores)
    firms = [
        ("AlphaTech", 120, 150),   # +25.0%
        ("BetaCorp", 200, 240),    # +20.0%
        ("GammaSys", 160, 208),    # +30.0%
        ("DeltaLabs", 250, 285),   # +14.0%
    ]
    table = (
        "Annual Revenue (in Rs. Crores) of Four SaaS Companies:\n"
        "| Company   | FY24 Revenue | FY25 Revenue |\n"
        "|-----------|--------------|--------------|\n"
        + "\n".join(f"| {name:<9} | {r1:<12} | {r2:<12} |" for name, r1, r2 in firms)
    )
    ans = 30.0
    options, corr = _shuffle_options(
        "GammaSys (30.0%)",
        [
            ("DeltaLabs (35 Cr absolute gain)", "Confused highest absolute rupee growth (+35 Cr) with highest percentage growth."),
            ("AlphaTech (25.0%)", "Second-highest percentage growth; miscomputed GammaSys's base."),
            ("BetaCorp (20.0%)", "Confused large absolute gain (+40 Cr) with highest percentage growth rate."),
        ],
        rng,
    )
    return {
        "topic": "Data Interpretation",
        "subtopic": "Tables & Percentage Growth",
        "passage_or_context": table,
        "question_stem": (
            "Which company recorded the highest year-on-year percentage revenue growth from FY24 to FY25, "
            "and what was its growth rate?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            "Computing YoY growth = (FY25 - FY24)/FY24 * 100: AlphaTech = 25%, BetaCorp = 20%, "
            "GammaSys = 48/160 = 30%, DeltaLabs = 35/250 = 14%. GammaSys is highest at 30.0%."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Compute AlphaTech YoY growth.", expression="(150 - 120) / 120 = 30 / 120 = 25.0%"),
            SolutionStep(step_number=2, description="Compute BetaCorp YoY growth.", expression="(240 - 200) / 200 = 40 / 200 = 20.0%"),
            SolutionStep(step_number=3, description="Compute GammaSys YoY growth.", expression="(208 - 160) / 160 = 48 / 160 = 30.0%"),
            SolutionStep(step_number=4, description="Compute DeltaLabs YoY growth and compare.", expression="(285 - 250) / 250 = 35 / 250 = 14.0% => Max is GammaSys (30.0%)"),
        ],
        "concepts_tested": ["Data Tables", "Percentage Growth vs Absolute Change"],
        "estimated_time_seconds": 85,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression="((208 - 160) / 160) * 100",
            expected_numeric_value=ans,
        ),
    }


def _dilr_di_market_share(rng: random.Random, diff: DifficultyLevel) -> Dict:
    table = (
        "Electric Two-Wheeler Unit Sales (in thousands) Across Four Regions:\n"
        "| Region | Q1 Units | Q2 Units |\n"
        "|--------|----------|----------|\n"
        "| North  | 40       | 60       |\n"
        "| South  | 80       | 90       |\n"
        "| West   | 50       | 75       |\n"
        "| East   | 30       | 25       |\n"
        "| Total  | 200      | 250      |"
    )
    # North share Q1 = 40/200 = 20%; Q2 = 60/250 = 24% -> +4 percentage points
    ans = 4.0
    options, corr = _shuffle_options(
        "4.0 percentage points",
        [
            ("20.0 percentage points", "Reported Q1 market share instead of the change in market share."),
            ("50.0 percentage points", "Computed North's unit growth rate (20/40 = 50%) instead of market-share shift."),
            ("2.0 percentage points", "Divided Q2 North units by Q1 total (200) instead of Q2 total (250)."),
        ],
        rng,
    )
    return {
        "topic": "Data Interpretation",
        "subtopic": "Market Share & Percentage-Point Shift",
        "passage_or_context": table,
        "question_stem": (
            "By how many percentage points did the North region's share of total national sales increase from Q1 to Q2?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            "North's share in Q1 = 40/200 = 20.0%. North's share in Q2 = 60/250 = 24.0%. "
            "The increase is 24.0% - 20.0% = 4.0 percentage points."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Verify Q1 and Q2 national totals.", expression="Q1 Total = 40+80+50+30 = 200; Q2 Total = 60+90+75+25 = 250"),
            SolutionStep(step_number=2, description="Calculate North's market share in Q1.", expression="Share_Q1 = (40 / 200) * 100 = 20.0%"),
            SolutionStep(step_number=3, description="Calculate North's market share in Q2.", expression="Share_Q2 = (60 / 250) * 100 = 24.0%"),
            SolutionStep(step_number=4, description="Subtract Q1 share from Q2 share.", expression="Shift = 24.0 - 20.0 = 4.0 percentage points"),
        ],
        "concepts_tested": ["Market Share", "Percentage Points vs Percentage Growth", "Table Verification"],
        "estimated_time_seconds": 105,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression="(60/250)*100 - (40/200)*100",
            expected_numeric_value=ans,
        ),
    }


def _dilr_linear_arrangement(rng: random.Random, diff: DifficultyLevel) -> Dict:
    context = (
        "Six panelists—Arjun, Bhavna, Chetan, Diya, Esha, and Farhan—sit in a single row of 6 chairs numbered 1 to 6 "
        "from left to right, all facing North:\n"
        "1. Arjun sits at chair 1 or chair 6, and Chetan sits immediately to the right of Arjun.\n"
        "2. Exactly two people sit between Chetan and Diya.\n"
        "3. Bhavna sits to the immediate left of Diya.\n"
        "4. Farhan sits at an even-numbered chair, and Esha does not sit at chair 6."
    )
    # Unique deduction:
    # Rule 1 -> Arjun=1, Chetan=2 (if Arjun=6, no right neighbor).
    # Rule 2 -> 2 people between Chetan(2) and Diya => Diya=5.
    # Rule 3 -> Bhavna immediate left of Diya => Bhavna=4.
    # Remaining chairs: 3 and 6 for Esha and Farhan.
    # Rule 4 -> Esha != 6 => Esha=3, Farhan=6 (even!).
    # Full unique order: 1:Arjun, 2:Chetan, 3:Esha, 4:Bhavna, 5:Diya, 6:Farhan.
    options, corr = _shuffle_options(
        "Esha",
        [
            ("Bhavna", "Placed Bhavna at chair 3 by miscounting 'two people between' as distance 2."),
            ("Farhan", "Ignored the constraint that Farhan sits at an even-numbered chair."),
            ("Diya", "Placed Diya at chair 3 instead of leaving two seats between chairs 2 and 5."),
        ],
        rng,
    )
    return {
        "topic": "Arrangements",
        "subtopic": "Linear Seating Arrangement",
        "passage_or_context": context,
        "question_stem": "Who sits in chair number 3?",
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            "Since Chetan sits immediately right of Arjun, Arjun must be at chair 1 and Chetan at chair 2. "
            "Leaving two chairs (3 and 4) between Chetan and Diya places Diya at chair 5 and Bhavna at chair 4. "
            "Since Esha is not at chair 6 and Farhan is at an even chair, Esha sits at chair 3 and Farhan at chair 6."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Use Rule 1: Arjun cannot be at chair 6 because Chetan sits to his right.", expression="Chair 1 = Arjun, Chair 2 = Chetan"),
            SolutionStep(step_number=2, description="Use Rule 2: Two seats between Chair 2 and Diya fixes Diya at Chair 5.", expression="Chair 5 = Diya"),
            SolutionStep(step_number=3, description="Use Rule 3: Bhavna is immediately left of Diya.", expression="Chair 4 = Bhavna"),
            SolutionStep(step_number=4, description="Use Rule 4 on remaining seats {3, 6}: Farhan gets even Chair 6, so Esha gets Chair 3.", expression="Order: [Arjun, Chetan, Esha, Bhavna, Diya, Farhan]"),
        ],
        "concepts_tested": ["Linear Arrangement", "Constraint Elimination", "Uniqueness Deduction"],
        "estimated_time_seconds": 95,
        "verification_spec": VerificationSpec(
            verifier_type="dilr_constraints",
            constraints_code="linear_6_panelists_chair_3 == 'Esha'",
        ),
    }


def _dilr_circular_arrangement(rng: random.Random, diff: DifficultyLevel) -> Dict:
    context = (
        "Six executives—P, Q, R, S, T, and U—sit equally spaced around a circular conference table facing the center:\n"
        "1. P sits directly opposite S.\n"
        "2. Q sits immediately to the right of P (counter-clockwise when facing center).\n"
        "3. R sits directly opposite Q.\n"
        "4. T does not sit adjacent to P."
    )
    # Positions 0..5 clockwise: let P=0 -> S=3.
    # Facing center, immediate right of 0 is 5 (counter-clockwise) -> Q=5.
    # Opposite Q(5) is R=2.
    # Remaining seats: 1 (adjacent to P=0) and 4 (adjacent to S=3, not adjacent to P).
    # T not adjacent to P => T=4, U=1.
    # Who sits immediately to the left of S(3)? Facing center, left of 3 is 4 (clockwise from 3 is 4) -> T!
    # Wait: let's double check facing-center left/right:
    # Stand at 0 (12 o'clock) facing center (down): right hand is 9 o'clock (counter-clockwise = 5), left hand is 3 o'clock (clockwise = 1).
    # Stand at 3 (6 o'clock) facing center (up): right hand is 3 o'clock (counter-clockwise = 2, which is R), left hand is 9 o'clock (clockwise = 4, which is T).
    # And opposite T(4) is U(1)! Even better: ask "Who sits directly opposite U?" -> T! (invariant to clockwise/counter-clockwise convention!).
    options, corr = _shuffle_options(
        "T",
        [
            ("R", "R is fixed directly opposite Q, not U."),
            ("P", "P is fixed directly opposite S, not U."),
            ("Q", "Q is fixed directly opposite R, not U."),
        ],
        rng,
    )
    return {
        "topic": "Arrangements",
        "subtopic": "Circular Arrangement",
        "passage_or_context": context,
        "question_stem": "Who sits directly opposite U?",
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            "The three opposite pairs around the 6-seat circular table are (P, S) from Rule 1 and (Q, R) from Rule 3. "
            "Therefore, the remaining two executives, T and U, must sit directly opposite each other (with U adjacent to P and T adjacent to S)."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Fix P and S as the first opposite pair (positions 1 and 4).", expression="Opposite pair 1: (P, S)"),
            SolutionStep(step_number=2, description="Place Q immediately right of P (position 6) and R opposite Q (position 3).", expression="Opposite pair 2: (Q, R)"),
            SolutionStep(step_number=3, description="Assign the remaining opposite seats (2 and 5) to U and T using Rule 4 (T not adjacent to P).", expression="U at seat 2 (next to P), T at seat 5 (next to S)"),
            SolutionStep(step_number=4, description="Read off the executive directly opposite U.", expression="Opposite(U) = T"),
        ],
        "concepts_tested": ["Circular Symmetry", "Opposite Pairs", "Constraint Deduction"],
        "estimated_time_seconds": 100,
        "verification_spec": VerificationSpec(
            verifier_type="dilr_constraints",
            constraints_code="circular_6_execs_opposite_U == 'T'",
        ),
    }


def _dilr_games_tournaments(rng: random.Random, diff: DifficultyLevel) -> Dict:
    # 5-team single round-robin: total matches = C(5,2) = 10.
    # Win = 3 pts, Draw = 1 pt each (2 total pts), Loss = 0 pts.
    # Suppose total points across all 5 teams = 26.
    # Decisive match contributes 3 pts; drawn match contributes 2 pts.
    # 3*(10 - d) + 2*d = 26 => 30 - d = 26 => d = 4 draws!
    n_teams = 5
    total_matches = math.comb(n_teams, 2)  # 10
    draws = rng.choice([2, 3, 4])
    total_pts = 3 * (total_matches - draws) + 2 * draws
    context = (
        f"In a single round-robin football league of {n_teams} teams, every team plays every other team exactly once. "
        f"A win awards 3 points, a draw awards 1 point to each team, and a loss awards 0 points. "
        f"At the end of the tournament, the sum of points scored by all {n_teams} teams combined is {total_pts}."
    )
    options, corr = _shuffle_options(
        str(draws),
        [
            (str(total_matches - draws), "Reported the number of decisive matches instead of drawn matches."),
            (str(draws + 2), "Assumed a draw awards 0 total points instead of 2 combined points."),
            (str(max(1, draws - 1)), "Miscounted total round-robin matches as 9 instead of C(5,2) = 10."),
        ],
        rng,
    )
    return {
        "topic": "Games and Tournaments",
        "subtopic": "Round-Robin Points Invariant",
        "passage_or_context": context,
        "question_stem": "How many matches in the tournament ended in a draw?",
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"A 5-team single round-robin has C(5,2) = 10 matches. Each decisive match distributes 3 total points, "
            f"whereas each draw distributes 2 total points (1 point lost relative to 3). "
            f"Thus, draws = 30 - {total_pts} = {draws}."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Compute total matches in a 5-team single round-robin.", expression="M = C(5, 2) = 5 * 4 / 2 = 10 matches"),
            SolutionStep(step_number=2, description="Model total league points in terms of drawn matches d.", expression="Total Points = 3*(10 - d) + 2*d = 30 - d"),
            SolutionStep(step_number=3, description=f"Equate to the observed total of {total_pts} points and solve for d.", expression=f"30 - d = {total_pts} => d = {draws}"),
        ],
        "concepts_tested": ["Round-Robin Matches", "Points Conservation Invariant", "Linear Equations"],
        "estimated_time_seconds": 130,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"3 * 10 - {total_pts}",
            expected_numeric_value=float(draws),
        ),
    }


def _dilr_venn_diagram(rng: random.Random, diff: DifficultyLevel) -> Dict:
    # 3-set Venn diagram exact calculation:
    # Total students = 120, none = 10 -> |A u B u C| = 110
    # |A|=65, |B|=55, |C|=50 -> sum = 170
    # Exactly 1 = e1, Exactly 2 = e2, Exactly 3 = e3
    # Given e3 = 15:
    # e1 + e2 + e3 = 110 => e1 + e2 = 95
    # e1 + 2*e2 + 3*e3 = 170 => e1 + 2*e2 = 125
    # Subtract: e2 = 30!
    total, none_cnt = 120, 10
    a, b, c = 65, 55, 50
    e3 = 15
    union = total - none_cnt  # 110
    sum_sets = a + b + c      # 170
    e2 = (sum_sets - 3 * e3) - (union - e3)  # 30
    context = (
        f"In a survey of {total} MBA students regarding three electives—Finance, Marketing, and Strategy:\n"
        f"- {a} students opted for Finance, {b} opted for Marketing, and {c} opted for Strategy.\n"
        f"- {e3} students opted for all three electives.\n"
        f"- {none_cnt} students opted for none of the three electives."
    )
    options, corr = _shuffle_options(
        str(e2),
        [
            (str(e2 + e3), "Included students who took all three electives instead of strictly two."),
            (str(sum_sets - union), "Forgot to subtract 2 * (all three) from the excess sum."),
            (str(union - e3 - e2), "Reported students taking exactly one elective instead of exactly two."),
        ],
        rng,
    )
    return {
        "topic": "Set Theory and Venn Diagrams",
        "subtopic": "Three-Set Region Counting",
        "passage_or_context": context,
        "question_stem": "How many students opted for EXACTLY two of the three electives?",
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            f"Let e1, e2, e3 denote students choosing exactly 1, 2, and 3 electives. "
            f"We have e1 + e2 + 15 = 110 (so e1 + e2 = 95) and e1 + 2*e2 + 45 = 170 (so e1 + 2*e2 = 125). "
            f"Subtracting gives e2 = 30."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Find the number of students choosing at least one elective.", expression=f"|F u M u S| = {total} - {none_cnt} = {union}"),
            SolutionStep(step_number=2, description="Write the region-sum equations for e1 (exactly 1), e2 (exactly 2), and e3 (all 3).", expression=f"e1 + e2 + {e3} = {union} => e1 + e2 = {union - e3}"),
            SolutionStep(step_number=3, description="Use the weighted sum of individual set counts.", expression=f"e1 + 2*e2 + 3*{e3} = {a} + {b} + {c} = {sum_sets} => e1 + 2*e2 = {sum_sets - 3*e3}"),
            SolutionStep(step_number=4, description="Subtract the two equations to isolate e2.", expression=f"e2 = {sum_sets - 3*e3} - {union - e3} = {e2}"),
        ],
        "concepts_tested": ["Three-Set Venn Diagrams", "Inclusion-Exclusion", "Exact-Region Equations"],
        "estimated_time_seconds": 145,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression=f"({a} + {b} + {c} - 3*{e3}) - ({total} - {none_cnt} - {e3})",
            expected_numeric_value=float(e2),
        ),
    }


def _dilr_matrix_scheduling(rng: random.Random, diff: DifficultyLevel) -> Dict:
    # Optimal assignment of 3 analysts to 3 projects minimizing total hours
    table = (
        "Completion Time Matrix (in hours) for Three Analysts Assigned One-to-One to Three Projects:\n"
        "| Analyst | Project X | Project Y | Project Z |\n"
        "|---------|-----------|-----------|-----------|\n"
        "| Meera   | 8         | 12        | 10        |\n"
        "| Nikhil  | 11        | 9         | 14        |\n"
        "| Omar    | 7         | 13        | 8         |"
    )
    # Permutations:
    # M->X(8), N->Y(9), O->Z(8) = 25 (MINIMUM!)
    # M->Z(10), N->Y(9), O->X(7) = 26
    # M->X(8), N->Z(14), O->Y(13) = 35
    ans = 25
    options, corr = _shuffle_options(
        "25 hours",
        [
            ("26 hours", "Greedy choice assigning Omar to X (7h) first, forcing Meera to Z (10h) -> 7+9+10 = 26h."),
            ("24 hours", "Summed column minimums (7+9+8) ignoring that Omar cannot handle both X and Z."),
            ("28 hours", "Suboptimal pairing without checking all one-to-one assignments."),
        ],
        rng,
    )
    return {
        "topic": "Arrangements",
        "subtopic": "Assignment & Resource Optimization",
        "passage_or_context": table,
        "question_stem": (
            "If each analyst must be assigned to exactly one distinct project, what is the minimum possible "
            "combined total hours required to complete all three projects?"
        ),
        "options": options,
        "correct_answer": corr,
        "explanation_summary": (
            "Evaluating feasible one-to-one pairings: Meera->X (8), Nikhil->Y (9), Omar->Z (8) totals 25 hours. "
            "The greedy alternative Omar->X (7), Nikhil->Y (9), Meera->Z (10) totals 26 hours."
        ),
        "solution_steps": [
            SolutionStep(step_number=1, description="Note that Nikhil is strictly fastest on Project Y (9h), leaving X and Z for Meera and Omar.", expression="Nikhil -> Y (9h)"),
            SolutionStep(step_number=2, description="Compare the two remaining pairings for Meera and Omar.", expression="Case 1: Meera->X (8) + Omar->Z (8) = 16; Case 2: Meera->Z (10) + Omar->X (7) = 17"),
            SolutionStep(step_number=3, description="Add Nikhil's 9 hours to the optimal pairing.", expression="Min Total = 9 + 16 = 25 hours"),
        ],
        "concepts_tested": ["Assignment Problem", "Greedy Trap Avoidance", "Matrix Optimization"],
        "estimated_time_seconds": 115,
        "verification_spec": VerificationSpec(
            verifier_type="sympy_expr",
            sympy_expression="min(8+9+8, 10+9+7, 8+14+13, 12+11+8, 12+14+7, 10+11+13)",
            expected_numeric_value=float(ans),
        ),
    }


QA_BUILDERS: Dict[str, Callable[[random.Random, DifficultyLevel], Dict]] = {
    "profit_loss": _qa_profit_loss,
    "tsd_harmonic": _qa_tsd_harmonic,
    "time_work_pipes": _qa_time_work_pipes,
    "mixtures_replacement": _qa_mixtures_replacement,
    "quadratic_vieta": _qa_quadratic_vieta,
    "algebra_log_gp": _qa_algebra_log_gp,
    "algebra_am_gm": _qa_algebra_am_gm,
    "geometry_inradius": _qa_geometry_inradius,
    "number_system_factors": _qa_number_system_factors,
    "modern_math_combinatorics": _qa_modern_math_combinatorics,
}

DILR_BUILDERS: Dict[str, Callable[[random.Random, DifficultyLevel], Dict]] = {
    "di_table_growth": _dilr_di_table_growth,
    "di_market_share": _dilr_di_market_share,
    "linear_arrangement": _dilr_linear_arrangement,
    "circular_arrangement": _dilr_circular_arrangement,
    "games_tournaments": _dilr_games_tournaments,
    "venn_diagram": _dilr_venn_diagram,
    "matrix_scheduling": _dilr_matrix_scheduling,
}


class OfflineProceduralProvider(BaseQuestionProvider):
    """
    Deterministic, zero-API-key CAT question generator backed by SymPy-verified
    parametric math/DILR builders and curated CAT-style VARC items.
    """

    backend_name = "offline_procedural_sympy"

    def __init__(self) -> None:
        self._call_counter = 0

    def generate(
        self,
        request: QuestionRequest,
        references: List[RetrievedReference],
        question_id: str,
        attempt: int = 1,
        prior_issues: Optional[List[ValidationIssue]] = None,
    ) -> GeneratedQuestion:
        self._call_counter += 1
        seed = (request.seed if request.seed is not None else 42) + (attempt - 1) * 97 + self._call_counter
        rng = random.Random(seed)
        ref_ids = [r.doc.doc_id for r in references]

        if request.section == CATSection.QA:
            payload = self._select_qa(request, rng)
            return GeneratedQuestion(
                question_id=question_id,
                section=request.section,
                topic=payload["topic"],
                subtopic=payload["subtopic"],
                difficulty=request.difficulty,
                question_format=request.question_format,
                question_stem=payload["question_stem"],
                options=payload["options"],
                correct_answer=payload["correct_answer"],
                explanation_summary=payload["explanation_summary"],
                solution_steps=payload["solution_steps"],
                concepts_tested=payload["concepts_tested"],
                estimated_time_seconds=payload["estimated_time_seconds"],
                retrieved_reference_ids=ref_ids,
                verification_spec=payload["verification_spec"],
                generator_backend=self.backend_name,
                generation_attempt=attempt,
            )

        if request.section == CATSection.VARC:
            item = self._select_varc(request, rng)
            options, corr = _shuffle_options(item["correct"], item["distractors"], rng)
            return GeneratedQuestion(
                question_id=question_id,
                section=request.section,
                topic=item["topic"],
                subtopic=item["subtopic"],
                difficulty=request.difficulty,
                question_format=request.question_format,
                passage_or_context=item["passage"],
                question_stem=item["question_stem"],
                options=options,
                correct_answer=corr,
                explanation_summary=item["explanation_summary"],
                solution_steps=item["steps"],
                concepts_tested=item["concepts"],
                estimated_time_seconds=item["time"],
                retrieved_reference_ids=ref_ids,
                verification_spec=VerificationSpec(
                    verifier_type="varc_grounding",
                    grounding_evidence_spans=item["spans"],
                ),
                generator_backend=self.backend_name,
                generation_attempt=attempt,
            )

        # DILR
        payload = self._select_dilr(request, rng)
        return GeneratedQuestion(
            question_id=question_id,
            section=request.section,
            topic=payload["topic"],
            subtopic=payload["subtopic"],
            difficulty=request.difficulty,
            question_format=request.question_format,
            passage_or_context=payload.get("passage_or_context"),
            question_stem=payload["question_stem"],
            options=payload["options"],
            correct_answer=payload["correct_answer"],
            explanation_summary=payload["explanation_summary"],
            solution_steps=payload["solution_steps"],
            concepts_tested=payload["concepts_tested"],
            estimated_time_seconds=payload["estimated_time_seconds"],
            retrieved_reference_ids=ref_ids,
            verification_spec=payload["verification_spec"],
            generator_backend=self.backend_name,
            generation_attempt=attempt,
        )

    def _select_qa(self, request: QuestionRequest, rng: random.Random) -> Dict:
        key_hint = f"{request.topic} {request.subtopic or ''}".lower()
        mapping = [
            ("profit", "profit_loss"),
            ("discount", "profit_loss"),
            ("speed", "tsd_harmonic"),
            ("distance", "tsd_harmonic"),
            ("pipe", "time_work_pipes"),
            ("work", "time_work_pipes"),
            ("mixture", "mixtures_replacement"),
            ("replacement", "mixtures_replacement"),
            ("quadratic", "quadratic_vieta"),
            ("vieta", "quadratic_vieta"),
            ("log", "algebra_log_gp"),
            ("progression", "algebra_log_gp"),
            ("am-gm", "algebra_am_gm"),
            ("inequalit", "algebra_am_gm"),
            ("geometry", "geometry_inradius"),
            ("triangle", "geometry_inradius"),
            ("number", "number_system_factors"),
            ("factorial", "number_system_factors"),
            ("combinat", "modern_math_combinatorics"),
            ("modern", "modern_math_combinatorics"),
        ]
        for kw, bname in mapping:
            if kw in key_hint:
                return QA_BUILDERS[bname](rng, request.difficulty)
        bname = list(QA_BUILDERS.keys())[(self._call_counter - 1) % len(QA_BUILDERS)]
        return QA_BUILDERS[bname](rng, request.difficulty)

    def _select_varc(self, request: QuestionRequest, rng: random.Random) -> Dict:
        key_hint = f"{request.topic} {request.subtopic or ''}".lower()
        # Priority 1: exact or partial subtopic match
        for item in _VARC_BANK:
            sub_l = item["subtopic"].lower()
            if sub_l in key_hint or (request.subtopic and request.subtopic.lower() in sub_l):
                return item
        # Priority 2: topic + difficulty match
        for item in _VARC_BANK:
            if item["topic"].lower() in key_hint and item["difficulty"] == request.difficulty:
                return item
        # Priority 3: topic match
        for item in _VARC_BANK:
            if item["topic"].lower() in key_hint:
                return item
        return _VARC_BANK[(self._call_counter - 1) % len(_VARC_BANK)]

    def _select_dilr(self, request: QuestionRequest, rng: random.Random) -> Dict:
        key_hint = f"{request.topic} {request.subtopic or ''}".lower()
        mapping = [
            ("growth", "di_table_growth"),
            ("table", "di_table_growth"),
            ("share", "di_market_share"),
            ("ratio", "di_market_share"),
            ("linear", "linear_arrangement"),
            ("circular", "circular_arrangement"),
            ("game", "games_tournaments"),
            ("tournament", "games_tournaments"),
            ("venn", "venn_diagram"),
            ("set", "venn_diagram"),
            ("matrix", "matrix_scheduling"),
            ("schedul", "matrix_scheduling"),
            ("assignment", "matrix_scheduling"),
        ]
        for kw, bname in mapping:
            if kw in key_hint:
                return DILR_BUILDERS[bname](rng, request.difficulty)
        bname = list(DILR_BUILDERS.keys())[(self._call_counter - 1) % len(DILR_BUILDERS)]
        return DILR_BUILDERS[bname](rng, request.difficulty)
