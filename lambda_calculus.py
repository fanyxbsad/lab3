from __future__ import annotations

import functools
import inspect
import logging
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Literal, Mapping, Optional, Set, Tuple
from typing import TypeVar, Union, cast

LOGGER = logging.getLogger(__name__)

ConversionKind = Literal["alpha", "beta", "eta"]
Strategy = Literal["normal", "applicative"]


class LambdaCalculusError(ValueError):
    pass


class InputValidationError(LambdaCalculusError):
    pass


class LambdaSyntaxError(LambdaCalculusError):
    pass


@dataclass(frozen=True)
class Var:
    name: str

    def __post_init__(self) -> None:
        if not _is_identifier(self.name):
            raise InputValidationError(
                "variable name should be a non-empty identifier"
            )


@dataclass(frozen=True)
class Abs:
    param: str
    body: "Term"

    def __post_init__(self) -> None:
        if not _is_identifier(self.param):
            raise InputValidationError(
                "abstraction parameter should be a valid identifier"
            )


@dataclass(frozen=True)
class App:
    func: "Term"
    arg: "Term"


Term = Union[Var, Abs, App]


@dataclass(frozen=True)
class ReductionStep:
    kind: ConversionKind
    before: Term
    after: Term
    replacement: str

    def as_text(self, number: int) -> str:
        return (
            f"step {number}: {self.kind}\n"
            f"  before:      {to_source(self.before)}\n"
            f"  replacement: {self.replacement}\n"
            f"  after:       {to_source(self.after)}"
        )


@dataclass(frozen=True)
class ReductionResult:
    initial: Term
    final: Term
    steps: Tuple[ReductionStep, ...]
    normal_form: bool
    limit_reached: bool

    def describe(self) -> str:
        lines = [f"initial: {to_source(self.initial)}"]
        for number, step in enumerate(self.steps, start=1):
            lines.append(step.as_text(number))
        lines.append(f"final: {to_source(self.final)}")
        if self.limit_reached:
            lines.append("status: reduction limit reached")
        elif self.normal_form:
            lines.append("status: normal form")
        return "\n".join(lines)


@dataclass(frozen=True)
class _AlphaChange:
    old: str
    new: str


@dataclass(frozen=True)
class _ReductionCandidate:
    after: Term
    steps: Tuple[ReductionStep, ...]


F = TypeVar("F", bound=Callable[..., object])
Validator = Callable[[object], None]


def validate_arguments(
    rules: Mapping[str, Validator],
) -> Callable[[F], F]:
    def decorate(function: F) -> F:
        signature = inspect.signature(function)

        @functools.wraps(function)
        def wrapped(*args: object, **kwargs: object) -> object:
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError as error:
                raise InputValidationError(str(error)) from error
            bound.apply_defaults()
            for name, validator in rules.items():
                validator(bound.arguments[name])
            return function(*args, **kwargs)

        return cast(F, wrapped)

    return decorate


def _validate_source(value: object) -> None:
    if not isinstance(value, str):
        raise InputValidationError("source should be a string")
    if value.strip() == "":
        raise InputValidationError("source should not be empty")


def _validate_term(value: object) -> None:
    if not isinstance(value, (Var, Abs, App)):
        raise InputValidationError("term should be Var, Abs, or App")


def _validate_source_or_term(value: object) -> None:
    if isinstance(value, str):
        _validate_source(value)
        return
    _validate_term(value)


def _validate_strategy(value: object) -> None:
    if value not in ("normal", "applicative"):
        raise InputValidationError(
            "strategy should be 'normal' or 'applicative'"
        )


def _validate_limit(value: object) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise InputValidationError("limit should be an integer")
    if value < 0:
        raise InputValidationError("limit should be non-negative")


def _validate_result(value: object) -> None:
    if not isinstance(value, ReductionResult):
        raise InputValidationError("result should be a ReductionResult")


def _is_identifier(value: str) -> bool:
    return re.fullmatch(r"[A-Za-z_][A-Za-z0-9_']*", value) is not None


