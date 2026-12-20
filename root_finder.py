import math
import os
import time

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError:
    tk = None
    messagebox = None
    ttk = None


REFERENCE_ROOT = 1.5213797068045676
MAX_ITERATIONS = 1000
BENCHMARK_RUNS = 100


def experiment_function(x):
    return x ** 3 - x - 2


def experiment_derivative(x):
    return 3 * x ** 2 - 1


def break_even_function(q):
    return 0.0001 * q ** 4 + 0.001 * q ** 3 - 0.1 * q ** 2 + 10 * q - 500


def break_even_derivative(q):
    # P(q)를 미분한 식: 0.0004q^3 + 0.003q^2 - 0.2q + 10
    return 0.0004 * q ** 3 + 0.003 * q ** 2 - 0.2 * q + 10


def make_result(root=None, history=None, converged=False, message=""):
    return {
        "root": root,
        "history": history or [],
        "iterations": len(history or []),
        "converged": converged,
        "message": message,
    }


def bisection(function, left, right, tolerance, max_iterations=MAX_ITERATIONS):
    """Return each interval and midpoint used by the bisection method."""
    try:
        f_left = function(left)
        f_right = function(right)
    except (OverflowError, ValueError):
        return make_result(message="구간 끝점의 함수값을 계산할 수 없습니다.")

    if not math.isfinite(f_left) or not math.isfinite(f_right):
        return make_result(message="구간 끝점의 함수값을 계산할 수 없습니다.")
    if f_left == 0:
        return make_result(left, converged=True, message="왼쪽 끝점이 근입니다.")
    if f_right == 0:
        return make_result(right, converged=True, message="오른쪽 끝점이 근입니다.")
    if (f_left > 0) == (f_right > 0):
        return make_result(message="구간 양 끝 함수값의 부호가 같아 이분법을 적용할 수 없습니다.")

    history = []
    for _ in range(max_iterations):
        midpoint = (left + right) / 2
        try:
            f_midpoint = function(midpoint)
        except (OverflowError, ValueError):
            return make_result(history=history, message="중간값의 함수값을 계산할 수 없습니다.")
        if not math.isfinite(f_midpoint):
            return make_result(history=history, message="중간값의 함수값을 계산할 수 없습니다.")

        history.append({
            "left": left,
            "right": right,
            "midpoint": midpoint,
            "value": f_midpoint,
        })

        # 중간값이 근이거나 기존 구간의 반폭이 허용 오차 이하이면 멈춘다.
        if f_midpoint == 0 or (right - left) / 2 <= tolerance:
            return make_result(midpoint, history, True, "구간 반폭이 허용 오차 이하입니다.")

        if (f_left > 0) != (f_midpoint > 0):
            right = midpoint
            f_right = f_midpoint
        else:
            left = midpoint
            f_left = f_midpoint

    return make_result(history=history, message="최대 반복 횟수에 도달했습니다.")


def newton(function, derivative, initial_value, tolerance, max_iterations=MAX_ITERATIONS):
    """Return the old and new approximation at every Newton iteration."""
    current = initial_value
    history = []

    for _ in range(max_iterations):
        try:
            function_value = function(current)
            slope = derivative(current)
        except (OverflowError, ValueError):
            return make_result(history=history, message="함수값 또는 도함수값을 계산할 수 없습니다.")

        if not math.isfinite(function_value) or not math.isfinite(slope):
            return make_result(history=history, message="함수값 또는 도함수값을 계산할 수 없습니다.")
        if abs(slope) < 1e-14:
            return make_result(history=history, message="도함수값이 0에 가까워 뉴턴법을 중단했습니다.")

        next_value = current - function_value / slope
        if not math.isfinite(next_value):
            return make_result(history=history, message="다음 근사값이 유한한 실수가 아닙니다.")

        history.append({
            "old": current,
            "new": next_value,
            "value": function_value,
            "derivative": slope,
        })

        if abs(next_value - current) <= tolerance:
            return make_result(next_value, history, True, "연속한 근사값의 차이가 허용 오차 이하입니다.")
        current = next_value

    return make_result(history=history, message="최대 반복 횟수에 도달했습니다.")


