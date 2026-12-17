""" Restricted mathematical expression; not executed Python Statement, object access, or arbitrary code . """
from __future__ import annotations
import ast
import math
import operator

FUNCTIONS = {
    'min': min, 'max': max, 'abs': abs, 'exp': math.exp, 'log': math.log,
    'floor': math.floor, 'sqrt': math.sqrt, 'sin': math.sin, 'cos': math.cos,
    'clamp': lambda v, low, high: max(low, min(high, v)),
}
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv}
COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt,
           ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}


class FormulaError(ValueError):
    pass


class Expression:
    def __init__(self, text: str):
        if not isinstance(text, str) or not 1 <= len(text) <= 1600:
            raise FormulaError(' Expression length must be 1 ~ 1600 Character ')
        self.text = text
        try:
            self.tree = ast.parse(text, mode='eval').body
        except (SyntaxError, RecursionError) as exc:
            raise FormulaError(' Formula syntax error : ' + str(exc)) from exc
        self.dependencies = set()
        nodes = list(ast.walk(self.tree))
        if len(nodes) > 250:
            raise FormulaError(' Maximum one formula per line 250 Syntax nodes ')
        allowed = (ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.UnaryOp,
                   ast.Call, ast.IfExp, ast.Compare, ast.BoolOp, ast.And, ast.Or,
                   ast.UAdd, ast.USub, *OPERATORS, ast.Pow, *COMPARE)
        call_heads={id(n.func) for n in nodes if isinstance(n,ast.Call)}
        for node in nodes:
            if not isinstance(node, allowed):
                raise FormulaError(' Mathematical expressions only; unsupported : ' + type(node).__name__)
            if isinstance(node, ast.Constant) and (type(node.value) not in (int, float) or not math.isfinite(node.value)):
                raise FormulaError(' Formula constants must be finite numbers. ')
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords:
                    raise FormulaError(' Supported functions. : ' + ', '.join(FUNCTIONS))
                count=len(node.args);name=node.func.id
                if (name in ('min','max') and count<2) or (name=='clamp' and count!=3) or (name not in ('min','max','clamp') and count!=1):
                    raise FormulaError('Invalid number of arguments for '+name)
            if isinstance(node, ast.Name):
                if id(node) not in call_heads:
                    if node.id.startswith('_') or not node.id.isascii():
                        raise FormulaError(' Variable names must consist of English letters, digits, and underscores ')
                    self.dependencies.add(node.id)

    def evaluate(self, values: dict[str, float]) -> float:
        def visit(node):
            if isinstance(node, ast.Constant):
                return float(node.value)
            if isinstance(node, ast.Name):
                if node.id not in values:
                    raise FormulaError(' No input value : ' + node.id)
                return values[node.id]
            if isinstance(node, ast.UnaryOp):
                return visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
            if isinstance(node, ast.BinOp):
                a, b = visit(node.left), visit(node.right)
                if isinstance(node.op, ast.Pow):
                    if abs(b) > 64 and not (0 <= a <= 1 and b >= 0):
                        raise FormulaError(' Absolute value of exponent cannot exceed 64')
                    return a ** b
                return OPERATORS[type(node.op)](a, b)
            if isinstance(node, ast.Call):
                return FUNCTIONS[node.func.id](*(visit(arg) for arg in node.args))
            if isinstance(node, ast.IfExp):
                return visit(node.body if visit(node.test) else node.orelse)
            if isinstance(node, ast.Compare):
                left = visit(node.left)
                for op, right in zip(node.ops, node.comparators):
                    value = visit(right)
                    if not COMPARE[type(op)](left, value):
                        return False
                    left = value
                return True
            if isinstance(node, ast.BoolOp):
                return all(visit(n) for n in node.values) if isinstance(node.op, ast.And) else any(visit(n) for n in node.values)
            raise FormulaError(' Syntax node that cannot be evaluated ')
        try:
            value = float(visit(self.tree))
            if not math.isfinite(value) or abs(value) > 1e12:
                raise FormulaError(' Result is not finite or absolute value exceeds 1e12')
            return value
        except FormulaError:
            raise
        except (ArithmeticError, ValueError, TypeError) as exc:
            raise FormulaError(str(exc)) from exc