class LambdaInterpreter:
    @validate_arguments({"source": _validate_source})
    def parse(self, source: str) -> Term:
        return _Parser(source).parse()

    @validate_arguments(
        {
            "term": _validate_source_or_term,
            "strategy": _validate_strategy,
            "limit": _validate_limit,
        }
    )
    def execute(
        self,
        term: Union[str, Term],
        strategy: Strategy = "normal",
        limit: int = 100,
    ) -> ReductionResult:
        parsed = self.parse(term) if isinstance(term, str) else term
        return self.reduce(parsed, strategy=strategy, limit=limit)

    @validate_arguments(
        {
            "term": _validate_term,
            "strategy": _validate_strategy,
            "limit": _validate_limit,
        }
    )
    def reduce(
        self,
        term: Term,
        strategy: Strategy = "normal",
        limit: int = 100,
    ) -> ReductionResult:
        current = term
        steps: List[ReductionStep] = []

        while True:
            candidate = _next_beta_step(current, strategy)
            if candidate is None:
                candidate = _next_eta_step(current)
            if candidate is None:
                return ReductionResult(
                    initial=term,
                    final=current,
                    steps=tuple(steps),
                    normal_form=True,
                    limit_reached=False,
                )
            if len(steps) + len(candidate.steps) > limit:
                return ReductionResult(
                    initial=term,
                    final=current,
                    steps=tuple(steps),
                    normal_form=False,
                    limit_reached=True,
                )
            steps.extend(candidate.steps)
            current = candidate.after
            for step in candidate.steps:
                LOGGER.info(
                    "%s conversion: %s -> %s",
                    step.kind,
                    to_source(step.before),
                    to_source(step.after),
                )

    @validate_arguments({"result": _validate_result})
    def visualize_latex(self, result: ReductionResult) -> str:
        lines = [r"\[", r"\begin{aligned}"]
        lines.append(f"& {to_latex(result.initial)}")
        for step in result.steps:
            replacement = _latex_text(step.replacement)
            lines.append(
                rf"& \xrightarrow{{\{step.kind}}} "
                rf"{to_latex(step.after)}"
                rf"\quad \text{{{replacement}}}"
            )
        lines.append(r"\end{aligned}")
        lines.append(r"\]")
        return "\n".join(lines)


class _Parser:
    def __init__(self, source: str) -> None:
        self._tokens = _tokenize(source)
        self._position = 0

    def parse(self) -> Term:
        term = self._parse_term()
        if self._peek() is not None:
            raise LambdaSyntaxError(
                f"unexpected token {self._peek()!r} at the end of input"
            )
        return term

    def _parse_term(self) -> Term:
        if self._peek() in ("\\", "lambda"):
            return self._parse_abstraction()
        return self._parse_application()

    def _parse_abstraction(self) -> Term:
        self._advance()
        parameter = self._advance_identifier("expected parameter name")
        self._expect(".")
        return Abs(parameter, self._parse_term())

    def _parse_application(self) -> Term:
        term = self._parse_atom()
        while self._peek_is_atom_start():
            term = App(term, self._parse_atom())
        return term

    def _parse_atom(self) -> Term:
        token = self._peek()
        if token is None:
            raise LambdaSyntaxError("unexpected end of input")
        if token == "(":
            self._advance()
            term = self._parse_term()
            self._expect(")")
            return term
        if _is_identifier(token) and token != "lambda":
            self._advance()
            return Var(token)
        raise LambdaSyntaxError(f"unexpected token {token!r}")

    def _peek_is_atom_start(self) -> bool:
        token = self._peek()
        return token == "(" or (
            token is not None and _is_identifier(token) and token != "lambda"
        )

    def _peek(self) -> Optional[str]:
        if self._position >= len(self._tokens):
            return None
        return self._tokens[self._position]

    def _advance(self) -> str:
        token = self._peek()
        if token is None:
            raise LambdaSyntaxError("unexpected end of input")
        self._position += 1
        return token

    def _advance_identifier(self, message: str) -> str:
        token = self._advance()
        if not _is_identifier(token) or token == "lambda":
            raise LambdaSyntaxError(message)
        return token

    def _expect(self, expected: str) -> None:
        token = self._advance()
        if token != expected:
            raise LambdaSyntaxError(
                f"expected {expected!r}, got {token!r}"
            )


def _tokenize(source: str) -> List[str]:
    tokens: List[str] = []
    position = 0
    while position < len(source):
        if source[position].isspace():
            position += 1
            continue
        match = re.match(
            r"lambda|[A-Za-z_][A-Za-z0-9_']*|[().\\]",
            source[position:],
        )
        if match is None:
            raise LambdaSyntaxError(
                f"unexpected character {source[position]!r}"
            )
        tokens.append(match.group(0))
        position += len(match.group(0))
    return tokens


def to_source(term: Term) -> str:
    if isinstance(term, Var):
        return term.name
    if isinstance(term, Abs):
        return f"\\{term.param}. {to_source(term.body)}"
    function = _parenthesize_source(term.func, in_function=True)
    argument = _parenthesize_source(term.arg, in_function=False)
    return f"{function} {argument}"


def _parenthesize_source(term: Term, in_function: bool) -> str:
    if isinstance(term, Abs):
        return f"({to_source(term)})"
    if isinstance(term, App) and not in_function:
        return f"({to_source(term)})"
    return to_source(term)


