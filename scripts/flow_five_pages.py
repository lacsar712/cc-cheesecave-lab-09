#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五页窖位链路 HTTP 验收脚本（cheesecave-09）。

按任务书规定顺序走通五个页面的真实 HTTP 写口与联读：
  1. 上架入窖 /racks：建架 → 首绑 ZONE-A → 甲路径同事务改温 A→B
     （含同区/未知区同码拒写契约、列表/详情/审计附页/队列同码联查）；
  2. 翻转巡检 /flips：双挂门闩放行后写“可巡”绿巡检，列表读温区徽；
  3. 成熟终点 /ripenings：成熟判定写入并可在列表读到；
  4. 盐渍槽 /brines：盐渍记录写入；
  5. 木箱签发 /crates：以 ripen_no 串联出窖封箱签发。

另在第二架上走通乙路径 HTTP 全流程：zone-intent（凭证待升正、正式零增）
→ zone-vouchers 列表 → promote 升正（旧绑归档+解绑审计带 voucher_no）
→ flips 改读新温集合可巡 → 重复升正同码拒绝；并验证 observer 只读 403、
五个 HTML 页面与 gate board/snapshot/policy 可达。

用法：
    python3 scripts/flow_five_pages.py [--base-url http://127.0.0.1:14100]
                                     [--user dispatcher] [--password cheesecave]
环境变量 BASE_URL / CC_USER / CC_PASSWORD 亦可。退出码 0 全过，1 有失败。
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def http_request(method: str, url: str, token: str | None = None,
                 body: dict | None = None, timeout: int = 30, raw: bool = False):
    data = None
    if body is not None:
        data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=utf-8")
    if token:
        req.add_header("X-Cheesecave-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
            if raw:
                return resp.status, text
            return resp.status, json.loads(text) if text else {}
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", errors="replace")
        if raw:
            return e.code, text
        try:
            return e.code, json.loads(text) if text else {}
        except json.JSONDecodeError:
            return e.code, {"error": text}
    except Exception as e:
        return -1, {"error": f"{type(e).__name__}: {e}"}


class Reporter:
    def __init__(self):
        self.passes = 0
        self.failures: list[str] = []

    def check(self, cond: bool, label: str, detail: str = "") -> bool:
        if cond:
            self.passes += 1
            print(f"  [PASS] {label}")
        else:
            self.failures.append(f"{label} :: {detail}")
            print(f"  [FAIL] {label} :: {detail}")
        return cond

    def step(self, name: str):
        print(f"\n--- {name} ---")


def jget(base, token, path):
    return http_request("GET", f"{base}{path}", token)


def jpost(base, token, path, body):
    return http_request("POST", f"{base}{path}", token, body)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.environ.get("BASE_URL", "http://127.0.0.1:14100"))
    ap.add_argument("--user", default=os.environ.get("CC_USER", "dispatcher"))
    ap.add_argument("--password", default=os.environ.get("CC_PASSWORD", "cheesecave"))
    args = ap.parse_args()
    base = args.base_url.rstrip("/")
    rep = Reporter()

    print(f"五页链路验收 · 目标 {base} · 账号 {args.user}")

    st, body = jpost(base, None, "/api/login", {"username": args.user, "password": args.password})
    rep.check(st == 200 and body.get("token"), "dispatcher 登录", f"{st} {body}")
    token = body.get("token")

    st, ob = jpost(base, None, "/api/login", {"username": "observer", "password": "cheesecave"})
    obs_token = ob.get("token") if st == 200 else None
    rep.check(bool(obs_token), "observer 登录（只读对照）", f"{st} {ob}")

    ts = time.strftime("%m%d%H%M%S") + f"-{random.randint(1000, 9999)}"
    rack = f"FLOW-RACK-{ts}"
    rack_b = f"FLOW-RACKB-{ts}"
    ripen_no = f"FLOW-RIPEN-{ts}"
    brine_no = f"FLOW-BRINE-{ts}"
    press_no = f"FLOW-PRESS-{ts}"
    crate_no = f"FLOW-CRATE-{ts}"
    box_code = f"BOX-FLOW-{ts}"

    # ============ 1) 上架入窖 + 温区甲路径 ============
    rep.step("1/5 上架入窖：建架 → 首绑 A → 甲路径 A→B 同事务双写")
    st, b = jpost(base, token, "/api/racks", {
        "rack_no": rack, "brine_no": f"BRIN-PRE-{ts}", "shelf": f"SHELF-{ts}",
        "status": "正式", "note": "五页链路脚本",
    })
    rep.check(st == 200 and b.get("item", {}).get("rack_no") == rack, "建架成功", f"{st} {b}")

    st, b = jpost(base, token, "/api/racks/zone-bind", {"rack_no": rack, "zone_code": "ZONE-A"})
    rep.check(st == 200 and b.get("ok") is True and b.get("zone_code") == "ZONE-A",
              "首绑 ZONE-A", f"{st} {b}")

    st, b = jpost(base, token, "/api/racks/zone-change", {"rack_no": rack, "zone_code": "ZONE-A"})
    rep.check(st == 400 and b.get("code") == "ZONE_SAME_ZONE" and b.get("reject_code") == "ZONE_SAME_ZONE",
              "同区改温同码拒写 ZONE_SAME_ZONE", f"{st} {b}")

    st, b = jpost(base, token, "/api/racks/zone-change", {"rack_no": rack, "zone_code": "ZONE-X"})
    rep.check(st == 400 and b.get("code") == "ZONE_ZONE_UNKNOWN", "未知温区同码拒写 ZONE_ZONE_UNKNOWN", f"{st} {b}")

    st, b = jpost(base, token, "/api/racks/zone-change",
                  {"rack_no": rack, "zone_code": "ZONE-B", "note": "五页链路甲路径"})
    rep.check(st == 200 and b.get("ok") is True and b.get("code") is None
              and b.get("old_zone_code") == "ZONE-A" and b.get("new_zone_code") == "ZONE-B"
              and bool(b.get("unbind_audit_id")),
              "甲路径 A→B 成功且落旧区解绑审计", f"{st} {b}")
    change_no = b.get("change_no")

    st, b = jget(base, token, "/api/racks")
    row = next((r for r in b.get("items", []) if r.get("rack_no") == rack), None)
    rep.check(row is not None and row.get("zone_green") is True
              and row.get("zone_codes") == ["ZONE-B"] and row.get("zone_state") == "ok",
              "列表行停双挂：绿且读新温集合 [ZONE-B]", f"row={row}")

    st, b = jget(base, token, f"/api/racks/zone-view?rack_no={urllib.parse.quote(rack)}")
    rep.check(st == 200 and b["report"]["health"] == "ok" and b["report"]["zone_codes"] == ["ZONE-B"],
              "详情联查健康且当前温区 B", f"{st} {b.get('report', {}).get('health')}")
    audits = b["report"].get("unbind_audits", [])
    rep.check(len(audits) == 1 and audits[0].get("change_no") == change_no
              and audits[0].get("old_zone_code") == "ZONE-A"
              and audits[0].get("new_zone_code") == "ZONE-B",
              "详情可见与 change_no 键链匹配的解绑审计", f"audits={audits}")

    st, b = jget(base, token, "/api/gate/zone-audit")
    e = next((x for x in b.get("racks", []) if x.get("rack_no") == rack), None)
    rep.check(st == 200 and e is not None and e.get("health") == "ok", "审计附页 /api/gate/zone-audit 同判 ok", f"{st}")

    st, b = jget(base, token, "/api/gate/triage")
    hit = [i for i in b.get("items", []) if i.get("ref") == rack and i.get("code") == "ZONE_UNBIND_AUDIT_MISSING"]
    rep.check(st == 200 and not hit, "队列对健康架无缺解绑同码项", f"hit={hit}")

    # observer 不得写
    if obs_token:
        st, b = jpost(base, obs_token, "/api/racks/zone-change",
                      {"rack_no": rack, "zone_code": "ZONE-C"})
        rep.check(st == 403, "observer 改温 403", f"{st} {b}")
        st, _ = jget(base, obs_token, "/api/racks")
        rep.check(st == 200, "observer 可读列表 200", f"status={st}")

    # ============ 2) 翻转巡检 ============
    rep.step("2/5 翻转巡检：温区绿后写“可巡”，列表读温区徽")
    st, b = jpost(base, token, "/api/flips", {
        "flip_no": f"FLOW-FLIP-{ts}", "rack_no": rack, "flip_n": 1,
        "status": "可巡", "note": "五页链路翻面巡检",
    })
    rep.check(st == 200 and b.get("item", {}).get("zone_readiness", {}).get("green") is True
              and b["item"]["zone_readiness"].get("zone_codes") == ["ZONE-B"],
              "可巡巡检写入且 zone_readiness 绿/B", f"{st} {b}")

    st, b = jget(base, token, "/api/flips")
    frow = next((r for r in b.get("items", []) if r.get("flip_no") == f"FLOW-FLIP-{ts}"), None)
    rep.check(frow is not None and frow.get("zone_green") is True and frow.get("zone_code") in (None, "ZONE-B"),
              "翻转列表行温区徽为绿", f"frow={frow}")

    st, b = jpost(base, token, "/api/flips", {
        "flip_no": f"FLOW-FLIP2-{ts}", "rack_no": rack, "flip_n": 2, "status": "未齐",
    })
    flip_id = b.get("item", {}).get("id")
    st, b = jpost(base, token, f"/api/flips/{flip_id}/status", {"status": "正式"})
    rep.check(st == 200 and b.get("item", {}).get("status") == "正式"
              and b["item"].get("zone_readiness", {}).get("green") is True,
              "未齐巡检升级正式（绿门闩通过）", f"{st} {b}")

    # ============ 3) 成熟终点 ============
    rep.step("3/5 成熟终点：成熟判定写入")
    st, b = jpost(base, token, "/api/ripenings", {
        "ripen_no": ripen_no, "rack_no": rack, "days": 21.5,
        "status": "正式", "note": "成熟终点判定（五页链路）",
    })
    rep.check(st == 200 and b.get("item", {}).get("ripen_no") == ripen_no, "成熟判定记录写入", f"{st} {b}")
    st, b = jget(base, token, "/api/ripenings")
    rep.check(any(r.get("ripen_no") == ripen_no for r in b.get("items", [])), "成熟列表可查到该判定", f"{st}")

    # ============ 4) 盐渍槽 ============
    rep.step("4/5 盐渍槽：盐渍记录写入")
    st, b = jpost(base, token, "/api/brines", {
        "brine_no": brine_no, "press_no": press_no, "salt_pct": 18.5,
        "status": "正式", "note": "五页链路盐渍",
    })
    rep.check(st == 200 and b.get("item", {}).get("brine_no") == brine_no, "盐渍记录写入", f"{st} {b}")
    st, b = jget(base, token, "/api/brines")
    rep.check(any(r.get("brine_no") == brine_no for r in b.get("items", [])), "盐渍列表可查到", f"{st}")

    # ============ 5) 木箱签发 ============
    rep.step("5/5 出窖封箱：木箱签发（串联 ripen_no）")
    st, b = jpost(base, token, "/api/crates", {
        "crate_no": crate_no, "ripen_no": ripen_no, "box_code": box_code,
        "status": "已签发", "note": "五页链路木箱签发",
    })
    rep.check(st == 200 and b.get("item", {}).get("crate_no") == crate_no
              and b["item"].get("ripen_no") == ripen_no,
              "木箱签发写入并关联成熟单号", f"{st} {b}")
    st, b = jget(base, token, "/api/crates")
    rep.check(any(r.get("crate_no") == crate_no and r.get("box_code") == box_code
                  for r in b.get("items", [])), "木箱列表可查到签发记录", f"{st}")

    # ============ 乙路径 HTTP 全流程（第二架） ============
    rep.step("附：乙路径 HTTP 意图 → 凭证 → 升正 → 翻面改读新温")
    st, b = jpost(base, token, "/api/racks", {
        "rack_no": rack_b, "brine_no": f"BRIN-{ts}B", "shelf": f"SHELF-{ts}B",
        "status": "正式",
    })
    rep.check(st == 200, f"建第二架 {rack_b}", f"{st} {b}")
    st, b = jpost(base, token, "/api/racks/zone-bind", {"rack_no": rack_b, "zone_code": "ZONE-A"})
    rep.check(st == 200, "第二架首绑 A", f"{st} {b}")

    st, b = jpost(base, token, "/api/racks/zone-intent",
                  {"rack_no": rack_b, "zone_code": "ZONE-C", "note": "乙路径链路"})
    rep.check(st == 200 and b.get("ok") is True and b.get("path") == "beta"
              and str(b.get("voucher", {}).get("voucher_no", "")).startswith("VCH-")
              and b["voucher"].get("status") == "待升正"
              and b["voucher"].get("old_zone_code") == "ZONE-A"
              and b["voucher"].get("new_zone_code") == "ZONE-C",
              "乙意图入审计账册并物化待升正凭证", f"{st} {b}")
    vno = b.get("voucher", {}).get("voucher_no")

    st, b = jget(base, token, "/api/racks/zone-vouchers?status=" + urllib.parse.quote("待升正"))
    rep.check(st == 200 and any(v.get("voucher_no") == vno for v in b.get("items", [])),
              "待升正凭证列表含该凭证", f"{st}")

    st, b = jget(base, token, "/api/racks")
    rb = next((r for r in b.get("items", []) if r.get("rack_no") == rack_b), None)
    rep.check(rb is not None and rb.get("zone_green") is True and rb.get("zone_codes") == ["ZONE-A"],
              "升正前正式零增：仍读旧温集合 A", f"rb={rb}")

    st, b = jpost(base, token, f"/api/racks/zone-vouchers/{urllib.parse.quote(vno)}/promote", {})
    rep.check(st == 200 and b.get("ok") is True and b.get("change_no")
              and b.get("new_zone_code") == "ZONE-C",
              "凭证升正成功（复用同事务双写）", f"{st} {b}")
    prom_change = b.get("change_no")

    st, b = jget(base, token, f"/api/racks/zone-view?rack_no={urllib.parse.quote(rack_b)}")
    rep.check(st == 200 and b["report"]["zone_codes"] == ["ZONE-C"], "升正后改读新温集合 C", f"{st}")
    arch = b["report"].get("archived_zones", [])
    auds = b["report"].get("unbind_audits", [])
    rep.check(any(a.get("zone_code") == "ZONE-A" for a in arch)
              and len(auds) == 1 and auds[0].get("voucher_no") == vno
              and auds[0].get("change_no") == prom_change,
              "旧温绑进只读归档且解绑审计带 voucher_no/change_no 键链", f"arch={arch} auds={auds}")

    st, b = jpost(base, token, "/api/flips", {
        "flip_no": f"FLOW-FLIPB-{ts}", "rack_no": rack_b, "flip_n": 3, "status": "可巡",
    })
    rep.check(st == 200 and b.get("item", {}).get("zone_readiness", {}).get("zone_codes") == ["ZONE-C"],
              "升正后翻面巡检读新温 C 可巡绿", f"{st} {b}")

    st, b = jpost(base, token, f"/api/racks/zone-vouchers/{urllib.parse.quote(vno)}/promote", {})
    rep.check(st == 400 and b.get("code") == "ZONE_VOUCHER_PROMOTED", "重复升正同码拒绝", f"{st} {b}")

    # ============ 平台面冒烟 ============
    rep.step("平台面冒烟：gate board/snapshot/policy 与五个页面")
    for path in ("/api/gate/board", "/api/gate/snapshot", "/api/gate/triage", "/api/policy",
                 "/api/racks/zone-catalog", "/api/racks/zone-audit"):
        st, b = jget(base, token, path)
        rep.check(st == 200, f"GET {path} → 200", f"status={st}")
    st, b = jget(base, token, "/api/gate/snapshot")
    rep.check("zone_audit" in b and "readiness" in b, "snapshot 含 zone_audit 与 readiness.checks", f"keys={list(b.keys())}")

    for page, marker in (("/racks.html", "zone-form"), ("/flips.html", "data-table"),
                         ("/ripenings.html", "data-table"), ("/brines.html", "action-form"),
                         ("/crates.html", "action-form"), ("/milks.html", "action-form"),
                         ("/curds.html", "action-form"), ("/presses.html", "action-form"),
                         ("/login.html", "login")):
        st, text = http_request("GET", f"{base}{page}", token, raw=True)
        rep.check(st == 200 and marker in text, f"页面 {page} 可达且含 {marker}", f"status={st}")
    for asset in ("/static/js/common.js", "/static/js/pages/racks.js", "/static/css/cheesecave.css"):
        st, _ = http_request("GET", f"{base}{asset}", token, raw=True)
        rep.check(st == 200, f"静态资源 {asset} → 200", f"status={st}")

    print("\n----------------------------------------")
    print(f"五页链路：通过 {rep.passes} 项，失败 {len(rep.failures)} 项")
    if rep.failures:
        for f in rep.failures:
            print("  -", f)
        return 1
    print("五页窖位链路全部通过：上架改温双写 → 翻面可巡 → 成熟判定 → 盐渍 → 木箱签发，乙路径与同码契约齐备。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
