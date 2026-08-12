"""FastAPI backend for the engineering calculator UI.

Run locally with:

    uvicorn calculator:app --reload
"""

from __future__ import annotations

import ast
import math
import operator
from pathlib import Path
from typing import Callable, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


class CalculationRequest(BaseModel):
    expression: str = Field(..., min_length=1, max_length=256)
    angle_mode: Literal["DEG", "RAD", "GRAD"] = "DEG"
    ans: float = 0.0


class CalculationResponse(BaseModel):
    expression: str
    result: float
    formatted: str
    angle_mode: str


class SafeEvaluator(ast.NodeVisitor):
    """Evaluate a small, deliberately limited math expression language."""

    _binary_operators: dict[type[ast.operator], Callable[[float, float], float]] = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
        ast.FloorDiv: operator.floordiv,
    }
    _unary_operators: dict[type[ast.unaryop], Callable[[float], float]] = {
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    def __init__(self, angle_mode: str, ans: float) -> None:
        self.angle_mode = angle_mode
        self.names: dict[str, float] = {
            "pi": math.pi,
            "e": math.e,
            "tau": math.tau,
            "phi": (1 + math.sqrt(5)) / 2,
            "ans": ans,
        }

    def evaluate(self, expression: str) -> float:
        tree = ast.parse(expression, mode="eval")
        value = self.visit(tree.body)
        if not math.isfinite(value):
            raise ValueError("The result is outside the supported range")
        return float(value)

    def visit_Constant(self, node: ast.Constant) -> float:
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Only real numbers are supported")
        value = float(node.value)
        if not math.isfinite(value):
            raise ValueError("Invalid numeric value")
        return value

    def visit_Name(self, node: ast.Name) -> float:
        try:
            return self.names[node.id.lower()]
        except KeyError as exc:
            raise ValueError(f"Unknown symbol: {node.id}") from exc

    def visit_UnaryOp(self, node: ast.UnaryOp) -> float:
        operation = self._unary_operators.get(type(node.op))
        if operation is None:
            raise ValueError("Unsupported unary operator")
        return self._check_result(operation(self.visit(node.operand)))

    def visit_BinOp(self, node: ast.BinOp) -> float:
        operation = self._binary_operators.get(type(node.op))
        if operation is None:
            raise ValueError("Unsupported operator")
        left = self.visit(node.left)
        right = self.visit(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent must be between -1000 and 1000")
        try:
            return self._check_result(operation(left, right))
        except (OverflowError, ZeroDivisionError, ValueError) as exc:
            raise ValueError("That calculation is undefined") from exc

    def visit_Call(self, node: ast.Call) -> float:
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError("Only supported math functions can be used")

        function_name = node.func.id.lower()
        arguments = [self.visit(argument) for argument in node.args]
        function = self._functions().get(function_name)
        if function is None:
            raise ValueError(f"Unknown function: {node.func.id}")
        try:
            return self._check_result(function(*arguments))
        except (TypeError, ValueError, OverflowError, ZeroDivisionError) as exc:
            raise ValueError("That function cannot be evaluated for these values") from exc

    def generic_visit(self, node: ast.AST) -> float:
        raise ValueError(f"Unsupported expression element: {type(node).__name__}")

    def _functions(self) -> dict[str, Callable[..., float]]:
        return {
            "abs": abs,
            "ceil": math.ceil,
            "cbrt": lambda value: math.copysign(abs(value) ** (1 / 3), value),
            "cos": lambda value: math.cos(self._to_radians(value)),
            "cosh": math.cosh,
            "deg": math.degrees,
            "exp": math.exp,
            "factorial": self._factorial,
            "floor": math.floor,
            "hypot": math.hypot,
            "ln": math.log,
            "log": math.log10,
            "log10": math.log10,
            "rad": math.radians,
            "sin": lambda value: math.sin(self._to_radians(value)),
            "sqrt": math.sqrt,
            "tan": lambda value: math.tan(self._to_radians(value)),
            "tanh": math.tanh,
            "asin": lambda value: self._from_radians(math.asin(value)),
            "acos": lambda value: self._from_radians(math.acos(value)),
            "atan": lambda value: self._from_radians(math.atan(value)),
        }

    def _to_radians(self, value: float) -> float:
        if self.angle_mode == "DEG":
            return math.radians(value)
        if self.angle_mode == "GRAD":
            return value * math.pi / 200
        return value

    def _from_radians(self, value: float) -> float:
        if self.angle_mode == "DEG":
            return math.degrees(value)
        if self.angle_mode == "GRAD":
            return value * 200 / math.pi
        return value

    @staticmethod
    def _factorial(value: float) -> int:
        if not value.is_integer() or not 0 <= value <= 1000:
            raise ValueError("factorial needs a non-negative integer up to 1000")
        return math.factorial(int(value))

    @staticmethod
    def _check_result(value: float) -> float:
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("The result is outside the supported range")
        return value


def normalize_expression(expression: str) -> str:
    """Convert calculator-friendly symbols into the expression syntax we parse."""
    replacements = {
        "×": "*",
        "÷": "/",
        "−": "-",
        "^": "**",
        "π": "pi",
        "√": "sqrt",
    }
    for source, target in replacements.items():
        expression = expression.replace(source, target)
    return expression.strip()


def format_result(value: float) -> str:
    if value == 0:
        return "0"
    if abs(value) >= 1e10 or abs(value) < 1e-8:
        return f"{value:.8e}"
    return f"{value:,.12g}"


app = FastAPI(
    title="Nexus Engineering Calculator",
    description="A modern engineering calculator with a safe JSON calculation API.",
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/calc", response_model=CalculationResponse)
async def calculate(payload: CalculationRequest) -> CalculationResponse:
    expression = normalize_expression(payload.expression)
    if not expression:
        raise HTTPException(status_code=422, detail="Expression cannot be empty")

    try:
        result = SafeEvaluator(payload.angle_mode, payload.ans).evaluate(expression)
    except (SyntaxError, ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc) or "Invalid expression") from exc

    return CalculationResponse(
        expression=payload.expression,
        result=result,
        formatted=format_result(result),
        angle_mode=payload.angle_mode,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("calculator:app", host="127.0.0.1", port=8000, reload=True)
