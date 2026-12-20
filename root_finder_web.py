import ast
import json
import math
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from root_finder import (
    BENCHMARK_RUNS,
    MAX_ITERATIONS,
    REFERENCE_ROOT,
    break_even_derivative,
    break_even_function,
    bisection,
    experiment_derivative,
    experiment_function,
    newton,
    reference_for_break_even,
)


CASES = {
    "experiment": {
        "title": "기본 실험",
        "formula": "f(x) = x³ - x - 2",
        "expression": "x^3 - x - 2",
        "derivative": "f'(x) = 3x² - 1",
        "note": "검증용 기준 근: 약 1.5213797068",
        "function": experiment_function,
        "derivative_function": experiment_derivative,
        "x_min": 0.0,
        "x_max": 3.0,
        "y_min": -5.0,
        "y_max": 5.0,
        "left": 1.0,
        "right": 2.0,
        "initial": 1.5,
        "reference": REFERENCE_ROOT,
    },
    "break_even": {
        "title": "손익분기점 응용",
        "formula": "P(q) = 0.0001q⁴ + 0.001q³ - 0.1q² + 10q - 500",
        "expression": "0.0001*x^4 + 0.001*x^3 - 0.1*x^2 + 10*x - 500",
        "derivative": "P'(q) = 0.0004q³ + 0.003q² - 0.2q + 10",
        "note": "가상 모델(실제 기업 자료 아님). 도함수는 P(q)를 직접 미분해 계산합니다.",
        "function": break_even_function,
        "derivative_function": break_even_derivative,
        "x_min": 0.0,
        "x_max": 75.0,
        "y_min": -700.0,
        "y_max": 3000.0,
        "left": 50.0,
        "right": 70.0,
        "initial": 60.0,
        "reference": reference_for_break_even(),
    },
    "custom": {
        "title": "내 함수",
        "formula": "f(x) = x³ - x - 2",
        "expression": "x^3 - x - 2",
        "derivative": "f'(x)는 수치 미분으로 근사합니다.",
        "note": "f(x)와 구간을 입력하면 근을 찾아봅니다.",
        "function": experiment_function,
        "derivative_function": experiment_derivative,
        "x_min": 0.0,
        "x_max": 3.0,
        "y_min": -5.0,
        "y_max": 5.0,
        "left": 1.0,
        "right": 2.0,
        "initial": 1.5,
        "reference": None,
    },
}
ALLOWED_TOLERANCES = {1e-2, 1e-4, 1e-8, 1e-12}
WEB_DIRECTORY = Path(__file__).resolve().parent
ALLOWED_FUNCTIONS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "sqrt": math.sqrt,
    "log": math.log,
    "exp": math.exp,
    "abs": abs,
}
ALLOWED_NAMES = set(ALLOWED_FUNCTIONS) | {"x", "pi", "e"}
ALLOWED_AST_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Call,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Pow,
    ast.USub,
    ast.UAdd,
)


def make_expression_function(expression):
    """Compile a small, validated math expression without exposing Python built-ins."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("함수식을 입력해 주세요.")
    if len(expression) > 200:
        raise ValueError("함수식은 200자 이내로 입력해 주세요.")

    normalized = expression.replace("^", "**").strip()
    try:
        syntax_tree = ast.parse(normalized, mode="eval")
    except SyntaxError:
        raise ValueError("함수식 문법을 확인해 주세요. 예: x^2 - 2")

    nodes = list(ast.walk(syntax_tree))
    if len(nodes) > 80:
        raise ValueError("함수식이 너무 복잡합니다.")
    for node in nodes:
        if not isinstance(node, ALLOWED_AST_NODES):
            raise ValueError("함수식에는 숫자, x, 사칙연산, 거듭제곱, 지원하는 함수만 사용할 수 있습니다.")
        if isinstance(node, ast.Name) and node.id not in ALLOWED_NAMES:
            raise ValueError("지원하지 않는 이름입니다: {}".format(node.id))
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("함수식에는 실수 숫자만 사용할 수 있습니다.")
            if not math.isfinite(node.value):
                raise ValueError("함수식의 숫자는 유한한 실수여야 합니다.")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCTIONS:
                raise ValueError("지원하는 함수만 사용할 수 있습니다: sin, cos, tan, sqrt, log, exp, abs")
            if len(node.args) != 1 or node.keywords:
                raise ValueError("수학 함수에는 괄호 안에 값 하나를 입력해 주세요.")
        if isinstance(node, ast.Pow):
            parent = next((item for item in nodes if isinstance(item, ast.BinOp) and item.op is node), None)
            exponent = parent.right if parent is not None else None
            sign = 1
            if isinstance(exponent, ast.UnaryOp) and isinstance(exponent.op, (ast.USub, ast.UAdd)):
                sign = -1 if isinstance(exponent.op, ast.USub) else 1
                exponent = exponent.operand
            if not isinstance(exponent, ast.Constant) or isinstance(exponent.value, bool):
                raise ValueError("거듭제곱 지수는 -20부터 20까지의 숫자로 입력해 주세요.")
            if not isinstance(exponent.value, (int, float)) or abs(sign * exponent.value) > 20:
                raise ValueError("거듭제곱 지수는 -20부터 20까지의 숫자로 입력해 주세요.")

    code = compile(syntax_tree, "<user-function>", "eval")
    allowed_globals = {"__builtins__": {}, **ALLOWED_FUNCTIONS, "pi": math.pi, "e": math.e}

    def function(x):
        try:
            value = eval(code, allowed_globals, {"x": x})
        except (ArithmeticError, TypeError, ValueError):
            raise ValueError("x = {}에서 함수값을 계산할 수 없습니다.".format(x))
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("x = {}에서 함수값이 유한한 실수가 아닙니다.".format(x))
        try:
            if not math.isfinite(value):
                raise ValueError("x = {}에서 함수값이 유한한 실수가 아닙니다.".format(x))
            return float(value)
        except OverflowError:
            raise ValueError("x = {}에서 함수값이 너무 커 계산할 수 없습니다.".format(x))

    return function


def numerical_derivative(function):
    """Estimate f'(x) with a centered difference around x."""
    def derivative(x):
        step = 1e-5 * max(1.0, abs(x))
        return (function(x + step) - function(x - step)) / (2 * step)

    return derivative


