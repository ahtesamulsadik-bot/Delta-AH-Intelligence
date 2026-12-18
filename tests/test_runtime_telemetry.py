import unittest
from unittest.mock import patch
from types import SimpleNamespace

from core.model_gateway.telemetry import collect_runtime_telemetry


class RuntimeTelemetryTests(unittest.TestCase):
    def test_unknown_quota_and_session_are_not_fabricated(self):
        with patch("core.model_gateway.telemetry._gpu_metrics", return_value=None):
            data = collect_runtime_telemetry()
        self.assertIsNone(data["kaggle_quota"]["remaining"])
        self.assertIsNone(data["kaggle_quota"]["reset_at"])
        self.assertEqual(data["kaggle_quota"]["status"], "unknown")
        self.assertIsNone(data["kaggle_session"]["uptime_seconds"])
        self.assertGreaterEqual(data["runtime_process"]["uptime_seconds"], 0)
        self.assertIn("sampled_at", data)

    def test_gpu_metrics_parse_only_numeric_observations(self):
        result = SimpleNamespace(stdout="Tesla T4, 17, 2048, 15360\n")
        with patch("core.model_gateway.telemetry.subprocess.run", return_value=result):
            from core.model_gateway.telemetry import _gpu_metrics
            data = _gpu_metrics()
        self.assertEqual(data, [{
            "name": "Tesla T4",
            "utilization_percent": 17,
            "memory_used_mib": 2048,
            "memory_total_mib": 15360,
        }])

    def test_gpu_unavailable_is_null_not_error(self):
        from core.model_gateway.telemetry import _gpu_metrics
        with patch("core.model_gateway.telemetry.subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(_gpu_metrics())


if __name__ == "__main__":
    unittest.main()
