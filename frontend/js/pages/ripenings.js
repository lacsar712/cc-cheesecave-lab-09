/* 奶酪成熟窖 · 成熟终点 */
(function () {
  const api = "/api/ripenings";
  const title = "成熟终点";
  async function refresh() {
    const rows = await CC.get(api);
    // 成熟页不改温，但按 rack_no 关联温区审计联查状态，显示同码徽（与列表/详情/队列同源）
    let zoneMap = {};
    try {
      const racks = await CC.get("/api/racks");
      (racks.items || []).forEach((r) => { zoneMap[r.rack_no] = r; });
    } catch (_) { zoneMap = {}; }
    const enriched = (rows.items || []).map((r) => {
      const z = zoneMap[r.rack_no] || {};
      return Object.assign({}, r, {
        zone_state: z.zone_state, zone_code: z.zone_code, codes: z.codes,
        zone_codes: z.zone_codes, zone_green: z.zone_green, zone_summary: z.zone_summary,
      });
    });
    CC.renderZoneTable(document.getElementById("data-table"), enriched, ["days", "status", "note"]);
    const sum = await CC.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  function bind() {
    CC.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => CC.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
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
    document.getElementById("btn-cross").onclick = async () => {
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
      try { await CC.boot(title); await refresh(); }
      catch (e) { CC.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
