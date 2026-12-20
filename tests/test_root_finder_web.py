import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest import mock

import root_finder
from root_finder_web import (
    RootFinderHandler,
    compare_case,
    graph_samples,
    interval_values,
    make_expression_function,
    numerical_derivative,
)


class RootFinderWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), RootFinderHandler)
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        cls.base_url = "http://127.0.0.1:{}".format(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.server_thread.join(timeout=2)

    def test_browser_files_and_config_are_served(self):
        with urlopen(self.base_url + "/") as response:
            page = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("Root Finder", page)
            self.assertIn('/app.js', page)
            self.assertIn("먼저 읽어보기", page)
            self.assertIn('id="result-summary"', page)
            self.assertIn('data-case="custom"', page)
            self.assertIn('id="zoom-in"', page)
            self.assertIn('id="zoom-out"', page)

        with urlopen(self.base_url + "/app.js") as response:
            script = response.read().decode("utf-8")
            self.assertIn("function drawGraph()", script)
            self.assertIn("function explainResults(data)", script)

        with urlopen(self.base_url + "/api/config") as response:
            config = json.loads(response.read().decode("utf-8"))
        self.assertEqual(config["benchmark_runs"], 100)
        self.assertEqual(len(config["cases"]["experiment"]["samples"]), 361)
        self.assertIn("custom", config["cases"])
        self.assertAlmostEqual(config["cases"]["break_even"]["reference"], 38.0353302678, places=8)

        with urlopen(
            self.base_url + "/api/graph?case=custom&expression=x%5E2&x_min=1&x_max=2"
        ) as response:
            zoomed_graph = json.loads(response.read().decode("utf-8"))
        self.assertEqual(zoomed_graph["x_min"], 1)
        self.assertEqual(zoomed_graph["x_max"], 2)

    def test_interval_uses_exact_function_values(self):
        data = interval_values({"case": "experiment", "left": 1, "right": 2})
        self.assertEqual(data["f_left"], -2)
        self.assertEqual(data["f_right"], 4)
        self.assertTrue(data["has_root"])
        self.assertTrue(data["unique_in_experiment_interval"])

    def test_custom_function_uses_caret_and_numerical_newton_derivative(self):
        function = make_expression_function("x^2 - 2")
        self.assertAlmostEqual(function(2), 2)
        self.assertAlmostEqual(numerical_derivative(function)(2), 4, places=7)

        result = compare_case({
            "case": "custom",
            "expression": "x^2 - 2",
            "left": 1,
            "right": 2,
            "initial": 1.5,
            "tolerance": 1e-8,
        })
        self.assertTrue(result["has_root"])
        self.assertTrue(result["results"]["bisection"]["converged"])
        self.assertTrue(result["results"]["newton"]["converged"])
        self.assertAlmostEqual(result["results"]["newton"]["root"], 2 ** 0.5, places=8)
        self.assertLess(result["results"]["newton"]["absolute_error"], 1e-8)

        request = Request(
            self.base_url + "/api/compare",
            data=json.dumps({
                "case": "custom",
                "expression": "x^2 - 2",
                "left": 1,
                "right": 2,
                "initial": 1.5,
                "tolerance": 1e-8,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            response_result = json.loads(response.read().decode("utf-8"))
        self.assertAlmostEqual(response_result["reference"], 2 ** 0.5, places=8)
        self.assertTrue(response_result["results"]["newton"]["converged"])

    def test_custom_math_functions_and_graph_zoom_samples(self):
        function = make_expression_function("sin(x) - 0.5")
        self.assertAlmostEqual(function(0), -0.5)
        graph = graph_samples({
            "case": "custom",
            "expression": "x^2",
            "x_min": 1,
            "x_max": 2,
        })
        self.assertEqual(len(graph["samples"]), 401)
        self.assertAlmostEqual(graph["samples"][0][0], 1)
        self.assertAlmostEqual(graph["samples"][-1][0], 2)
        self.assertGreater(graph["y_min"], 0)
        self.assertGreater(graph["y_max"], 4)

    def test_custom_expression_rejects_python_code(self):
        with self.assertRaisesRegex(ValueError, "지원하는"):
            make_expression_function("__import__('os').system('echo unsafe')")

    def test_comparison_returns_results_and_100_run_timings(self):
        result = compare_case({
            "case": "experiment",
            "left": 1,
            "right": 2,
            "initial": 1.5,
            "tolerance": 1e-8,
        })
        self.assertTrue(result["results"]["bisection"]["converged"])
        self.assertTrue(result["results"]["newton"]["converged"])
        self.assertLessEqual(result["results"]["bisection"]["absolute_error"], 1e-8)
        self.assertLessEqual(result["results"]["newton"]["absolute_error"], 1e-8)
        self.assertGreater(result["results"]["bisection"]["average_time_ms"], 0)
        self.assertGreater(result["results"]["newton"]["average_time_ms"], 0)

    def test_break_even_default_interval_disables_bisection(self):
        result = compare_case({
            "case": "break_even",
            "left": 50,
            "right": 70,
            "initial": 60,
            "tolerance": 1e-8,
        })
        self.assertFalse(result["results"]["bisection"]["converged"])
        self.assertIsNone(result["results"]["bisection"]["average_time_ms"])
        self.assertTrue(result["results"]["newton"]["converged"])
        self.assertAlmostEqual(result["results"]["newton"]["root"], 38.0353302678, places=8)

    def test_invalid_inputs_return_clear_errors(self):
        with self.assertRaisesRegex(ValueError, "허용 오차"):
            compare_case({
                "case": "experiment",
                "left": 1,
                "right": 2,
                "initial": 1.5,
                "tolerance": 0.1,
            })
        with self.assertRaisesRegex(ValueError, "알 수 없는 실험"):
            interval_values({"case": [], "left": 1, "right": 2})

        request = Request(
            self.base_url + "/api/compare",
            data=json.dumps({
                "case": "experiment",
                "left": 1,
                "right": 2,
                "initial": 1.5,
                "tolerance": 0.1,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 400)
        payload = json.loads(error.exception.read().decode("utf-8"))
        self.assertIn("허용 오차", payload["error"])
        error.exception.close()

    @unittest.skipIf(os.name == "nt", "CodeSpaces uses the headless Linux launch path.")
    def test_headless_main_selects_browser_server(self):
        with mock.patch.dict(os.environ, {"DISPLAY": "", "WAYLAND_DISPLAY": ""}):
            with mock.patch("root_finder_web.run_server") as run_server:
                root_finder.main()
        run_server.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