def to_latex(term: Term) -> str:
    if isinstance(term, Var):
        return _latex_identifier(term.name)
    if isinstance(term, Abs):
        return (
            rf"\lambda {_latex_identifier(term.param)}.\,"
            rf"{to_latex(term.body)}"
        )
    function = _parenthesize_latex(term.func, in_function=True)
    argument = _parenthesize_latex(term.arg, in_function=False)
    return rf"{function}\ {argument}"


def _parenthesize_latex(term: Term, in_function: bool) -> str:
    if isinstance(term, Abs):
        return rf"\left({to_latex(term)}\right)"
    if isinstance(term, App) and not in_function:
        return rf"\left({to_latex(term)}\right)"
    return to_latex(term)


def _latex_identifier(value: str) -> str:
    return value.replace("_", r"\_")


def _latex_text(value: str) -> str:
    return value.replace("\\", r"\textbackslash{}").replace("_", r"\_")


def free_variables(term: Term) -> Set[str]:
    if isinstance(term, Var):
        return {term.name}
    if isinstance(term, Abs):
        return free_variables(term.body) - {term.param}
    return free_variables(term.func) | free_variables(term.arg)


def _all_names(term: Term) -> Set[str]:
    if isinstance(term, Var):
        return {term.name}
    if isinstance(term, Abs):
        return {term.param} | _all_names(term.body)
    return _all_names(term.func) | _all_names(term.arg)


def _fresh_name(base: str, used_names: Set[str]) -> str:
    index = 1
    while True:
        candidate = f"{base}_{index}"
        if candidate not in used_names:
            return candidate
        index += 1


def alpha_equivalent(left: Term, right: Term) -> bool:
    return _alpha_equivalent(left, right, {}, {})


def _alpha_equivalent(
    left: Term,
    right: Term,
    left_env: Dict[str, str],
    right_env: Dict[str, str],
) -> bool:
    if isinstance(left, Var):
        if not isinstance(right, Var):
            return False
        if left.name in left_env:
            return left_env[left.name] == right.name
        return right.name not in right_env and left.name == right.name
    if isinstance(left, Abs):
        if not isinstance(right, Abs):
            return False
        next_left_env = dict(left_env)
        next_right_env = dict(right_env)
        next_left_env[left.param] = right.param
        next_right_env[right.param] = left.param
        return _alpha_equivalent(
            left.body,
            right.body,
            next_left_env,
            next_right_env,
        )
    if not isinstance(right, App):
        return False
    return _alpha_equivalent(
        left.func,
        right.func,
        left_env,
        right_env,
    ) and _alpha_equivalent(
        left.arg,
        right.arg,
        left_env,
        right_env,
    )


def _next_beta_step(term: Term, strategy: Strategy) -> Optional[
    _ReductionCandidate
]:
    return _beta_step(term, normal=(strategy == "normal"))


def _beta_step(term: Term, normal: bool) -> Optional[_ReductionCandidate]:
    if isinstance(term, App):
        if normal and isinstance(term.func, Abs):
            return _make_beta_candidate(term)
        if not isinstance(term.func, Abs):
            func_candidate = _beta_step(term.func, normal)
            if func_candidate is not None:
                return _wrap_candidate(
                    func_candidate,
                    lambda changed: App(changed, term.arg),
                )
        arg_candidate = _beta_step(term.arg, normal)
        if arg_candidate is not None:
            return _wrap_candidate(
                arg_candidate,
                lambda changed: App(term.func, changed),
            )
        if isinstance(term.func, Abs):
            return _make_beta_candidate(term)
        return None
    if isinstance(term, Abs):
        body_candidate = _beta_step(term.body, normal)
        if body_candidate is not None:
            return _wrap_candidate(
                body_candidate,
                lambda changed: Abs(term.param, changed),
            )
    return None


def _next_eta_step(term: Term) -> Optional[_ReductionCandidate]:
    if isinstance(term, Abs):
        if (
            isinstance(term.body, App)
            and term.body.arg == Var(term.param)
            and term.param not in free_variables(term.body.func)
        ):
            after = term.body.func
            return _ReductionCandidate(
                after=after,
                steps=(
                    ReductionStep(
                        kind="eta",
                        before=term,
                        after=after,
                        replacement=(
                            f"replace \\{term.param}. "
                            f"{to_source(term.body.func)} {term.param} "
                            f"with {to_source(after)}"
                        ),
                    ),
                ),
            )
        body_candidate = _next_eta_step(term.body)
        if body_candidate is not None:
            return _wrap_candidate(
                body_candidate,
                lambda changed: Abs(term.param, changed),
            )
        return None
    if isinstance(term, App):
        function_candidate = _next_eta_step(term.func)
        if function_candidate is not None:
            return _wrap_candidate(
                function_candidate,
                lambda changed: App(changed, term.arg),
            )
        argument_candidate = _next_eta_step(term.arg)
        if argument_candidate is not None:
            return _wrap_candidate(
                argument_candidate,
                lambda changed: App(term.func, changed),
            )
    return None