def reference_for_break_even():
    """Calculate a comparison reference from the sign-changing interval [0, 50]."""
    result = bisection(break_even_function, 0.0, 50.0, 1e-13)
    return result["root"] if result["converged"] else None


class RootFinderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Root Finder - 실근 근사 알고리즘 비교")
        self.root.geometry("1120x900")
        self.root.minsize(900, 720)

        self.tolerance = tk.StringVar(value="1e-8")
        self.speed = tk.IntVar(value=5)
        self.selected_method = tk.StringVar(value="bisection")
        self.tabs = {}

        self._build_interface()

    def _build_interface(self):
        title = ttk.Label(
            self.root,
            text="Root Finder | 실근 근사 알고리즘 비교",
            font=("맑은 고딕", 17, "bold"),
        )
        title.pack(anchor="w", padx=12, pady=(10, 4))

        note = ttk.Label(
            self.root,
            text="사잇값 정리로 근의 존재를 확인하고, 이분법과 뉴턴법의 계산 과정을 비교합니다.",
            font=("맑은 고딕", 10),
        )
        note.pack(anchor="w", padx=12, pady=(0, 8))

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        cases = [
            {
                "key": "experiment",
                "title": "기본 실험",
                "function": experiment_function,
                "derivative": experiment_derivative,
                "formula": "f(x) = x^3 - x - 2      f'(x) = 3x^2 - 1",
                "x_min": 0.0,
                "x_max": 3.0,
                "y_min": -5.0,
                "y_max": 5.0,
                "left": "1",
                "right": "2",
                "initial": "1.5",
                "reference": REFERENCE_ROOT,
                "example_note": "검증용 기준 근: 1.5213797068045676",
            },
            {
                "key": "break_even",
                "title": "손익분기점 응용",
                "function": break_even_function,
                "derivative": break_even_derivative,
                "formula": "P(q) = 0.0001q^4 + 0.001q^3 - 0.1q^2 + 10q - 500",
                "x_min": 0.0,
                "x_max": 75.0,
                "y_min": -700.0,
                "y_max": 3000.0,
                "left": "50",
                "right": "70",
                "initial": "60",
                "reference": reference_for_break_even(),
                "example_note": (
                    "가상 모델(실제 기업 자료 아님). 실제 미분 결과: "
                    "P'(q) = 0.0004q^3 + 0.003q^2 - 0.2q + 10"
                ),
            },
        ]

        for case in cases:
            frame = ttk.Frame(notebook, padding=8)
            notebook.add(frame, text=case["title"])
            self._build_case_tab(frame, case)

    def _build_case_tab(self, frame, case):
        inputs = ttk.Frame(frame)
        inputs.pack(fill="x", pady=(0, 6))

        ttk.Label(inputs, text="허용 오차").grid(row=0, column=0, padx=(0, 4), sticky="w")
        tolerance_box = ttk.Combobox(
            inputs,
            textvariable=self.tolerance,
            values=("1e-2", "1e-4", "1e-8", "1e-12"),
            state="readonly",
            width=9,
        )
        tolerance_box.grid(row=0, column=1, padx=(0, 14), sticky="w")

        ttk.Label(inputs, text="이분법 구간 [a, b]").grid(row=0, column=2, padx=(0, 4), sticky="w")
        left_entry = ttk.Entry(inputs, width=9)
        left_entry.insert(0, case["left"])
        left_entry.grid(row=0, column=3, padx=(0, 3))
        right_entry = ttk.Entry(inputs, width=9)
        right_entry.insert(0, case["right"])
        right_entry.grid(row=0, column=4, padx=(0, 14))

        ttk.Label(inputs, text="뉴턴 초기값").grid(row=0, column=5, padx=(0, 4), sticky="w")
        initial_entry = ttk.Entry(inputs, width=9)
        initial_entry.insert(0, case["initial"])
        initial_entry.grid(row=0, column=6, padx=(0, 14))

        ttk.Button(
            inputs,
            text="두 방법 비교 (100회 평균)",
            command=lambda key=case["key"]: self.compare(key),
        ).grid(row=0, column=7, sticky="e")
        inputs.columnconfigure(7, weight=1)

        ttk.Label(frame, text=case["formula"], font=("맑은 고딕", 11, "bold")).pack(anchor="w", pady=2)
        ttk.Label(frame, text=case["example_note"], wraplength=1040).pack(anchor="w", pady=(0, 3))

        status = ttk.Label(frame, text="", wraplength=1050, justify="left")
        status.pack(fill="x", pady=(0, 5))

        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(0, 4))
        ttk.Label(controls, text="애니메이션:").pack(side="left")
        ttk.Radiobutton(
            controls,
            text="이분법",
            variable=self.selected_method,
            value="bisection",
        ).pack(side="left", padx=(3, 10))
        ttk.Radiobutton(
            controls,
            text="뉴턴법",
            variable=self.selected_method,
            value="newton",
        ).pack(side="left", padx=(0, 10))
        ttk.Button(controls, text="시작", command=lambda key=case["key"]: self.start_animation(key)).pack(side="left", padx=2)
        ttk.Button(controls, text="일시정지", command=lambda key=case["key"]: self.pause_animation(key)).pack(side="left", padx=2)
        ttk.Button(controls, text="다시 실행", command=lambda key=case["key"]: self.restart_animation(key)).pack(side="left", padx=2)
        ttk.Button(controls, text="초기화", command=lambda key=case["key"]: self.reset_case(key)).pack(side="left", padx=2)
        ttk.Label(controls, text="속도").pack(side="left", padx=(12, 3))
        ttk.Scale(controls, from_=1, to=10, variable=self.speed, orient="horizontal", length=120).pack(side="left")
        ttk.Label(controls, text="느림 → 빠름").pack(side="left", padx=4)

        graph = tk.Canvas(frame, height=290, background="white", highlightthickness=1, highlightbackground="#cccccc")
        graph.pack(fill="both", expand=True, pady=(2, 6))

        performance = tk.Canvas(
            frame,
            height=165,
            background="white",
            highlightthickness=1,
            highlightbackground="#cccccc",
        )
        performance.pack(fill="x", pady=(0, 6))

        columns = ("method", "status", "iterations", "root", "absolute", "relative", "time")
        table = ttk.Treeview(frame, columns=columns, show="headings", height=3)
        headings = {
            "method": ("알고리즘", 100),
            "status": ("수렴 여부", 85),
            "iterations": ("반복 횟수", 80),
            "root": ("근사값", 180),
            "absolute": ("절대 오차", 130),
            "relative": ("상대 오차", 130),
            "time": ("평균 시간 (ms)", 120),
        }
        for column, (heading, width) in headings.items():
            table.heading(column, text=heading)
            table.column(column, width=width, anchor="center")
        table.pack(fill="x")

        self.tabs[case["key"]] = {
            "case": case,
            "left_entry": left_entry,
            "right_entry": right_entry,
            "initial_entry": initial_entry,
            "status": status,
            "graph": graph,
            "performance": performance,
            "table": table,
            "results": {},
            "animation": None,
            "after_id": None,
            "paused": False,
        }
        for entry in (left_entry, right_entry, initial_entry):
            entry.bind("<FocusOut>", lambda _event, key=case["key"]: self.refresh_ivt(key))
            entry.bind("<Return>", lambda _event, key=case["key"]: self.refresh_ivt(key))
        graph.bind("<Configure>", lambda _event, key=case["key"]: self.draw_graph(key))
        performance.bind("<Configure>", lambda _event, key=case["key"]: self.draw_performance(key))
        self.refresh_ivt(case["key"])

    def get_inputs(self, key):
        tab = self.tabs[key]
        try:
            left = float(tab["left_entry"].get())
            right = float(tab["right_entry"].get())
            initial = float(tab["initial_entry"].get())
            tolerance = float(self.tolerance.get())
        except ValueError:
            raise ValueError("구간과 초기값에는 유효한 실수를 입력해 주세요.")

        if not all(math.isfinite(value) for value in (left, right, initial, tolerance)):
            raise ValueError("입력값은 유한한 실수여야 합니다.")
        if left >= right:
            raise ValueError("이분법 구간은 왼쪽 끝점이 오른쪽 끝점보다 작아야 합니다.")
        if tolerance <= 0:
            raise ValueError("허용 오차는 0보다 커야 합니다.")
        return left, right, initial, tolerance

    def refresh_ivt(self, key):
        tab = self.tabs[key]
        case = tab["case"]
        try:
            left, right, _initial, _tolerance = self.get_inputs(key)
            try:
                f_left = case["function"](left)
                f_right = case["function"](right)
            except (OverflowError, ValueError):
                raise ValueError("구간 끝점의 함수값을 계산할 수 없습니다.")
            if not math.isfinite(f_left) or not math.isfinite(f_right):
                summary = "사잇값 정리 확인 실패: 구간 끝 함수값이 유한하지 않습니다."
            elif f_left == 0 or f_right == 0 or (f_left > 0) != (f_right > 0):
                summary = (
                    "사잇값 정리: 다항함수는 연속이며 "
                    "f(a) = {:.6g}, f(b) = {:.6g} 이므로 이 구간에 실근이 존재합니다."
                ).format(f_left, f_right)
            else:
                summary = (
                    "사잇값 정리: f(a) = {:.6g}, f(b) = {:.6g}로 부호가 같아 "
                    "현재 구간에서는 근의 존재를 보장할 수 없습니다."
                ).format(f_left, f_right)

            if key == "experiment" and left >= 1 and right <= 2:
                if f_left == 0 or f_right == 0 or (f_left > 0) != (f_right > 0):
                    summary += " 또한 f'(x) = 3x² - 1 > 0이므로 이 구간의 실근은 하나뿐입니다."
                else:
                    summary += " 또한 f'(x) = 3x² - 1 > 0이므로 이 구간의 실근은 최대 하나입니다."
            elif key == "break_even":
                summary += " 손익분기점 기본 근사값은 [0, 50]에서 별도로 계산합니다."
            for method, label in (("bisection", "이분법"), ("newton", "뉴턴법")):
                result = tab["results"].get(method)
                if result is not None and not result["converged"]:
                    summary += "  {}: {}".format(label, result["message"])
            tab["status"].configure(text=summary)
        except (ValueError, OverflowError) as error:
            tab["status"].configure(text=str(error))
        self.draw_graph(key)

    def compare(self, key):
        tab = self.tabs[key]
        case = tab["case"]
        try:
            left, right, initial, tolerance = self.get_inputs(key)
        except ValueError as error:
            messagebox.showerror("입력 확인", str(error), parent=self.root)
            return

        bisect_result = bisection(case["function"], left, right, tolerance)
        newton_result = newton(case["function"], case["derivative"], initial, tolerance)
        bisect_time = None
        if bisect_result["converged"] or bisect_result["history"]:
            bisect_time = self.average_time(
                lambda: bisection(case["function"], left, right, tolerance)
            )
        newton_time = None
        if newton_result["converged"] or newton_result["history"]:
            newton_time = self.average_time(
                lambda: newton(case["function"], case["derivative"], initial, tolerance)
            )

        tab["results"] = {
            "bisection": bisect_result,
            "newton": newton_result,
            "bisection_time": bisect_time,
            "newton_time": newton_time,
        }
        self.update_table(key)
        self.draw_performance(key)
        self.refresh_ivt(key)

    @staticmethod
    def average_time(operation):
        start = time.perf_counter()
        for _ in range(BENCHMARK_RUNS):
            operation()
        elapsed = time.perf_counter() - start
        return elapsed / BENCHMARK_RUNS

    def error_for(self, case, result):
        root = result["root"]
        reference = case["reference"]
        if root is None or reference is None or not result["converged"]:
            return None, None
        absolute_error = abs(root - reference)
        relative_error = absolute_error / abs(reference) if reference != 0 else None
        return absolute_error, relative_error

    def update_table(self, key):
        tab = self.tabs[key]
        case = tab["case"]
        table = tab["table"]
        for item in table.get_children():
            table.delete(item)

        for method, label in (("bisection", "이분법"), ("newton", "뉴턴법")):
            result = tab["results"][method]
            absolute_error, relative_error = self.error_for(case, result)
            root_text = "{:.14g}".format(result["root"]) if result["root"] is not None else "-"
            absolute_text = "{:.4g}".format(absolute_error) if absolute_error is not None else "기준값 없음"
            relative_text = "{:.4g}".format(relative_error) if relative_error is not None else "기준값 없음"
            elapsed = tab["results"][method + "_time"]
            time_text = "{:.6g}".format(elapsed * 1000) if elapsed is not None else "측정 불가"
            table.insert(
                "",
                "end",
                values=(
                    label,
                    "수렴" if result["converged"] else "실패",
                    result["iterations"],
                    root_text,
                    absolute_text,
                    relative_text,
                    time_text,
                ),
            )

    def start_animation(self, key):
        tab = self.tabs[key]
        case = tab["case"]
        try:
            left, right, initial, tolerance = self.get_inputs(key)
        except ValueError as error:
            messagebox.showerror("입력 확인", str(error), parent=self.root)
            return

        method = self.selected_method.get()
        if method == "bisection":
            result = bisection(case["function"], left, right, tolerance)
        else:
            result = newton(case["function"], case["derivative"], initial, tolerance)

        if not result["history"]:
            tab["status"].configure(text=result["message"])
            return
        self._cancel_animation(tab)
        tab["animation"] = {"method": method, "result": result, "index": 0}
        tab["paused"] = False
        self.animate_step(key)

    def pause_animation(self, key):
        tab = self.tabs[key]
        if tab["animation"] is None:
            return
        if tab["paused"]:
            tab["paused"] = False
            self.animate_step(key)
        else:
            tab["paused"] = True
            self._cancel_animation(tab)

    def restart_animation(self, key):
        self.start_animation(key)

    def reset_case(self, key):
        tab = self.tabs[key]
        self._cancel_animation(tab)
        tab["animation"] = None
        tab["paused"] = False
        tab["results"] = {}
        for item in tab["table"].get_children():
            tab["table"].delete(item)
        self.draw_performance(key)
        self.refresh_ivt(key)

    @staticmethod
    def _cancel_animation(tab):
        if tab["after_id"] is not None:
            tab["graph"].after_cancel(tab["after_id"])
            tab["after_id"] = None

    def animate_step(self, key):
        tab = self.tabs[key]
        animation = tab["animation"]
        if animation is None or tab["paused"]:
            return

        result = animation["result"]
        index = animation["index"]
        self.draw_graph(key)
        if index >= len(result["history"]):
            tab["status"].configure(text="애니메이션 완료: " + result["message"])
            tab["after_id"] = None
            return

        animation["index"] += 1
        tab["status"].configure(
            text="{} 애니메이션: {} / {}회 반복".format(
                "이분법" if animation["method"] == "bisection" else "뉴턴법",
                animation["index"],
                result["iterations"],
            )
        )
        delay = max(100, 1100 - int(self.speed.get()) * 100)
        tab["after_id"] = tab["graph"].after(delay, lambda: self.animate_step(key))

    def draw_graph(self, key):
        tab = self.tabs.get(key)
        if tab is None:
            return
        canvas = tab["graph"]
        canvas.delete("all")
        width = max(canvas.winfo_width(), 360)
        height = max(canvas.winfo_height(), 180)
        case = tab["case"]

        left_margin, right_margin = 58, 18
        top_margin, bottom_margin = 18, 38
        plot_left, plot_right = left_margin, width - right_margin
        plot_top, plot_bottom = top_margin, height - bottom_margin

        x_min, x_max = case["x_min"], case["x_max"]
        y_min, y_max = case["y_min"], case["y_max"]

        def point(x, y):
            px = plot_left + (x - x_min) / (x_max - x_min) * (plot_right - plot_left)
            py = plot_bottom - (y - y_min) / (y_max - y_min) * (plot_bottom - plot_top)
            return px, py

        canvas.create_text(plot_left, 8, anchor="nw", text="함수 그래프 및 반복 과정", font=("맑은 고딕", 9, "bold"))

        x_ticks = [0, 0.5, 1, 1.5, 2, 2.5, 3] if key == "experiment" else list(range(0, 76, 10))
        for x_tick in x_ticks:
            px, _ = point(x_tick, 0)
            canvas.create_line(px, plot_top, px, plot_bottom, fill="#eeeeee")
            canvas.create_text(px, plot_bottom + 14, text="{:g}".format(x_tick), fill="#555555", font=("맑은 고딕", 8))

        for index in range(6):
            y_tick = y_min + (y_max - y_min) * index / 5
            _, py = point(x_min, y_tick)
            canvas.create_line(plot_left, py, plot_right, py, fill="#eeeeee")
            canvas.create_text(plot_left - 6, py, text="{:.3g}".format(y_tick), anchor="e", fill="#555555", font=("맑은 고딕", 8))

        if y_min <= 0 <= y_max:
            _, y_axis = point(x_min, 0)
            canvas.create_line(plot_left, y_axis, plot_right, y_axis, fill="#444444", width=1.2)
        else:
            y_axis = plot_bottom
        if x_min <= 0 <= x_max:
            x_axis, _ = point(0, y_min)
            canvas.create_line(x_axis, plot_top, x_axis, plot_bottom, fill="#444444", width=1.2)
        else:
            x_axis = plot_left

        canvas.create_text(plot_right - 2, y_axis - 12, text="x", anchor="e", fill="#333333")
        canvas.create_text(x_axis + 7, plot_top + 2, text="f(x)", anchor="nw", fill="#333333")

        previous = None
        sample_count = max(300, int(plot_right - plot_left))
        for index in range(sample_count + 1):
            x_value = x_min + (x_max - x_min) * index / sample_count
            try:
                y_value = case["function"](x_value)
            except (OverflowError, ValueError):
                previous = None
                continue
            if not math.isfinite(y_value) or y_value < y_min - 10 * (y_max - y_min) or y_value > y_max + 10 * (y_max - y_min):
                previous = None
                continue
            current = point(x_value, y_value)
            if previous is not None:
                canvas.create_line(previous[0], previous[1], current[0], current[1], fill="#2463a6", width=2)
            previous = current

        reference = case["reference"]
        if reference is not None and x_min <= reference <= x_max:
            px, py = point(reference, 0)
            canvas.create_line(px, plot_top, px, plot_bottom, fill="#388e3c", dash=(3, 3))
            canvas.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#388e3c", outline="")
            canvas.create_text(px + 6, py - 13, text="근", anchor="w", fill="#2e7d32", font=("맑은 고딕", 9, "bold"))

        animation = tab["animation"]
        if animation is not None and animation["index"] > 0:
            self.draw_animation_overlay(canvas, animation, point, plot_left, plot_right, plot_top, plot_bottom, case)

    def draw_animation_overlay(self, canvas, animation, point, plot_left, plot_right, plot_top, plot_bottom, case):
        row = animation["result"]["history"][animation["index"] - 1]
        if animation["method"] == "bisection":
            left_x, _ = point(row["left"], 0)
            right_x, _ = point(row["right"], 0)
            mid_x, mid_y = point(row["midpoint"], row["value"])
            axis_y = point(0, 0)[1]
            canvas.create_line(left_x, axis_y, right_x, axis_y, fill="#d97800", width=5, capstyle="round")
            canvas.create_line(mid_x, axis_y - 9, mid_x, axis_y + 9, fill="#c62828", width=2)
            canvas.create_oval(mid_x - 4, mid_y - 4, mid_x + 4, mid_y + 4, fill="#c62828", outline="")
            canvas.create_text(mid_x + 7, axis_y + 12, text="중간값", anchor="nw", fill="#c62828", font=("맑은 고딕", 8))
            canvas.create_text(plot_left + 6, plot_top + 17, text="현재 구간 [{:.6g}, {:.6g}]".format(row["left"], row["right"]), anchor="nw", fill="#a45b00")
        else:
            old_x, old_y = row["old"], case["function"](row["old"])
            tangent_value = row["derivative"]
            x_end_1 = case["x_min"]
            x_end_2 = case["x_max"]
            y_end_1 = old_y + tangent_value * (x_end_1 - old_x)
            y_end_2 = old_y + tangent_value * (x_end_2 - old_x)
            first = point(x_end_1, max(case["y_min"], min(case["y_max"], y_end_1)))
            second = point(x_end_2, max(case["y_min"], min(case["y_max"], y_end_2)))
            canvas.create_line(first[0], first[1], second[0], second[1], fill="#8e44ad", dash=(5, 3), width=2)
            old_point = point(old_x, old_y)
            next_point = point(row["new"], 0)
            canvas.create_oval(old_point[0] - 4, old_point[1] - 4, old_point[0] + 4, old_point[1] + 4, fill="#e67e22", outline="")
            canvas.create_line(next_point[0], plot_top, next_point[0], plot_bottom, fill="#c62828", dash=(3, 3))
            canvas.create_oval(next_point[0] - 4, next_point[1] - 4, next_point[0] + 4, next_point[1] + 4, fill="#c62828", outline="")
            canvas.create_text(plot_left + 6, plot_top + 17, text="xₙ = {:.7g}  →  xₙ₊₁ = {:.7g}".format(old_x, row["new"]), anchor="nw", fill="#6c3483")

    def draw_performance(self, key):
        tab = self.tabs.get(key)
        if tab is None:
            return
        canvas = tab["performance"]
        canvas.delete("all")
        width = max(canvas.winfo_width(), 360)
        height = max(canvas.winfo_height(), 140)
        canvas.create_text(8, 6, anchor="nw", text="오차 및 실행 시간 비교 (오차 세로축은 log₁₀)", font=("맑은 고딕", 9, "bold"))

        split = int(width * 0.62)
        left, top, bottom = 52, 28, height - 24
        right = split - 16
        canvas.create_line(left, top, left, bottom, fill="#555555")
        canvas.create_line(left, bottom, right, bottom, fill="#555555")
        canvas.create_text((left + right) / 2, height - 5, text="반복 횟수", fill="#555555", font=("맑은 고딕", 8))
        canvas.create_text(5, (top + bottom) / 2, text="log₁₀(절대 오차)", angle=90, fill="#555555", font=("맑은 고딕", 8))

        results = tab["results"]
        errors = []
        if results:
            for method in ("bisection", "newton"):
                result = results[method]
                reference = tab["case"]["reference"]
                if reference is not None and result["converged"]:
                    for index, row in enumerate(result["history"], 1):
                        estimate = row.get("midpoint", row.get("new"))
                        error = abs(estimate - reference)
                        errors.append((method, index, error))

        if errors:
            min_log = min(-14.0, min(math.log10(max(error, 1e-15)) for _, _, error in errors))
            max_log = max(-1.0, max(math.log10(max(error, 1e-15)) for _, _, error in errors))
            if max_log - min_log < 1:
                max_log = min_log + 1
            max_iteration = max(index for _, index, _ in errors)
            colors = {"bisection": "#d97800", "newton": "#2463a6"}
            for tick in range(5):
                log_value = min_log + (max_log - min_log) * tick / 4
                y = bottom - tick / 4 * (bottom - top)
                canvas.create_line(left, y, right, y, fill="#eeeeee")
                canvas.create_text(left - 5, y, text="10^{:.0f}".format(log_value), anchor="e", fill="#555555", font=("맑은 고딕", 7))
            for method in ("bisection", "newton"):
                points = []
                for item_method, iteration, error in errors:
                    if item_method != method:
                        continue
                    x = left + iteration / max(max_iteration, 1) * (right - left)
                    log_error = math.log10(max(error, 1e-15))
                    y = bottom - (log_error - min_log) / (max_log - min_log) * (bottom - top)
                    points.append((x, y))
                for first, second in zip(points, points[1:]):
                    canvas.create_line(first[0], first[1], second[0], second[1], fill=colors[method], width=2)
                for x, y in points:
                    canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=colors[method], outline="")
        else:
            canvas.create_text((left + right) / 2, (top + bottom) / 2, text="비교 실행 후 반복별 오차가 표시됩니다.", fill="#777777")

        canvas.create_text(left + 8, top + 2, anchor="nw", text="● 이분법", fill="#d97800", font=("맑은 고딕", 8))
        canvas.create_text(left + 72, top + 2, anchor="nw", text="● 뉴턴법", fill="#2463a6", font=("맑은 고딕", 8))

        bar_left = split + 20
        bar_right = width - 18
        canvas.create_text(bar_left, top - 8, anchor="nw", text="평균 실행 시간 (ms, 100회)", fill="#555555", font=("맑은 고딕", 8))
        canvas.create_line(bar_left, bottom, bar_right, bottom, fill="#555555")
        timings = []
        if results:
            for label, method, color in (
                ("이분법", "bisection", "#d97800"),
                ("뉴턴법", "newton", "#2463a6"),
            ):
                value = results[method + "_time"]
                if value is not None:
                    timings.append((label, value * 1000, color))
        if len(timings) == 2:
            largest = max(value for _label, value, _color in timings) or 1
            available = max(20, bar_right - bar_left - 48)
            for index, (label, value, color) in enumerate(timings):
                y = top + 25 + index * 38
                canvas.create_text(bar_left, y + 7, anchor="w", text=label, fill="#444444", font=("맑은 고딕", 8))
                x_start = bar_left + 42
                x_end = x_start + value / largest * available
                canvas.create_rectangle(x_start, y, x_end, y + 14, fill=color, outline="")
                canvas.create_text(min(x_end + 4, bar_right), y + 7, anchor="w", text="{:.5g}".format(value), fill="#333333", font=("맑은 고딕", 8))
        elif len(timings) == 1:
            label, value, _color = timings[0]
            canvas.create_text(
                (bar_left + bar_right) / 2,
                (top + bottom) / 2,
                text="{}: {:.5g} ms (비교할 유효 측정값 없음)".format(label, value),
                fill="#555555",
                font=("맑은 고딕", 8),
            )
        else:
            label = "측정 불가" if results else "아직 측정되지 않음"
            canvas.create_text((bar_left + bar_right) / 2, (top + bottom) / 2, text=label, fill="#777777", font=("맑은 고딕", 8))


def main():
    # CodeSpaces does not provide a desktop display, so use the browser interface there.
    if tk is None or (os.name != "nt" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))):
        from root_finder_web import run_server
        run_server()
        return

    root = tk.Tk()
    RootFinderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
