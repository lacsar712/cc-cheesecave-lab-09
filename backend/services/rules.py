# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 行业规则册（功能题切口预留）。"""
from __future__ import annotations
from typing import Any

CHAIN = '鲜奶收罐 → 凝乳切割 → 压榨成型 → 盐渍 → 上架入窖 → 翻转巡检 → 成熟终点 → 出窖封箱'
FORBID = '扣留匣/铅封/放行证/F0/渥堆/轧染'
PRODUCT = 'cc-cheesecave-lab'

def rule_milks_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """鲜奶收罐入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '草稿')
    return {
        "step": 1,
        "slug": 'milks',
        "title": '鲜奶收罐',
        "table": 'milk_tank',
        "status": status,
        "default_status": '草稿',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_milks_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """鲜奶收罐阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_milks_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("鲜奶收罐仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("鲜奶收罐失败档禁止签发类写口")
    return out

def rule_curds_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """凝乳切割入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '试凝')
    return {
        "step": 2,
        "slug": 'curds',
        "title": '凝乳切割',
        "table": 'curd_cut',
        "status": status,
        "default_status": '试凝',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_curds_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """凝乳切割阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_curds_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("凝乳切割仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("凝乳切割失败档禁止签发类写口")
    return out

def rule_presses_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """压榨成型入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '待压')
    return {
        "step": 3,
        "slug": 'presses',
        "title": '压榨成型',
        "table": 'press_form',
        "status": status,
        "default_status": '待压',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_presses_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """压榨成型阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_presses_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("压榨成型仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("压榨成型失败档禁止签发类写口")
    return out

def rule_brines_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """盐渍入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '未满')
    return {
        "step": 4,
        "slug": 'brines',
        "title": '盐渍',
        "table": 'brine_bath',
        "status": status,
        "default_status": '未满',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_brines_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """盐渍阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_brines_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("盐渍仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("盐渍失败档禁止签发类写口")
    return out

def rule_racks_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """上架入窖入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '待上架')
    return {
        "step": 5,
        "slug": 'racks',
        "title": '上架入窖',
        "table": 'cave_rack',
        "status": status,
        "default_status": '待上架',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_racks_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """上架入窖阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_racks_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("上架入窖仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("上架入窖失败档禁止签发类写口")
    return out

def rule_flips_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """翻转巡检入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '未齐')
    return {
        "step": 6,
        "slug": 'flips',
        "title": '翻转巡检',
        "table": 'flip_patrol',
        "status": status,
        "default_status": '未齐',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_flips_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """翻转巡检阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_flips_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("翻转巡检仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("翻转巡检失败档禁止签发类写口")
    return out

def rule_ripenings_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """成熟终点入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '未判')
    return {
        "step": 7,
        "slug": 'ripenings',
        "title": '成熟终点',
        "table": 'ripen_judge',
        "status": status,
        "default_status": '未判',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_ripenings_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """成熟终点阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_ripenings_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("成熟终点仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("成熟终点失败档禁止签发类写口")
    return out

def rule_crates_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """出窖封箱入口规则：状态与邻工序对照。"""
    row = row or {}
    status = str(row.get("status") or '草稿')
    return {
        "step": 8,
        "slug": 'crates',
        "title": '出窖封箱',
        "table": 'crate_seal',
        "status": status,
        "default_status": '草稿',
        "hint": f"{title}当前态={{status}}；主链={{CHAIN}}",
    }

def rule_crates_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """出窖封箱阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_crates_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("出窖封箱仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("出窖封箱失败档禁止签发类写口")
    return out

def all_rule_entries() -> list[dict[str, Any]]:
    return [
        rule_milks_entry(),
        rule_curds_entry(),
        rule_presses_entry(),
        rule_brines_entry(),
        rule_racks_entry(),
        rule_flips_entry(),
        rule_ripenings_entry(),
        rule_crates_entry(),
    ]

def rules_bundle() -> dict[str, Any]:
    return {
        "product": PRODUCT,
        "chain": CHAIN,
        "forbid": FORBID,
        "entries": all_rule_entries(),
    }

