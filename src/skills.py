"""六大赛道内置 Skills 与模拟数据源。

金融机构常见六条业务线：银行 / 证券 / 保险 / 基金 / 期货 / 信托。
这里每条线放 2 个真实可算的 skill，handler 只做确定性计算，
数据全部来自 UnifiedDataLayer，离线可运行。
"""

from __future__ import annotations

from typing import Any

from .data_layer import UnifiedDataLayer
from .registry import Skill, SkillRegistry


def build_demo_data_layer() -> UnifiedDataLayer:
    """构造三个模拟数据源，字段名刻意不同，用来演示统一数据层的屏蔽能力。"""
    dl = UnifiedDataLayer()
    dl.register_source(
        "wind_mock",
        {
            "000001.SZ": {"pe_ratio": 12.4, "市盈率": 12.4, "close": 10.85, "ROE": 0.16},
            "600519.SH": {"pe_ratio": 24.8, "市盈率": 24.8, "close": 1520.0, "ROE": 0.34},
            "FUND001": {"nav": 1.2153, "净值日期": "2025-03-31"},
            "IF2506": {"price": 3550.0, "multiplier": 300},
        },
        tracks=["证券", "基金", "期货"],
    )
    dl.register_source(
        "eastmoney_mock",
        {
            "FUND001": {
                "单位净值": 1.2153,
                "nav_series": [1.02, 1.05, 1.08, 1.06, 1.12, 1.18, 1.2153],
                "benchmark_series": [1.0, 1.02, 1.04, 1.03, 1.06, 1.09, 1.11],
                "fund_weights": {"科技": 0.35, "消费": 0.30, "金融": 0.20, "其他": 0.15},
                "bench_weights": {"科技": 0.25, "消费": 0.30, "金融": 0.30, "其他": 0.15},
                "sector_returns": {"科技": 0.18, "消费": 0.06, "金融": 0.03, "其他": 0.02},
                "fund_name": "成长精选混合",
            },
            "000001.SZ": {"市盈率TTM": 12.6, "turnover": 3.2},
        },
        tracks=["基金", "证券"],
    )
    dl.register_source(
        "internal_mock",
        {
            "000001.SZ": {"deposit_rate_1y": 1.45, "credit_score": 720, "debt_ratio": 0.35, "income": 280000},
            "BANK001": {"一年定存利率": 1.85},
            "INS001": {"premium_base": 1200, "claim_ratio": 0.62},
            "IF2506": {"spot": 3540.0, "保证金率": 0.12},
            "TRUST001": {"expected_yield": 0.068, "risk_grade": "R3"},
        },
        tracks=["银行", "保险", "期货", "信托"],
    )
    dl.set_priority("银行", ["internal_mock", "wind_mock", "eastmoney_mock"])
    dl.set_priority("证券", ["wind_mock", "eastmoney_mock", "internal_mock"])
    dl.set_priority("保险", ["internal_mock", "eastmoney_mock", "wind_mock"])
    dl.set_priority("基金", ["eastmoney_mock", "wind_mock", "internal_mock"])
    dl.set_priority("期货", ["wind_mock", "internal_mock", "eastmoney_mock"])
    dl.set_priority("信托", ["internal_mock", "eastmoney_mock", "wind_mock"])
    return dl