def function_for_case(case_key, expression=None):
    if case_key == "custom":
        return make_expression_function(expression), None
    if not isinstance(case_key, str) or case_key not in CASES:
        raise ValueError("알 수 없는 실험입니다.")
    case = CASES[case_key]
    return case["function"], case["derivative_function"]


def build_config():
    cases = {}
    for key, case in CASES.items():
        sample_count = 360
        samples = []
        for index in range(sample_count + 1):
            x_value = case["x_min"] + (case["x_max"] - case["x_min"]) * index / sample_count
            try:
                y_value = case["function"](x_value)
            except (OverflowError, ValueError):
                y_value = None
            if y_value is not None and not math.isfinite(y_value):
                y_value = None
            samples.append([x_value, y_value])

        cases[key] = {
            "title": case["title"],
            "formula": case["formula"],
            "expression": case["expression"],
            "derivative": case["derivative"],
            "note": case["note"],
            "x_min": case["x_min"],
            "x_max": case["x_max"],
            "y_min": case["y_min"],
            "y_max": case["y_max"],
            "left": case["left"],
            "right": case["right"],
            "initial": case["initial"],
            "reference": case["reference"],
            "samples": samples,
        }
    return {"cases": cases, "max_iterations": MAX_ITERATIONS, "benchmark_runs": BENCHMARK_RUNS}


def parse_finite_number(data, key):
    value = data.get(key)
    if isinstance(value, bool):
        raise ValueError("{}에는 유한한 실수를 입력해 주세요.".format(key))
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("{}에는 유한한 실수를 입력해 주세요.".format(key))
    if not math.isfinite(number):
        raise ValueError("{}에는 유한한 실수를 입력해 주세요.".format(key))
    return number


def average_time(operation):
    start = time.perf_counter()
    for _ in range(BENCHMARK_RUNS):
        operation()
    return (time.perf_counter() - start) / BENCHMARK_RUNS


def interval_values(data):
    case_key = data.get("case")
    function, _derivative = function_for_case(case_key, data.get("expression"))
    left = parse_finite_number(data, "left")
    right = parse_finite_number(data, "right")
    if left >= right:
        raise ValueError("이분법 구간은 왼쪽 끝점이 오른쪽 끝점보다 작아야 합니다.")

    try:
        f_left = function(left)
        f_right = function(right)
    except (OverflowError, ValueError):
        raise ValueError("구간 끝점의 함수값을 계산할 수 없습니다.")
    if not math.isfinite(f_left) or not math.isfinite(f_right):
        raise ValueError("구간 끝점의 함수값을 계산할 수 없습니다.")
    return {
        "case": case_key,
        "expression": data.get("expression") if case_key == "custom" else None,
        "left": left,
        "right": right,
        "f_left": f_left,
        "f_right": f_right,
        "has_root": f_left == 0 or f_right == 0 or (f_left > 0) != (f_right > 0),
        "unique_in_experiment_interval": case_key == "experiment" and left >= 1 and right <= 2,
    }


