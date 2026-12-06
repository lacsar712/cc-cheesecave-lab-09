#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""温区并发双请求脚本（cheesecave-09 · 争用路径现场复现/验收）。

对**运行中的**奶酪成熟窖服务发起真实 HTTP 并发请求，验证“双会话同架双改温”
不再出现“双成功 + 双挂 + 解绑审计空”的账实撕裂：

  场景 1（同架同目标 ZONE-B）：两个线程经 Barrier 同时 POST
      /api/racks/zone-change 改同一架到同一温区。
      期望：恰好 1 个 HTTP 200、1 个 HTTP 400；400 拒码属于
      {ZONE_UNBIND_AUDIT_MISSING, ZONE_DOUBLE_BIND, ZONE_SAME_ZONE,
       ZONE_CHANGE_RACE_CONFLICT}；终态仅 1 条 formal active=ZONE-B，
      旧绑 ZONE-A 归档且每条归档 binding_no 都能在 zone_unbind 审计中
      按 binding_no 键链命中；/api/gate/zone-audit 判健康。

  场景 2（同架异目标 ZONE-B / ZONE-C）：写锁串行化后两笔都可成功，
      但迁移链只能是 A→B→C 或 A→C→B 之一，账实链完整、改温计数=2。

用法：
    python3 scripts/zone_concurrency.py [--base-url http://127.0.0.1:14100]
                                        [--user dispatcher] [--password cheesecave]
环境变量：BASE_URL、CC_USER、CC_PASSWORD 可替代参数。

退出码：0 全部断言通过；1 存在失败。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

REJECT_CODES = {
    "ZONE_UNBIND_AUDIT_MISSING",
    "ZONE_DOUBLE_BIND",
    "ZONE_SAME_ZONE",
    "ZONE_CHANGE_RACE_CONFLICT",
}


def http_request(method: str, url: str, token: str | None = None,
                 body: dict | None = None, timeout: int = 30):
    data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=utf-8")
    if token:
        req.add_header("X-Cheesecave-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"error": raw}
        return e.code, parsed
    except Exception as e:  # 连接失败等：交给上层判定
        return -1, {"error": f"{type(e).__name__}: {e}"}


class Reporter:
    def __init__(self):
        self.failures: list[str] = []
        self.passes = 0

    def check(self, cond: bool, label: str, detail: str = "") -> bool:
        if cond:
            self.passes += 1
            print(f"  [PASS] {label}")
        else:
            self.failures.append(f"{label} {detail}")
            print(f"  [FAIL] {label} {detail}")
        return cond

    def section(self, name: str):
        print(f"\n=== {name} ===")


def login(base: str, user: str, pwd: str, rep: Reporter) -> str | None:
    st, body = http_request("POST", f"{base}/api/login",
                            body={"username": user, "password": pwd})
    rep.check(st == 200 and body.get("token"), f"登录 {user}", f"status={st} body={body}")
    return body.get("token")


def create_rack_with_a(base: str, token: str, rack_no: str, rep: Reporter) -> None:
    st, body = http_request("POST", f"{base}/api/racks", token, {
        "rack_no": rack_no,
        "brine_no": f"BRIN-{rack_no}",
        "shelf": f"SHELF-{rack_no}",
        "status": "正式",
        "note": "zone_concurrency.py",
    })
    rep.check(st == 200, f"建架 {rack_no}", f"status={st} body={body}")
    st, body = http_request("POST", f"{base}/api/racks/zone-bind", token, {
        "rack_no": rack_no, "zone_code": "ZONE-A", "note": "并发脚本首绑 A",
    })
    rep.check(st == 200 and body.get("ok") is True, f"首绑 ZONE-A {rack_no}",
              f"status={st} body={body}")


def fetch_view(base: str, token: str, rack_no: str) -> dict:
    st, body = http_request("GET", f"{base}/api/racks/zone-view?rack_no={urllib.parse.quote(rack_no)}", token)
    if st != 200:
        raise RuntimeError(f"zone-view 失败 status={st} body={body}")
    return body


def assert_chain(rep: Reporter, base: str, token: str, rack_no: str,
                 expect_active: str | None = None) -> dict:
    view = fetch_view(base, token, rack_no)
    report = view["report"]
    rep.check(report["health"] == "ok", f"[{rack_no}] 审计联查 health=ok",
              f"health={report.get('health')} code={report.get('code')} summary={report.get('summary')}")
    active = report.get("active_zones") or []
    archived = report.get("archived_zones") or []
    audits = report.get("unbind_audits") or []
    rep.check(len(active) == 1, f"[{rack_no}] 恰好 1 条 active formal", f"active={[b.get('zone_code') for b in active]}")
    audit_bindings = {a.get("binding_no") for a in audits}
    missing = [b.get("binding_no") for b in archived if b.get("binding_no") not in audit_bindings]
    rep.check(not missing and len(audits) == len(archived),
              f"[{rack_no}] 每条归档旧绑都有 binding_no 匹配的 zone_unbind 审计（归档={len(archived)} 审计={len(audits)}）",
              f"missing={missing}")
    if expect_active:
        rep.check(bool(active) and active[0].get("zone_code") == expect_active,
                  f"[{rack_no}] 终态温区={expect_active}", f"active={[b.get('zone_code') for b in active]}")
    st, za = http_request("GET", f"{base}/api/gate/zone-audit?ref={urllib.parse.quote(rack_no)}", token)
    entry = next((e for e in za.get("racks", []) if e.get("rack_no") == rack_no), None)
    rep.check(st == 200 and entry is not None and entry.get("health") == "ok",
              f"[{rack_no}] /api/gate/zone-audit 同源判 ok", f"status={st} entry={entry}")
    return report


def run_same_target(base: str, token: str, rep: Reporter, ts: str) -> None:
    rep.section("场景 1 · 同架同目标双请求（必须 1×200 + 1×400，不双绑）")
    rack_no = f"RACE-SAME-{ts}"
    create_rack_with_a(base, token, rack_no, rep)

    barrier = threading.Barrier(2)
    outcomes: list[tuple[int, dict]] = []
    lock = threading.Lock()

    def worker():
        barrier.wait(timeout=20)
        st, body = http_request("POST", f"{base}/api/racks/zone-change", token,
                                {"rack_no": rack_no, "zone_code": "ZONE-B", "note": "并发同目标"})
        with lock:
            outcomes.append((st, body))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=40)
    rep.check(all(not t.is_alive() for t in threads), "两个并发线程均在超时内结束")
    rep.check(len(outcomes) == 2, "收集到 2 个响应", f"outcomes={outcomes}")

    statuses = sorted(o[0] for o in outcomes)
    rep.check(statuses == [200, 400], "HTTP 状态码排序 == [200, 400]", f"statuses={statuses}")
    oks = [o for o in outcomes if o[0] == 200]
    rej = [o for o in outcomes if o[0] == 400]
    rep.check(len(oks) == 1 and oks[0][1].get("ok") is True
              and oks[0][1].get("new_zone_code") == "ZONE-B",
              "恰好一笔成功且新温区 ZONE-B", f"oks={oks}")
    if rej:
        code = rej[0][1].get("code") or rej[0][1].get("reject_code")
        rep.check(code in REJECT_CODES, f"拒绝笔携带统一拒码 {code} ∈ {sorted(REJECT_CODES)}",
                 f"body={rej[0][1]}")
        rep.check("ZONE_" in str(rej[0][1].get("error", "")), "拒绝文案含拒因码",
                  f"error={rej[0][1].get('error')}")

    report = assert_chain(rep, base, token, rack_no, expect_active="ZONE-B")
    rep.check(report.get("code") is None, "健康架主码 code=None", f"code={report.get('code')}")


def run_different_targets(base: str, token: str, rep: Reporter, ts: str) -> None:
    rep.section("场景 2 · 同架异目标 B/C 双请求（串行化两笔都成，链不撕裂）")
    rack_no = f"RACE-DIFF-{ts}"
    create_rack_with_a(base, token, rack_no, rep)

    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, int, dict]] = []
    lock = threading.Lock()

    def worker(target: str):
        barrier.wait(timeout=20)
        st, body = http_request("POST", f"{base}/api/racks/zone-change", token,
                                {"rack_no": rack_no, "zone_code": target, "note": f"并发异目标 {target}"})
        with lock:
            outcomes.append((target, st, body))

    threads = [threading.Thread(target=worker, args=(t,)) for t in ("ZONE-B", "ZONE-C")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=40)
    rep.check(all(not t.is_alive() for t in threads), "两个并发线程均在超时内结束")
    rep.check(len(outcomes) == 2, "收集到 2 个响应", f"outcomes={[(t, s) for t, s, _ in outcomes]}")
    rep.check(all(st == 200 and body.get("ok") is True for _, st, body in outcomes),
              "异目标两笔均 200 成功（写锁串行化）", f"outcomes={[(t, s, b.get('code')) for t, s, b in outcomes]}")

    report = assert_chain(rep, base, token, rack_no)
    active = [b.get("zone_code") for b in report.get("active_zones", [])]
    archived = {b.get("zone_code") for b in report.get("archived_zones", [])}
    audits = report.get("unbind_audits") or []
    pairs = {(a.get("old_zone_code"), a.get("new_zone_code")) for a in audits}
    valid_paths = [
        {("ZONE-A", "ZONE-B"), ("ZONE-B", "ZONE-C")},
        {("ZONE-A", "ZONE-C"), ("ZONE-C", "ZONE-B")},
    ]
    rep.check(active in (["ZONE-B"], ["ZONE-C"]), f"终态唯一温区为 B/C 之一", f"active={active}")
    rep.check(archived in ({"ZONE-A", "ZONE-B"}, {"ZONE-A", "ZONE-C"}),
              "归档集合与串行顺序一致", f"archived={archived}")
    rep.check(pairs in valid_paths, "迁移边构成完整 A→X→Y 链", f"pairs={pairs}")
    rep.check(len({a.get("change_no") for a in audits}) == 2, "两条迁移各有独立 change_no",
              f"change_nos={[a.get('change_no') for a in audits]}")


