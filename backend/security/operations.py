"""Small, bounded arithmetic expression evaluator used by pure tools."""

import ast
import math
import operator

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def evaluate_expression(expression: str) -> float:
    if not isinstance(expression, str) or len(expression) > 512:
        raise ValueError("Expression exceeds the limit.")
    tree = ast.parse(expression, mode="eval")
    nodes = list(ast.walk(tree))
    if len(nodes) > 64:
        raise ValueError("Expression is too complex.")

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if abs(node.value) > 1_000_000_000_000:
                raise ValueError("Number exceeds the limit.")
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("Exponent exceeds the limit.")
            result = OPS[type(node.op)](left, right)
            if not math.isfinite(float(result)) or abs(result) > 1e100:
                raise ValueError("Result exceeds the limit.")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
            return OPS[type(node.op)](evaluate(node.operand))
        raise ValueError("Expression contains a prohibited operation.")

    return float(evaluate(tree))