def _wrap_candidate(
    candidate: _ReductionCandidate,
    wrap: Callable[[Term], Term],
) -> _ReductionCandidate:
    return _ReductionCandidate(
        after=wrap(candidate.after),
        steps=tuple(
            ReductionStep(
                kind=step.kind,
                before=wrap(step.before),
                after=wrap(step.after),
                replacement=step.replacement,
            )
            for step in candidate.steps
        ),
    )


def _make_beta_candidate(redex: App) -> _ReductionCandidate:
    abstraction = cast(Abs, redex.func)
    used_names = _all_names(redex)
    used_names |= free_variables(redex.arg)
    prepared_body, alpha_changes = _prepare_for_substitution(
        abstraction.body,
        abstraction.param,
        redex.arg,
        used_names,
    )

    steps: List[ReductionStep] = []
    beta_before: Term = redex
    if alpha_changes:
        alpha_after = App(Abs(abstraction.param, prepared_body), redex.arg)
        steps.append(
            ReductionStep(
                kind="alpha",
                before=redex,
                after=alpha_after,
                replacement="; ".join(
                    f"rename {change.old} to {change.new} to avoid capture"
                    for change in alpha_changes
                ),
            )
        )
        beta_before = alpha_after

    after = _unsafe_substitute(prepared_body, abstraction.param, redex.arg)
    steps.append(
        ReductionStep(
            kind="beta",
            before=beta_before,
            after=after,
            replacement=(
                f"replace {abstraction.param} with {to_source(redex.arg)} "
                f"in {to_source(prepared_body)}"
            ),
        )
    )
    return _ReductionCandidate(after=after, steps=tuple(steps))


def _prepare_for_substitution(
    term: Term,
    variable: str,
    replacement: Term,
    used_names: Set[str],
) -> Tuple[Term, List[_AlphaChange]]:
    if isinstance(term, Var):
        return term, []
    if isinstance(term, App):
        function, function_changes = _prepare_for_substitution(
            term.func,
            variable,
            replacement,
            used_names,
        )
        next_used = set(used_names) | _all_names(function)
        argument, argument_changes = _prepare_for_substitution(
            term.arg,
            variable,
            replacement,
            next_used,
        )
        return App(function, argument), function_changes + argument_changes

    if term.param == variable:
        return term, []

    parameter = term.param
    body = term.body
    changes: List[_AlphaChange] = []
    if parameter in free_variables(replacement) and variable in free_variables(
        body
    ):
        new_parameter = _fresh_name(parameter, used_names)
        body = _rename_occurrences(body, parameter, new_parameter)
        changes.append(_AlphaChange(parameter, new_parameter))
        parameter = new_parameter
        used_names = used_names | {new_parameter}

    prepared_body, nested_changes = _prepare_for_substitution(
        body,
        variable,
        replacement,
        used_names,
    )
    return Abs(parameter, prepared_body), changes + nested_changes


def _rename_occurrences(term: Term, old: str, new: str) -> Term:
    if isinstance(term, Var):
        return Var(new) if term.name == old else term
    if isinstance(term, App):
        return App(
            _rename_occurrences(term.func, old, new),
            _rename_occurrences(term.arg, old, new),
        )
    if term.param == old:
        return term
    return Abs(term.param, _rename_occurrences(term.body, old, new))


def _unsafe_substitute(term: Term, variable: str, replacement: Term) -> Term:
    if isinstance(term, Var):
        return replacement if term.name == variable else term
    if isinstance(term, App):
        return App(
            _unsafe_substitute(term.func, variable, replacement),
            _unsafe_substitute(term.arg, variable, replacement),
        )
    if term.param == variable:
        return term
    return Abs(
        term.param,
        _unsafe_substitute(term.body, variable, replacement),
    )


def _run_demo() -> None:
    interp = LambdaInterpreter()
    examples = [
        ("Beta reduction (identity function)", r"(\x. x) y", "normal", 10),
        ("Alpha conversion prevents capture", r"(\x. \y. x) y", "normal", 10),
        ("Eta conversion after beta", r"(\y. \x. y x) f", "normal", 10),
        (
            "Applicative order hits limit (Omega)",
            r"(\x. y) ((\z. z z) (\z. z z))",
            "applicative",
            5,
        ),
        (
            "Normal order avoids Omega (same term)",
            r"(\x. y) ((\z. z z) (\z. z z))",
            "normal",
            10,
        ),
    ]
    for label, source, strategy, limit in examples:
        result = interp.reduce(
            interp.parse(source),
            strategy=cast(Strategy, strategy),
            limit=limit,
        )
        print(f"\n{'=' * 60}")
        print(f"  {label}")
        print(f"{'=' * 60}")
        print(result.describe())
    print()


if __name__ == "__main__":
    _run_demo()
