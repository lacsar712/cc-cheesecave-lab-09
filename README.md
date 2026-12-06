# 奶酪成熟窖 · cc-cheesecave-lab

其他垂类 · 奶酪成熟窖（从零新建，禁同皮换骨）。

- 端口：**14100**（docker-compose 映射宿主 **14108** → 容器 14100）
- 栈：starlette + SQLite（`backend/`，`pytest.ini` 已配 `pythonpath = backend`）
- 导航壳：bottom / 主题 cream
- 主链：鲜奶收罐 → 凝乳切割 → 压榨成型 → 盐渍 → 上架入窖 → 翻转巡检 → 成熟终点 → 出窖封箱
- 登录：`dispatcher` / `cheesecave`（可写）；`observer` / `cheesecave`（只读 403）
- 禁同骨：扣留匣/铅封/放行证/F0/渥堆/轧染
- 15 切口：`题库/cheesecave_15切口规划_20261204.md`

```powershell
cd claude-workspace/scripts
python _smoke_lab_access.py --dir ..\cc-cheesecave-lab --keep-up
```

## cheesecave-09 · 温区改绑双写修复（同一架改温不再双挂）

故障：同一架 `cave_rack` 改温区时只写新温区绑、旧温区解绑审计为空，
`rack_zone_binding` 双挂，温控对账账实撕裂；半修（只加新绑不写解绑）
在唯一键满足时仍漏检。

修复要点（域内核 `backend/services/zone_svc.py`，三模块真实接入，非单点救齐）：

- **同事务跨表双写**：甲路径 `POST /api/racks/zone-change` 在 `BEGIN IMMEDIATE`
  事务内归档旧绑 → 写 `audit_log(action='zone_unbind')` → 插新 active formal 绑 →
  写 `zone_bind` 审计 → 落 `zone_change(state='formal')` 改温账 → 事务内审计链自检；
  任一环节失败整笔回滚，正式改温计数零增，拒因码
  `ZONE_UNBIND_AUDIT_MISSING` 落 `zone_reject` 与审计账。
- **审计联查而非只靠唯一键**：`joint_audit_report()` 把绑定主表与 `audit_log`
  按 `binding_no` 键链联查，检出“归档旧绑无解绑审计”和“旧活绑仍挂”两类缺解绑，
  并给出 `ZONE_DOUBLE_BIND`；部分唯一索引 `uq_rzb_one_active_formal` 仅作兜底。
- **乙路径**：`POST /api/racks/zone-intent` 写 `zone_change_intent` 审计并物化
  `zone_change_voucher` 独立凭证（状态 `待升正`，正式零增）；
  `POST /api/racks/zone-vouchers/{vno}/promote` 复用同一 `_apply_swap` 升正，
  升正后 `flips_svc.zone_readiness` 改读新温集合，旧温绑进只读归档。
- **三页同码**：`racks_svc.list_items/get_detail`（列表停双挂、详情带拒因）、
  `flips_svc.create_item/update_status`（刷“可巡/正式”绿前过联查门闩，
  双挂/缺解绑以同码拒写且原状态不变）、`cave_gate.snapshot/triage/zone_audit`
  （队列与审计附页同码）共用同一套码：
  `ZONE_UNBIND_AUDIT_MISSING` / `ZONE_DOUBLE_BIND` / `ZONE_CHANGE_RACE_CONFLICT`
  / `ZONE_SAME_ZONE` / `ZONE_ZONE_UNKNOWN` / `ZONE_VOUCHER_PROMOTED` 等。
- HTTP 层 `backend/http_core.py` 统一错误体 `{error, code, reject_code, detail}`，
  并对 query 中文值做百分号解码（前端 `encodeURIComponent` 依赖）。

### 测试（TDD：三文件先红，证据 `reports/zone_red_run1.log` = 14 errors）

```bash
python3 -m venv /tmp/ccvenv
/tmp/ccvenv/bin/pip install pytest==8.3.3 starlette==0.38.5 uvicorn==0.30.6 requests
/tmp/ccvenv/bin/pytest tests/test_cave_zone_alpha.py \
                       tests/test_cave_zone_beta.py \
                       tests/test_cave_zone_race.py -q   # 14 passed
/tmp/ccvenv/bin/pytest tests -q                        # 17 passed（含主链/seed/编码回归）
```

- `tests/test_cave_zone_alpha.py`：甲路径 happy 双写链、半写夹具挂红后整笔拒写、
  审计写失败回滚、HTTP 同码、observer 403、同区/未知区边界。
- `tests/test_cave_zone_beta.py`：意图入账+凭证+正式零增、升正翻面读新温、
  双挂不能刷绿、半修（单 active 满足唯一键但审计缺行）仍红、HTTP 升正与编码 query。
- `tests/test_cave_zone_race.py`：线程并发同架同目标（1 成 1 拒、不双绑）、
  异目标串行链完整、HTTP 双请求 `[200,400]`、同一凭证并发升正仅一次。

### 运行服务与脚本验收

```bash
cd backend
CHEESECAVE_DATA=/tmp/cc-zone-live-data LAB_FRONTEND=/workspace/frontend \
  CHEESECAVE_PORT=14100 /tmp/ccvenv/bin/python main.py
```

另开终端：

```bash
# 五页链路：上架改温(甲+乙) → 翻面可巡 → 成熟判定 → 盐渍槽 → 木箱签发（52 项断言）
/tmp/ccvenv/bin/python scripts/flow_five_pages.py --base-url http://127.0.0.1:14100

# 温区并发双请求：同目标 1×200+1×400、异目标串行链完整（28 项断言）
/tmp/ccvenv/bin/python scripts/zone_concurrency.py --base-url http://127.0.0.1:14100
```

现场证据日志：`reports/flow_five_pages_run2.log`（52/52）、
`reports/zone_concurrency_run1.log`（28/28）、`reports/full_green_final.log`（17 passed）。

前端入口：`/racks.html` 新增温区改绑卡（甲/乙模式）、架详情拒因卡、
温区审计附页与待升正凭证升正按钮；`/flips.html`、`/ripenings.html` 列表带温区同码徽；
全部页面底部阻断队列对温区项渲染红色拒因 chip。
