/* 奶酪成熟窖 · 上架入窖（温区改绑双写域前端） */
(function () {
  const api = "/api/racks";
  const title = "上架入窖";
  const $ = (id) => document.getElementById(id);

  function isDispatcher() {
    return !!(CC.user && CC.user.role === "dispatcher");
  }

  function renderRackTable(rows) {
    const el = $("data-table");
    if (!rows || !rows.length) { el.innerHTML = '<p class="muted">暂无数据</p>'; return; }
    const head = ["id", "rack_no", "brine_no", "shelf", "status", "温区核对（审计联查同码）", "note"];
    el.innerHTML = "<table><thead><tr>" + head.map(h => `<th>${CC.esc(h)}</th>`).join("") + "</tr></thead><tbody>" +
      rows.map(r => "<tr>" +
        `<td>${CC.esc(r.id)}</td>` +
        `<td><b>${CC.esc(r.rack_no)}</b></td>` +
        `<td>${CC.esc(r.brine_no || "")}</td>` +
        `<td>${CC.esc(r.shelf || "")}</td>` +
        `<td>${CC.esc(r.status || "")}</td>` +
        `<td>${CC.zoneBadge(r)}</td>` +
        `<td>${CC.esc(r.note || "")}</td>` +
      "</tr>").join("") + "</tbody></table>";
  }

  async function refresh() {
    const rows = await CC.get(api);
    renderRackTable(rows.items || []);
    const sum = await CC.get(api + "/summary");
    $("summary-box").textContent = JSON.stringify(sum, null, 2);
  }

  async function loadCatalog() {
    try {
      const data = await CC.get(api + "/zone-catalog");
      const sel = $("zone-code-select");
      if (!sel) return;
      sel.innerHTML = (data.items || []).map(z =>
        `<option value="${CC.esc(z.zone_code)}">${CC.esc(z.zone_code)} · ${CC.esc(z.zone_name)} · ${CC.esc(z.temp_c)}℃</option>`
      ).join("");
    } catch (e) {
      const sel = $("zone-code-select");
      if (sel) sel.innerHTML = '<option value="">温区目录加载失败</option>';
    }
  }

  function renderAudit(report) {
    const box = $("zone-audit-box");
    const racks = report.racks || [];
    const head = `<p>联查架数 <b>${report.rack_count}</b> · 异常 <b class="${report.broken_count ? "code-text" : ""}">${report.broken_count}</b>` +
      (report.codes && report.codes.length ? ` · 统一拒因码：${report.codes.map(c => `<span class="chip code">${CC.esc(c)}</span>`).join(" ")}` : "") + `</p>`;
    const body = racks.map(e => `
      <div class="zone-row">
        ${CC.zoneBadge(e)}
        <b>${CC.esc(e.rack_no)}</b>
        <span class="muted">${CC.esc(e.summary || "")}</span>
        ${(e.missing_unbind || []).length ? `<div class="muted">缺解绑：${e.missing_unbind.map(m => `${CC.esc(m.zone_code)}@${CC.esc(m.binding_no)}`).join("；")}</div>` : ""}
      </div>`).join("");
    box.innerHTML = head + (body || '<p class="muted">无温区记录</p>');
  }

  function renderVouchers(items) {
    const box = $("voucher-box");
    if (!items || !items.length) { box.innerHTML = '<span class="chip ok">无待升正凭证（正式零增）</span>'; return; }
    box.innerHTML = "<table><thead><tr>" +
      ["voucher_no", "rack_no", "迁移", "状态", "创建时间", "操作"].map(h => `<th>${h}</th>`).join("") +
      "</tr></thead><tbody>" + items.map(v => {
        const canPromote = isDispatcher() && v.status === "待升正";
        const btn = canPromote
          ? `<button type="button" class="btn-promote" data-voucher="${CC.esc(v.voucher_no)}">升正</button>`
          : (v.status === "已升正" ? '<span class="chip ok">已升正</span>' : `<span class="chip warn">${CC.esc(v.status)}</span>`);
        return "<tr>" +
          `<td class="mono">${CC.esc(v.voucher_no)}</td>` +
          `<td>${CC.esc(v.rack_no)}</td>` +
          `<td>${CC.esc(v.old_zone_code || "∅")} → ${CC.esc(v.new_zone_code)}</td>` +
          `<td>${CC.esc(v.status)}</td>` +
          `<td>${CC.esc(v.created_at || "")}</td>` +
          `<td>${btn}</td>` +
        "</tr>";
      }).join("") + "</tbody></table>" +
      (isDispatcher() ? "" : '<p class="muted">只读账号不可升正。</p>');
  }

  async function loadZoneAudit() {
    try {
      const report = await CC.get("/api/gate/zone-audit");
      renderAudit(report);
    } catch (e) {
      $("zone-audit-box").textContent = "温区审计加载失败：" + (e.message || e);
    }
    try {
      const data = await CC.get(api + "/zone-vouchers?status=" + encodeURIComponent("待升正"));
      renderVouchers(data.items || []);
    } catch (e) {
      $("voucher-box").textContent = "凭证加载失败：" + (e.message || e);
    }
  }

  function renderDetail(data) {
    const r = data.report || {};
    const rack = data.rack || {};
    const chips = (r.codes || []).map(c => `<span class="chip code">${CC.esc(c)}</span>`).join(" ")
      || (r.zone_green ? '<span class="chip ok">审计联查正常</span>' : '<span class="chip">未判定</span>');
    const active = (r.active_zones || []).map(b => `${CC.esc(b.zone_code)}（${CC.esc(b.binding_no)}）`).join("，") || "∅";
    const archived = (r.archived_zones || []).map(b => `${CC.esc(b.zone_code)}@${CC.esc(b.binding_no)}`).join("，") || "无";
    const missing = (r.missing_unbind || []).map(m =>
      `<li>${CC.esc(m.reason || "")}：${CC.esc(m.zone_code)} @ ${CC.esc(m.binding_no)}</li>`).join("") || "<li>无</li>";
    const audits = (r.unbind_audits || []).map(a =>
      `<li class="mono">${CC.esc(a.binding_no || "")} ${CC.esc(a.old_zone_code || "")}→${CC.esc(a.new_zone_code || "")} ` +
      `change=${CC.esc(a.change_no || "")}${a.voucher_no ? ` voucher=${CC.esc(a.voucher_no)}` : ""}</li>`).join("")
      || "<li>无解绑审计行</li>";
    const rejs = (r.rejections || []).slice(0, 8).map(j =>
      `<li><span class="chip code">${CC.esc(j.code)}</span> ${CC.esc(j.message || "")} <span class="muted">${CC.esc(j.created_at || "")}</span></li>`).join("")
      || "<li>无拒因记录</li>";
    $("detail-box").innerHTML = `
      <div class="detail-head">
        <b>${CC.esc(rack.rack_no || "")}</b>（id=${CC.esc(rack.id || "")}）· 架态=${CC.esc(rack.status || "")} · 窖位=${CC.esc(rack.shelf || "")}
      </div>
      <p style="margin:8px 0">${chips} <span class="muted">${CC.esc(r.summary || "")}</span></p>
      <p><b>当前正式温集合：</b>${active}</p>
      <p><b>只读归档旧绑：</b>${archived}</p>
      <p><b>缺解绑检出：</b></p><ul>${missing}</ul>
      <p><b>zone_unbind 审计链（跨表联查）：</b></p><ul>${audits}</ul>
      <p><b>拒因账 zone_reject：</b></p><ul>${rejs}</ul>`;
  }

  async function showDetail() {
    const ref = $("detail-ref").value.trim();
    if (!ref) { CC.flash("请输入 rack_no 或架 id", true); return; }
    $("detail-box").textContent = "查询中…";
    try {
      const data = await CC.get(api + "/zone-view?rack_no=" + encodeURIComponent(ref));
      renderDetail(data);
    } catch (e) {
      $("detail-box").innerHTML = `<span class="chip code">${CC.esc(e.message || "查询失败")}</span>`;
      CC.flash(e, true);
    }
  }

  function bind() {
    CC.wireChrome();
    $("btn-refresh").onclick = () => refresh().catch((e) => CC.flash(e, true));

    $("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await CC.post(api, body);
        CC.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { CC.flash(ex, true); }
    };

    // 温区改绑：alpha 直改 / beta 意图凭证
    $("zone-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = { rack_no: (fd.get("rack_no") || "").trim(), zone_code: fd.get("zone_code"), note: fd.get("note") || "" };
      const mode = fd.get("mode") || "alpha";
      const url = mode === "beta" ? api + "/zone-intent" : api + "/zone-change";
      $("zone-result").textContent = "提交中…";
      try {
        const res = await CC.post(url, body);
        $("zone-result").textContent = JSON.stringify(res, null, 2);
        if (mode === "beta") {
          CC.flash(`乙路径意图已入账，凭证 ${res.voucher && res.voucher.voucher_no}（正式零增）`, false);
        } else {
          CC.flash(`甲路径改温成功：${res.old_zone_code} → ${res.new_zone_code}，解绑审计 ${res.unbind_audit_id ? "已落" : "缺失"}`, false);
        }
        e.target.reset();
        await Promise.all([refresh(), loadZoneAudit()]);
      } catch (ex) {
        $("zone-result").textContent = "拒写：" + (ex.message || String(ex));
        CC.flash(ex, true);
        await Promise.all([refresh(), loadZoneAudit()]);
      }
    };

    $("btn-detail").onclick = () => showDetail();
    $("detail-ref").addEventListener("keydown", (ev) => { if (ev.key === "Enter") showDetail(); });
    $("btn-zone-audit").onclick = () => loadZoneAudit().then(() => CC.flash("温区审计附页已刷新", false));

    // 凭证升正（事件委托，按钮动态渲染）
    $("voucher-box").addEventListener("click", async (ev) => {
      const btn = ev.target.closest("button.btn-promote");
      if (!btn) return;
      const vno = btn.dataset.voucher;
      btn.disabled = true;
      try {
        const res = await CC.post(`${api}/zone-vouchers/${encodeURIComponent(vno)}/promote`, {});
        CC.flash(`凭证 ${vno} 已升正：${res.old_zone_code} → ${res.new_zone_code}，新温集合 ${(res.readiness && res.readiness.zone_codes || []).join("/")}`, false);
        await Promise.all([refresh(), loadZoneAudit()]);
      } catch (ex) {
        CC.flash(ex, true);
        btn.disabled = false;
        await loadZoneAudit();
      }
    });

    $("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await CC.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        CC.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { CC.flash(ex, true); }
    };
  }

  function start() {
    bind();
    setTimeout(async () => {
      try {
        await CC.boot(title);
        await loadCatalog();
        await refresh();
        await loadZoneAudit();
      } catch (e) { CC.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
