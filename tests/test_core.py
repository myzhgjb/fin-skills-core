"""fin-skills-core 单元测试：注册、数据层、路由、校验、流水线、审计。

运行：python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit import AuditLog  # noqa: E402
from src.cli import build_stack  # noqa: E402
from src.data_layer import UnifiedDataLayer  # noqa: E402
from src.pipeline import ExecutionPipeline  # noqa: E402
from src.registry import Skill, SkillRegistry  # noqa: E402
from src.router import TaskRouter  # noqa: E402
from src.skills import build_demo_data_layer, build_default_registry  # noqa: E402


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.reg = build_default_registry(build_demo_data_layer())

    def test_six_tracks_twelve_skills(self):
        self.assertEqual(len(self.reg), 12)
        self.assertEqual(len(self.reg.tracks()), 6)
        self.assertEqual(len(self.reg.list_skills("基金")), 2)

    def test_duplicate_and_missing(self):
        skill = self.reg.get("fund_nav_attribution")
        with self.assertRaises(ValueError):
            self.reg.register(skill)
        with self.assertRaises(KeyError):
            self.reg.get("not_exist")
        self.reg.unregister("fund_nav_attribution")
        self.assertEqual(len(self.reg), 11)

    def test_skill_describe(self):
        desc = self.reg.get("insurance_premium").describe()
        self.assertIn("insurance_premium[保险]", desc)
        self.assertIn("age*", desc)


class TestDataLayer(unittest.TestCase):
    def setUp(self):
        self.dl = build_demo_data_layer()

    def test_alias_and_priority(self):
        value, src = self.dl.fetch("基金", "FUND001", "nav")
        self.assertAlmostEqual(value, 1.2153)
        self.assertEqual(src, "eastmoney_mock")
        pe, src2 = self.dl.fetch("证券", "000001.SZ", "pe_ratio")
        self.assertEqual((pe, src2), (12.4, "wind_mock"))

    def test_explicit_source(self):
        value, src = self.dl.fetch("证券", "000001.SZ", "pe_ratio", source="eastmoney_mock")
        self.assertEqual((value, src), (12.6, "eastmoney_mock"))

    def test_query_merge(self):
        record = self.dl.query("基金", "FUND001")
        self.assertIn("nav_series", record)
        self.assertIn("benchmark_series", record)
        self.assertIn("单位净值", record)

    def test_missing_field(self):
        with self.assertRaises(KeyError):
            self.dl.fetch("基金", "NOPE", "nav")

    def test_register_duplicate_source(self):
        dl = UnifiedDataLayer()
        dl.register_source("a", {"X": {"v": 1}})
        with self.assertRaises(ValueError):
            dl.register_source("a", {})


class TestRouter(unittest.TestCase):
    def setUp(self):
        self.reg = build_default_registry(build_demo_data_layer())
        self.router = TaskRouter(self.reg)

    def test_route_fund_attribution(self):
        match = self.router.route("帮我做基金净值归因")
        self.assertEqual(match.skill.name, "fund_nav_attribution")
        self.assertEqual(match.skill.track, "基金")
        self.assertIn("净值归因", match.matched)
        self.assertGreater(match.confidence, 0.5)

    def test_route_other_tracks(self):
        self.assertEqual(self.router.route("查一下股票市盈率").skill.track, "证券")
        self.assertEqual(self.router.route("算算期货保证金").skill.track, "期货")
        self.assertEqual(self.router.route("测算一下保费").skill.track, "保险")

    def test_no_match(self):
        with self.assertRaises(LookupError):
            self.router.route("今天天气怎么样")

    def test_rank_multiple(self):
        ranked = self.router.rank("帮我做基金净值归因")
        self.assertGreaterEqual(len(ranked), 2)
        self.assertGreaterEqual(ranked[0].score, ranked[1].score)


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.reg, self.dl, self.pipeline, _ = build_stack()

    def test_validate_required(self):
        schema = self.reg.get("fund_nav_attribution").schema
        with self.assertRaises(ValueError):
            self.pipeline.validate({}, schema)

    def test_validate_type_range_choices(self):
        schema = self.reg.get("insurance_premium").schema
        with self.assertRaises(ValueError):
            self.pipeline.validate({"age": "35", "coverage": 100000}, schema)
        with self.assertRaises(ValueError):
            self.pipeline.validate({"age": 15, "coverage": 100000}, schema)
        with self.assertRaises(ValueError):
            self.pipeline.validate({"age": 30, "coverage": 100}, schema)  # 保额低于下限
        self.assertEqual(self.pipeline.validate({"age": 30, "coverage": 500000}, schema)["age"], 30)

    def test_defaults(self):
        result = self.pipeline.execute("futures_margin", {"symbol": "IF2506"})
        self.assertEqual(result.params["contracts"], 1)
        self.assertTrue(result.ok)
        self.assertGreater(result.output["data"]["margin"], 0)

    def test_execute_success(self):
        result = self.pipeline.execute(
            "fund_nav_attribution", {"symbol": "FUND001", "period": "近1年"}, caller="tester"
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.track, "基金")
        self.assertIn("active_return", result.output["data"])
        self.assertAlmostEqual(result.output["data"]["allocation_effect"]
                               + result.output["data"]["selection_effect"]
                               + result.output["data"]["interaction_effect"],
                               result.output["data"]["active_return"], places=3)

    def test_handler_error_captured(self):
        result = self.pipeline.execute("fund_nav_attribution", {"symbol": "UNKNOWN"})
        self.assertFalse(result.ok)
        self.assertIn("数据源中没有", result.error)
        self.assertEqual(result.output["status"], "error")


class TestAudit(unittest.TestCase):
    def test_summary_and_recent(self):
        _, _, pipeline, audit = build_stack()
        for i in range(3):
            pipeline.execute("fund_nav_query", {"symbol": "FUND001"}, caller=f"u{i}")
        summary = audit.summary()
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["success"], 3)
        self.assertEqual(summary["by_track"], {"基金": 3})
        self.assertEqual(len(audit.recent(2)), 2)
        self.assertIn("params", audit.entries[0].to_dict())

    def test_jsonl_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit" / "audit.jsonl"
            _, _, pipeline, audit = build_stack(path)
            pipeline.execute("stock_valuation", {"symbol": "000001.SZ"}, caller="file-test")
            self.assertTrue(path.exists())
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 1)
            reloaded = AuditLog(path)
            self.assertEqual(len(reloaded.entries), 0)  # 仅落盘，不自动回填内存


if __name__ == "__main__":
    unittest.main()