def compare_case(data):
    case_key = data.get("case")
    if not isinstance(case_key, str) or case_key not in CASES:
        raise ValueError("알 수 없는 실험입니다.")

    left = parse_finite_number(data, "left")
    right = parse_finite_number(data, "right")
    initial = parse_finite_number(data, "initial")
    tolerance = parse_finite_number(data, "tolerance")
    if left >= right:
        raise ValueError("이분법 구간은 왼쪽 끝점이 오른쪽 끝점보다 작아야 합니다.")
    if tolerance not in ALLOWED_TOLERANCES:
        raise ValueError("허용 오차는 1e-2, 1e-4, 1e-8, 1e-12 중에서 선택해 주세요.")

    interval = interval_values(data)
    function, derivative = function_for_case(case_key, data.get("expression"))
    if case_key == "custom":
        derivative = numerical_derivative(function)
        reference_result = bisection(function, left, right, 1e-13)
        reference = reference_result["root"] if reference_result["converged"] else None
    else:
        reference = CASES[case_key]["reference"]

    bisection_result = bisection(function, left, right, tolerance)
    newton_result = newton(function, derivative, initial, tolerance)
    results = {}
    for key, result, operation in (
        ("bisection", bisection_result, lambda: bisection(function, left, right, tolerance)),
        ("newton", newton_result, lambda: newton(function, derivative, initial, tolerance)),
    ):
        elapsed = None
        if result["converged"] or result["history"]:
            elapsed = average_time(operation) * 1000

        absolute_error = None
        relative_error = None
        if result["converged"] and result["root"] is not None and reference is not None:
            absolute_error = abs(result["root"] - reference)
            if reference != 0:
                relative_error = absolute_error / abs(reference)

        results[key] = {
            **result,
            "absolute_error": absolute_error,
            "relative_error": relative_error,
            "average_time_ms": elapsed,
        }

    return {
        **interval,
        "reference": reference,
        "results": results,
    }


def graph_samples(data):
    case_key = data.get("case")
    function, _derivative = function_for_case(case_key, data.get("expression"))
    x_min = parse_finite_number(data, "x_min")
    x_max = parse_finite_number(data, "x_max")
    if x_min >= x_max or x_max - x_min < 1e-8:
        raise ValueError("그래프 범위가 너무 좁거나 올바르지 않습니다.")
    if abs(x_min) > 1e6 or abs(x_max) > 1e6 or x_max - x_min > 1e6:
        raise ValueError("그래프 범위는 -1,000,000부터 1,000,000 사이에서 선택해 주세요.")

    samples = []
    values = []
    for index in range(401):
        x_value = x_min + (x_max - x_min) * index / 400
        try:
            y_value = function(x_value)
        except (OverflowError, ValueError):
            y_value = None
        samples.append([x_value, y_value])
        if y_value is not None and math.isfinite(y_value):
            values.append(y_value)
    if not values:
        raise ValueError("이 범위에서는 그래프에 표시할 함수값이 없습니다.")

    y_min = min(values)
    y_max = max(values)
    if y_min == y_max:
        padding = max(abs(y_min) * 0.1, 1.0)
    else:
        padding = (y_max - y_min) * 0.08
    return {
        "samples": samples,
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min - padding,
        "y_max": y_max + padding,
    }


class RootFinderHandler(BaseHTTPRequestHandler):
    def send_body(self, body, content_type, status=200):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def send_json(self, data, status=200):
        self.send_body(
            json.dumps(data, ensure_ascii=False, allow_nan=False),
            "application/json; charset=utf-8",
            status,
        )

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            file_path = WEB_DIRECTORY / "root_finder_web.html"
            content_type = "text/html; charset=utf-8"
        elif path == "/app.js":
            file_path = WEB_DIRECTORY / "root_finder_web.js"
            content_type = "text/javascript; charset=utf-8"
        elif path == "/api/config":
            self.send_json(build_config())
            return
        elif path == "/api/graph":
            parameters = parse_qs(urlparse(self.path).query)
            data = {
                "case": parameters.get("case", [""])[0],
                "expression": parameters.get("expression", [""])[0],
                "x_min": parameters.get("x_min", [""])[0],
                "x_max": parameters.get("x_max", [""])[0],
            }
            try:
                self.send_json(graph_samples(data))
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            return
        elif path == "/api/interval":
            parameters = parse_qs(urlparse(self.path).query)
            data = {
                "case": parameters.get("case", [""])[0],
                "left": parameters.get("left", [""])[0],
                "right": parameters.get("right", [""])[0],
            }
            try:
                self.send_json(interval_values(data))
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            return
        else:
            self.send_json({"error": "요청한 주소를 찾을 수 없습니다."}, 404)
            return

        try:
            content = file_path.read_text(encoding="utf-8")
        except OSError:
            self.send_json({"error": "화면 파일을 읽을 수 없습니다."}, 500)
            return
        self.send_body(content, content_type)

    def do_POST(self):
        if urlparse(self.path).path != "/api/compare":
            self.send_json({"error": "요청한 주소를 찾을 수 없습니다."}, 404)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > 10000:
                raise ValueError("요청 데이터 크기가 올바르지 않습니다.")
            data = json.loads(self.rfile.read(content_length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("요청 데이터 형식이 올바르지 않습니다.")
            response = compare_case(data)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json({"error": "JSON 요청 형식이 올바르지 않습니다."}, 400)
            return
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
            return
        self.send_json(response)

    def log_message(self, format_string, *args):
        print("{} - {}".format(self.address_string(), format_string % args))


def run_server(host="0.0.0.0", port=8000):
    server = ThreadingHTTPServer((host, port), RootFinderHandler)
    print("Root Finder web app listening on http://{}:{}".format(host, port), flush=True)
    print("CodeSpaces에서 포트 8000을 열어 브라우저 화면을 확인하세요.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nRoot Finder 서버를 종료합니다.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
