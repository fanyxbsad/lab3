# GROUP 6 - lab 3 - variant 6

This project implements a Lambda-calculus interpreter for Lab 3, variant 6.
It accepts lambda terms as immutable Python objects (eDSL composition of
`Var`, `Abs`, `App`) or as strings, then reduces them with normal-order or
applicative-order strategy using alpha, beta, and eta conversions.

## Project structure

- `lambda_calculus.py` -- Lambda calculus interpreter: immutable AST
  (`Var`, `Abs`, `App`), parser, alpha/beta/eta conversions, normal-order
  and applicative-order reduction, step-by-step trace, LaTeX visualization,
  AOP-style input validation. Run directly (`python lambda_calculus.py`)
  to print the computational process examples.
- `lambda_calculus_test.py` -- unit and PBT tests.
- `requirements.txt` -- test dependencies (hypothesis).

## Features

- String parser supporting `\x. x`, parenthesized applications `(\x. x) y`
- eDSL object composition with `Var`, `Abs`, `App` dataclasses
- Normal-order and applicative-order reduction strategies
- Alpha conversion with capture avoidance
- Beta reduction with capture-avoiding substitution
- Eta conversion (automatic after beta reduction is finished)
- Step-by-step reduction trace (before / replacement / after)
- LaTeX visualization as a sequence of formulas
- Church numerals: zero, successor, multiplication, predecessor
- Church booleans: true, false, if
- Y combinator with factorial as a complex test
- Logging via Python `logging` module
- AOP-style input validation decorators for all public API methods
- PBT: `test_pbt_parser_round_trips_generated_terms`,
  `test_pbt_alpha_equivalence_is_reflexive_for_generated_terms`
- Strict typing verified with `mypy . --strict`

## Computational process examples

The simplest beta reduction replaces `x` by `y` in the body `x`.

```text
initial: (\x. x) y
step 1: beta
  before:      (\x. x) y
  replacement: replace x with y in x
  after:       y
final: y
status: normal form
```

Alpha conversion appears when direct substitution would capture a free
variable. In `(\x. \y. x) y`, the inner `y` is renamed before beta reduction.

```text
initial: (\x. \y. x) y
step 1: alpha
  before:      (\x. \y. x) y
  replacement: rename y to y_1 to avoid capture
  after:       (\x. \y_1. x) y
step 2: beta
  before:      (\x. \y_1. x) y
  replacement: replace x with y in \y_1. x
  after:       \y_1. y
final: \y_1. y
status: normal form
```

Eta conversion is applied after beta reduction is over.

```text
initial: (\y. \x. y x) f
step 1: beta
  before:      (\y. \x. y x) f
  replacement: replace y with f in \x. y x
  after:       \x. f x
step 2: eta
  before:      \x. f x
  replacement: replace \x. f x with f
  after:       f
final: f
status: normal form
```

The trace can also be visualized as LaTeX formulas by calling
`LambdaInterpreter.visualize_latex(result)`.

The CI pipeline runs `python lambda_calculus.py` and prints the full
reduction trace for each example directly in the GitHub Actions log, so
the step-by-step computational process is visible in every CI report.

## Contribution

- Fan Yuxin (2568823977@qq.com) -- implementation, tests, and README.

## Changelog

- 25.05.2026 - 1
  Implement Lambda-calculus interpreter, unit tests, PBT tests,
  Church numeral factorial example, mypy strict verification.
- 23.05.2026 - 0
  Start from laboratory template.

## Design notes

- The AST is immutable (`frozen=True` dataclasses). This makes every reduction
  step explicit: a conversion returns a new term and leaves the previous term
  available for trace output. A mutable tree could update nodes in place, but
  the trace would need defensive copies after every change. The immutable
  version is safer and better aligned with Lambda-calculus substitution
  semantics.
- Public API validation is separated from interpreter logic by AOP-style
  decorators (`validate_arguments`). This keeps parser and reducer code
  focused on computation while still checking input types, empty strings,
  strategy names, and reduction limits.
- Property-based tests generate Lambda terms directly with Hypothesis
  recursive strategies (`st.recursive`). This keeps generated inputs
  meaningful for the Lambda-calculus domain.
