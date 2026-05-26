from __future__ import annotations

from typing import cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.strategies import SearchStrategy

from lambda_calculus import (
    Abs,
    App,
    InputValidationError,
    LambdaInterpreter,
    Strategy,
    Term,
    Var,
    alpha_equivalent,
    to_source,
)


def church(number: int) -> Term:
    term: Term = Var("x")
    for _ in range(number):
        term = App(Var("f"), term)
    return Abs("f", Abs("x", term))


def apply_many(function: Term, *arguments: Term) -> Term:
    term = function
    for argument in arguments:
        term = App(term, argument)
    return term


def church_to_int(term: Term) -> int:
    assert isinstance(term, Abs)
    assert isinstance(term.body, Abs)
    function_name = term.param
    argument_name = term.body.param
    body = term.body.body
    count = 0
    while isinstance(body, App):
        assert body.func == Var(function_name)
        count += 1
        body = body.arg
    assert body == Var(argument_name)
    return count


def term_strategy() -> SearchStrategy[Term]:
    names = st.sampled_from(("x", "y", "z", "f", "a"))
    variables = names.map(Var)
    return st.recursive(
        variables,
        lambda children: st.one_of(
            st.builds(Abs, names, children),
            st.builds(App, children, children),
        ),
        max_leaves=9,
    )


def test_parse_lambda_term_from_string() -> None:
    interpreter = LambdaInterpreter()

    term = interpreter.parse(r"(\x. x) y")

    assert term == App(Abs("x", Var("x")), Var("y"))
    assert to_source(term) == r"(\x. x) y"


def test_normal_order_trace_shows_beta_replacement() -> None:
    interpreter = LambdaInterpreter()
    term = interpreter.parse(r"(\x. x) y")

    result = interpreter.reduce(term, strategy="normal", limit=10)

    assert result.final == Var("y")
    assert result.normal_form
    assert [(step.kind, step.replacement, to_source(step.after))
            for step in result.steps] == [
        ("beta", "replace x with y in x", "y"),
    ]
    assert "step 1: beta" in result.describe()
    assert "replace x with y in x" in result.describe()


def test_alpha_conversion_prevents_variable_capture() -> None:
    interpreter = LambdaInterpreter()
    term = interpreter.parse(r"(\x. \y. x) y")

    result = interpreter.reduce(term, strategy="normal", limit=10)

    assert [step.kind for step in result.steps] == ["alpha", "beta"]
    assert to_source(result.steps[0].after) == r"(\x. \y_1. x) y"
    assert to_source(result.final) == r"\y_1. y"
    assert result.steps[0].replacement == "rename y to y_1 to avoid capture"


def test_eta_conversion_runs_after_beta_reduction_is_over() -> None:
    interpreter = LambdaInterpreter()
    term = interpreter.parse(r"(\y. \x. y x) f")

    result = interpreter.reduce(term, strategy="normal", limit=10)

    assert [step.kind for step in result.steps] == ["beta", "eta"]
    assert result.final == Var("f")


def test_applicative_order_limit_vs_normal_order() -> None:
    interpreter = LambdaInterpreter()
    omega = interpreter.parse(r"(\z. z z) (\z. z z)")
    term = App(interpreter.parse(r"\x. y"), omega)

    normal = interpreter.reduce(term, strategy="normal", limit=5)
    applicative = interpreter.reduce(term, strategy="applicative", limit=5)

    assert normal.final == Var("y")
    assert normal.normal_form
    assert applicative.limit_reached
    assert not applicative.normal_form


def test_visualize_latex_returns_formula_sequence() -> None:
    interpreter = LambdaInterpreter()
    result = interpreter.reduce(interpreter.parse(r"(\x. x) y"))

    latex = interpreter.visualize_latex(result)

    assert r"\begin{aligned}" in latex
    assert r"\xrightarrow{\beta}" in latex
    assert "y" in latex


def test_public_api_validates_input_data() -> None:
    interpreter = LambdaInterpreter()

    with pytest.raises(InputValidationError):
        interpreter.parse("")
    with pytest.raises(InputValidationError):
        interpreter.parse(cast(str, 42))
    with pytest.raises(InputValidationError):
        interpreter.reduce(cast(Term, "x"))
    with pytest.raises(InputValidationError):
        interpreter.reduce(Var("x"), strategy=cast(Strategy, "unknown"))
    with pytest.raises(InputValidationError):
        interpreter.reduce(Var("x"), limit=-1)


@given(term_strategy())
@settings(max_examples=80)
def test_pbt_parser_round_trips_generated_terms(term: Term) -> None:
    interpreter = LambdaInterpreter()

    assert interpreter.parse(to_source(term)) == term


@given(term_strategy())
@settings(max_examples=80)
def test_pbt_alpha_equivalence_is_reflexive_for_generated_terms(
    term: Term,
) -> None:
    assert alpha_equivalent(term, term)


def test_complex_factorial_calculation_with_church_numerals() -> None:
    interpreter = LambdaInterpreter()
    true = interpreter.parse(r"\t. \f. t")
    false = interpreter.parse(r"\t. \f. f")
    if_ = interpreter.parse(r"\b. \x. \y. b x y")
    is_zero = Abs("n", apply_many(Var("n"), Abs("x", false), true))
    one = church(1)
    mult = interpreter.parse(r"\m. \n. \f. m (n f)")
    pred = interpreter.parse(
        r"\n. \f. \x. n (\g. \h. h (g f)) (\u. x) (\u. u)"
    )
    y_combinator = interpreter.parse(
        r"\f. (\x. f (x x)) (\x. f (x x))"
    )
    factorial_body = Abs(
        "fact",
        Abs(
            "n",
            apply_many(
                if_,
                App(is_zero, Var("n")),
                one,
                apply_many(
                    mult,
                    Var("n"),
                    App(Var("fact"), App(pred, Var("n"))),
                ),
            ),
        ),
    )
    factorial = App(y_combinator, factorial_body)

    result = interpreter.reduce(App(factorial, church(3)), limit=5000)

    assert result.normal_form
    assert church_to_int(result.final) == 6
