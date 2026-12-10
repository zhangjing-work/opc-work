import os
import unittest
from unittest.mock import patch

from monitor.config import load_config
from monitor.models import Reading
from monitor.rules import evaluate, rule_summary
from monitor.simulator import Simulator


class RuleTests(unittest.TestCase):
    def test_readings_inside_thresholds_do_not_alert(self):
        self.assertEqual(evaluate([
            Reading("temperature", 75.0, "°C"),
            Reading("pressure", 1.0, "bar"),
        ]), [])

    def test_high_temperature_alert_contains_evidence(self):
        alerts = evaluate([Reading("temperature", 82.5, "°C")])
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["title"], "机房温度偏高")
        self.assertIn("82.50", alerts[0]["evidence"])

    def test_low_pressure_alerts(self):
        alerts = evaluate([Reading("pressure", 0.4, "bar")])
        self.assertEqual(alerts[0]["title"], "pressure偏低")

    def test_bad_quality_alerts_without_threshold_evaluation(self):
        alerts = evaluate([Reading("temperature", 75.0, "°C", quality="bad")])
        self.assertIn("通讯中断", alerts[0]["title"])

    def test_summary_uses_evidence_and_is_non_controlling(self):
        readings = [Reading("temperature", 82.5, "°C")]
        summary = rule_summary(readings, evaluate(readings))
        self.assertIn("82.50", summary)
        self.assertIn("实验室流程", summary)
        self.assertIn("不控制设备", summary)

    def test_summary_does_not_claim_normal_when_readings_are_missing(self):
        self.assertIn("无法判断", rule_summary([], []))

    def test_server_offline_values_are_configurable(self):
        readings = [Reading("server_1_online", False, "")]
        thresholds = {"server_1_online": {"offline_values": [False, "offline"]}}
        alerts = evaluate(readings, thresholds)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["title"], "服务器 1离线")

    def test_custom_sensor_thresholds_are_supported(self):
        readings = [Reading("humidity", 80.0, "%")]
        alerts = evaluate(readings, {"humidity": {"high": 75.0}})
        self.assertEqual(len(alerts), 1)
        self.assertIn("80.00", alerts[0]["evidence"])

    def test_generated_simulator_has_server_room_signals(self):
        snapshot = Simulator().read()
        self.assertEqual(len(snapshot.readings), 7)
        self.assertEqual(
            [reading.name for reading in snapshot.readings[-4:]],
            ["server_1_online", "server_2_online", "server_3_online", "server_4_online"],
        )

    def test_simulator_can_raise_temperature_and_server_offline_alerts(self):
        simulator = Simulator()
        simulator.set_fault("high_temperature")
        high_temperature = simulator.read()
        self.assertIn(
            "机房温度偏高",
            [alert["title"] for alert in evaluate(high_temperature.readings)],
        )

        simulator.set_fault("server_2_offline")
        server_offline = simulator.read()
        self.assertIn(
            "服务器 2离线",
            [alert["title"] for alert in evaluate(
                server_offline.readings,
                {"server_2_online": {"offline_values": [False]}},
            )],
        )

    def test_simulator_can_raise_ups_low_voltage_alert(self):
        simulator = Simulator()
        simulator.set_fault("ups_low")
        snapshot = simulator.read()
        self.assertIn(
            "UPS 电压偏低",
            [alert["title"] for alert in evaluate(
                snapshot.readings,
                {"ups_voltage": {"low": 210, "high": 240, "unit": "V"}},
            )],
        )

    def test_simulator_rejects_unknown_faults(self):
        with self.assertRaisesRegex(ValueError, "未知仿真故障类型"):
            Simulator().set_fault("arbitrary")

    def test_opcua_mode_requires_real_node_ids_from_config(self):
        with patch.dict(os.environ, {"MONITOR_MODE": "opcua", "OPC_NODES_JSON": ""}):
            with self.assertRaisesRegex(ValueError, "NodeId"):
                load_config()


if __name__ == "__main__":
    unittest.main()
