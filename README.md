# GROUP-NAME - lab 3 - variant 6

This project implements a small Lambda-calculus interpreter for Lab 3,
variant 6. It accepts lambda terms as immutable Python objects or as strings,
then reduces them with normal-order or applicative-order strategy.

The interpreter records the computational process as a sequence of alpha,
beta, and eta conversions. Each trace step contains the source term, the
replacement made by the interpreter, and the resulting term.

## Project structure

- `lambda_calculus.py` -- immutable AST, parser, interpreter, trace model,
  LaTeX visualization, and input validation decorators.
- `lambda_calculus_test.py` -- unit tests, practical examples, a factorial
  example with Church numerals, and property-based tests.
- `requirements.txt` -- runtime and test dependencies used by CI.

## Features

- Immutable term data model: `Var`, `Abs`, and `App`.
- String input language with variables, abstractions, applications, and
  parentheses.
- Normal-order and applicative-order beta reduction.
- Capture-avoiding substitution with alpha conversion.
- Eta conversion after beta reduction is finished.
- Computational trace with before/replacement/after strings for every step.
- LaTeX visualization as a sequence of formulas.
- Logging through the standard `logging` module.
- Aspect-oriented input validation through public API decorators.
- Direct PBT generator for the Lambda term data type. Tests build `Var`,
  `Abs`, and `App` values directly instead of converting from lists.
- Strict typing. The project is verified locally with `mypy . --strict`.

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

## Contribution

- GROUP-MEMBER (EMAIL) -- implementation, tests, and README.

## Changelog

- 25.05.2026 - 1
  - Implement Lab 3 variant 6 Lambda-calculus interpreter.
  - Add unit tests, PBT tests, and Church numeral factorial example.
  - Verify the implementation with strict mypy checks locally.
- 25.05.2026 - 0
  - Start from the laboratory template.

## Design notes

- The AST is immutable. This makes every reduction step explicit: a conversion
  returns a new term and leaves the previous term available for trace output.
- A mutable tree could update nodes in place and reduce allocation, but the
  trace would need defensive copies after every change. For this assignment the
  immutable version is safer, easier to test, and better aligned with
  Lambda-calculus substitution semantics.
- Public API validation is separated from interpreter logic by decorators.
  This keeps parser and reducer code focused on computation while still
  checking input types, empty strings, strategy names, and reduction limits.
- Property-based tests generate Lambda terms directly with Hypothesis recursive
  strategies. This keeps generated inputs meaningful for this domain and avoids
  indirect `from_list`-style conversions.