def main() -> int:
    parser = argparse.ArgumentParser(description="奶酪窖温区并发双请求验收脚本")
    parser.add_argument("--base-url", default=os.environ.get("BASE_URL", "http://127.0.0.1:14100"))
    parser.add_argument("--user", default=os.environ.get("CC_USER", "dispatcher"))
    parser.add_argument("--password", default=os.environ.get("CC_PASSWORD", "cheesecave"))
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    rep = Reporter()
    print(f"目标服务：{base}  账号：{args.user}")
    token = login(base, args.user, args.password, rep)
    if not token:
        print("\n登录失败，脚本终止。请先启动服务（backend/main.py，默认端口 14100）。")
        return 2

    ts = time.strftime("%m%d%H%M%S") + f"-{os.getpid()}"
    try:
        run_same_target(base, token, rep, ts)
        run_different_targets(base, token, rep, ts)
    except Exception as e:  # 脚本自身异常也要有非零退出
        rep.failures.append(f"脚本异常: {type(e).__name__}: {e}")
        print(f"\n[ERROR] 脚本异常: {type(e).__name__}: {e}")

    print(f"\n----------------------------------------")
    print(f"通过 {rep.passes} 项，失败 {len(rep.failures)} 项")
    if rep.failures:
        print("失败明细：")
        for f in rep.failures:
            print("  -", f)
        return 1
    print("温区并发双请求验收全部通过：双改温不双绑、审计链完整、队列同码。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