# ------------------------------- 银行 -------------------------------
def bank_deposit_rate(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    rate, src = dl.fetch("银行", params["symbol"], "deposit_rate_1y")
    return {
        "summary": f"{params['symbol']} 一年期定存挂牌利率 {rate}%",
        "rate_pct": rate,
        "source": src,
    }


def bank_credit_screen(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    score, src = dl.fetch("银行", params["symbol"], "credit_score")
    debt, _ = dl.fetch("银行", params["symbol"], "debt_ratio")
    income, _ = dl.fetch("银行", params["symbol"], "income")
    conclusion = "建议通过" if score >= 700 and debt < 0.5 and income > 200000 else "人工复核"
    return {
        "summary": f"{params['symbol']} 信贷初筛: {conclusion}",
        "credit_score": score,
        "debt_ratio": debt,
        "income": income,
        "conclusion": conclusion,
        "source": src,
    }


# ------------------------------- 证券 -------------------------------
def stock_valuation(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    pe, src = dl.fetch("证券", params["symbol"], "pe_ratio")
    level = "低估" if pe < 15 else "合理" if pe < 25 else "偏高"
    return {
        "summary": f"{params['symbol']} 市盈率 {pe}，估值{level}",
        "pe_ratio": pe,
        "valuation": level,
        "source": src,
    }


def broker_turnover(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    turnover, src = dl.fetch("证券", params["symbol"], "turnover")
    return {
        "summary": f"{params['symbol']} 换手率 {turnover}%",
        "turnover_pct": turnover,
        "source": src,
    }


# ------------------------------- 保险 -------------------------------
def insurance_premium(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    base, src = dl.fetch("保险", "INS001", "premium_base")
    age_factor = 1.0 + max(0, params["age"] - 30) * 0.03
    premium = round(base * age_factor * params["coverage"] / 100000, 2)
    return {
        "summary": f"{params['age']}岁投保 {params['coverage']:.0f} 元保额，年保费约 {premium} 元",
        "annual_premium": premium,
        "age_factor": round(age_factor, 3),
        "source": src,
    }


def insurance_claim_ratio(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    ratio, src = dl.fetch("保险", params["symbol"], "claim_ratio")
    warning = "偏高需关注" if ratio > 0.6 else "正常"
    return {
        "summary": f"{params['symbol']} 赔付率 {ratio:.1%}，{warning}",
        "claim_ratio": ratio,
        "warning": warning,
        "source": src,
    }


# ------------------------------- 基金 -------------------------------
def fund_nav_query(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    nav, src = dl.fetch("基金", params["symbol"], "nav")
    return {"summary": f"{params['symbol']} 最新单位净值 {nav}", "nav": nav, "source": src}


def fund_nav_attribution(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    """简化 Brinson 归因：配置效应 + 选择效应 + 交互项 = 主动收益。"""
    nav, _ = dl.fetch("基金", params["symbol"], "nav_series")
    bench, _ = dl.fetch("基金", params["symbol"], "benchmark_series")
    fund_ret = nav[-1] / nav[0] - 1
    bench_ret = bench[-1] / bench[0] - 1
    active = fund_ret - bench_ret
    fw, _ = dl.fetch("基金", params["symbol"], "fund_weights")
    bw, _ = dl.fetch("基金", params["symbol"], "bench_weights")
    sr, _ = dl.fetch("基金", params["symbol"], "sector_returns")
    allocation = sum((fw[s] - bw[s]) * sr[s] for s in sr)
    selection = sum(fw[s] * (sr[s] - bench_ret) for s in sr)
    interaction = active - allocation - selection
    return {
        "summary": (
            f"{params['symbol']} {params['period']} 主动收益 {active:.2%} "
            f"= 配置 {allocation:.2%} + 选择 {selection:.2%} + 交互 {interaction:.2%}"
        ),
        "fund_return": round(fund_ret, 4),
        "benchmark_return": round(bench_ret, 4),
        "active_return": round(active, 4),
        "allocation_effect": round(allocation, 4),
        "selection_effect": round(selection, 4),
        "interaction_effect": round(interaction, 4),
    }


# ------------------------------- 期货 -------------------------------
def futures_margin(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    price, src = dl.fetch("期货", params["symbol"], "price")
    mult, _ = dl.fetch("期货", params["symbol"], "multiplier")
    rate, _ = dl.fetch("期货", params["symbol"], "margin_rate")
    margin = round(price * mult * params["contracts"] * rate, 2)
    return {
        "summary": f"{params['symbol']} {params['contracts']}手保证金 {margin:.2f} 元",
        "margin": margin,
        "contract_value": price * mult * params["contracts"],
        "margin_rate": rate,
        "source": src,
    }


def futures_basis(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    price, src = dl.fetch("期货", params["symbol"], "price")
    spot, _ = dl.fetch("期货", params["symbol"], "spot")
    basis = price - spot
    return {
        "summary": f"{params['symbol']} 基差 {basis:.1f}（{basis / spot:.2%}）",
        "basis": basis,
        "basis_pct": round(basis / spot, 4),
        "source": src,
    }


# ------------------------------- 信托 -------------------------------
def trust_yield(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    rate, src = dl.fetch("信托", params["symbol"], "expected_yield")
    interest = round(params["principal"] * rate * params["years"], 2)
    return {
        "summary": f"{params['symbol']} 投入 {params['principal']:.0f} 元、{params['years']}年预期收益 {interest:.2f} 元",
        "interest": interest,
        "expected_yield": rate,
        "source": src,
    }


def trust_risk_grade(params: dict[str, Any], dl: UnifiedDataLayer) -> dict[str, Any]:
    grade, src = dl.fetch("信托", params["symbol"], "risk_grade")
    return {
        "summary": f"{params['symbol']} 风险等级 {grade}",
        "risk_grade": grade,
        "source": src,
    }


def build_default_registry(dl: UnifiedDataLayer) -> SkillRegistry:
    """注册六大赛道共 12 个 Skill。"""
    reg = SkillRegistry()
    specs: list[tuple[str, str, str, list[str], dict[str, dict[str, Any]], Any]] = [
        ("bank_deposit_rate", "银行", "查询一年期定存挂牌利率", ["存款利率", "定存", "银行利率", "银行"],
         {"symbol": {"type": "str", "required": True, "help": "机构代码"}}, bank_deposit_rate),
        ("bank_credit_screen", "银行", "个人信贷资质初筛", ["信贷初筛", "贷款资质", "信用风险", "银行"],
         {"symbol": {"type": "str", "required": True, "help": "客户编号"}}, bank_credit_screen),
        ("stock_valuation", "证券", "计算市盈率并判断估值水平", ["市盈率", "估值", "股票估值", "证券"],
         {"symbol": {"type": "str", "required": True, "help": "股票代码"}}, stock_valuation),
        ("broker_turnover", "证券", "查询个股换手率", ["换手率", "券商", "股票活跃度", "证券"],
         {"symbol": {"type": "str", "required": True, "help": "股票代码"}}, broker_turnover),
        ("insurance_premium", "保险", "按年龄与保额估算年保费", ["保费测算", "投保报价", "保费", "保险"],
         {"age": {"type": "int", "required": True, "min": 18, "max": 70, "help": "投保年龄"},
          "coverage": {"type": "float", "required": True, "min": 10000, "help": "保额（元）"}}, insurance_premium),
        ("insurance_claim_ratio", "保险", "查询险种赔付率并预警", ["赔付率", "理赔", "保险"],
         {"symbol": {"type": "str", "required": True, "help": "险种代码"}}, insurance_claim_ratio),
        ("fund_nav_query", "基金", "查询基金最新单位净值", ["基金净值查询", "查净值", "最新净值", "基金", "净值"],
         {"symbol": {"type": "str", "required": True, "help": "基金代码"}}, fund_nav_query),
        ("fund_nav_attribution", "基金", "基金净值归因：配置/选择/交互效应分解",
         ["基金净值归因", "净值归因", "业绩归因", "基金归因", "基金", "净值", "归因"],
         {"symbol": {"type": "str", "required": True, "help": "基金代码"},
          "period": {"type": "str", "required": False, "default": "近1年",
                     "choices": ["近1月", "近半年", "近1年"], "help": "归因区间"}}, fund_nav_attribution),
        ("futures_margin", "期货", "计算期货合约保证金", ["保证金", "期货保证金", "期货"],
         {"symbol": {"type": "str", "required": True, "help": "合约代码"},
          "contracts": {"type": "int", "required": False, "default": 1, "min": 1, "max": 100, "help": "手数"}}, futures_margin),
        ("futures_basis", "期货", "计算期货基差与基差率", ["基差", "期现价差", "期货"],
         {"symbol": {"type": "str", "required": True, "help": "合约代码"}}, futures_basis),
        ("trust_yield", "信托", "估算信托产品预期收益", ["预期收益", "信托收益", "信托"],
         {"symbol": {"type": "str", "required": True, "help": "产品代码"},
          "principal": {"type": "float", "required": False, "default": 1000000.0, "min": 0, "help": "本金（元）"},
          "years": {"type": "int", "required": False, "default": 1, "min": 1, "max": 10, "help": "期限（年）"}}, trust_yield),
        ("trust_risk_grade", "信托", "查询信托产品风险等级", ["风险等级", "信托风险", "信托"],
         {"symbol": {"type": "str", "required": True, "help": "产品代码"}}, trust_risk_grade),
    ]
    for name, track, desc, keywords, schema, handler in specs:
        reg.register(Skill(name, track, desc, keywords, schema, handler))
    return reg
