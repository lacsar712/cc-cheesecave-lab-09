window.CC = {
  tokenKey: "cheesecave_token",
  user: null,
  getToken() { try { return sessionStorage.getItem(this.tokenKey) || ""; } catch (_) { return ""; } },
  setToken(token) {
    try {
      if (token) sessionStorage.setItem(this.tokenKey, token);
      else sessionStorage.removeItem(this.tokenKey);
    } catch (_) {}
  },
  esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  },
  // 温区同码徽：列表停双挂——broken 行红码，绝不显示为绿
  zoneBadge(r) {
    if (!r) return '<span class="chip">无温区</span>';
    const state = r.zone_state || r.health || r.state;
    if (r.zone_green === true) {
      const codes = (r.zone_codes && r.zone_codes.length) ? r.zone_codes.join("/") : (r.zone_code || "");
      return `<span class="chip ok" title="${this.esc(r.zone_summary || r.summary || "")}">温区绿 · ${this.esc(codes)}</span>`;
    }
    if (state === "unbound" || (!r.zone_code && !r.code && !(r.codes && r.codes.length))) {
      return '<span class="chip">未绑温区</span>';
    }
    const code = r.zone_code || r.code || (r.codes && r.codes[0]) || "ZONE_UNBIND_AUDIT_MISSING";
    return `<span class="chip code" title="${this.esc(r.zone_summary || r.summary || "")}">[${this.esc(code)}]</span>`;
  },
  headers(extra) {
    const h = Object.assign({}, extra || {});
    const token = this.getToken();
    if (token) h["X-Cheesecave-Token"] = token;
    return h;
  },
  wireChrome() {
    const btn = document.getElementById("btn-logout");
    if (btn && !btn.dataset.bound) {
      btn.dataset.bound = "1";
      btn.onclick = async () => {
        try { await this.post("/api/logout", {}); } catch (_) {}
        this.setToken("");
        location.href = "/login";
      };
    }
  },
  async boot(title) {
    this.wireChrome();
    let me = null;
    try { me = await this.get("/api/me"); } catch (_) { me = null; }
    if (!me || !me.user) { location.href = "/login"; return; }
    this.user = me.user;
    const banner = document.getElementById("session-banner");
    if (banner) banner.textContent = me.user.username + " · " + me.user.role + (title ? " · " + title : "");
    if (me.user.role !== "dispatcher") {
      document.querySelectorAll("[data-write-only]").forEach((el) => {
        el.style.opacity = .5;
        el.querySelectorAll("input,button,select").forEach(i => i.disabled = true);
      });
    }
    this.renderChainHint();
  },
  renderChainHint() {
    const box = document.getElementById("triage-hint");
    if (!box) return;
    this.get("/api/gate/triage").then((data) => {
      if (!data.items || !data.items.length) {
        box.innerHTML = '<span class="chip ok">当前无阻断提示</span>';
        return;
      }
      box.innerHTML = `<p class="muted">共 ${data.count} 条</p><ul>` +
        data.items.slice(0, 12).map(i => {
          const codeChip = i.code ? ` <span class="chip code">${CC.esc(i.code)}</span>` : "";
          return `<li><span class="chip warn">${CC.esc(i.kind || "")}</span> ${CC.esc(i.ref || "")}${codeChip} · ${CC.esc(i.text || "")}</li>`;
        }).join("") +
        "</ul>";
    }).catch((e) => { box.textContent = e.message || String(e); });
  },
  renderReadiness(el, readiness) {
    if (!el || !readiness) return;
    el.innerHTML = `<p>${readiness.summary_zh || ""}</p>` + (readiness.checks || []).map(c =>
      `<div class="chip ${c.ok ? "ok" : "warn"}">${c.title}: ${c.ok ? "可继续" : "阻断"}</div> <span class="muted">${c.detail}</span><br/>`
    ).join("");
  },
  async get(url) {
    const r = await fetch(url, { credentials: "same-origin", headers: this.headers() });
    if (r.status === 401) { this.setToken(""); location.href = "/login"; throw new Error("未登录"); }
    return r.json();
  },
  async post(url, body) {
    const r = await fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: this.headers({ "Content-Type": "application/json" }),
      body: JSON.stringify(body || {})
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
    return data;
  },
  async api(method, url, body) {
    if (method === "GET") return this.get(url);
    const data = await this.post(url, body);
    if (data.token) this.setToken(data.token);
    return data;
  },
  renderTable(el, rows, prefer) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = "<p class=\"muted\">暂无数据</p>"; return; }
    const keys = prefer && prefer.length ? [...new Set([...prefer, ...Object.keys(rows[0])])] : Object.keys(rows[0]);
    const cell = (v) => {
      if (v == null) return "";
      if (Array.isArray(v)) return CC.esc(v.map(x => (x && typeof x === "object") ? (x.zone_code || x.binding_no || JSON.stringify(x)) : x).join(", "));
      if (typeof v === "object") return CC.esc(JSON.stringify(v));
      return CC.esc(v);
    };
    el.innerHTML = "<table><thead><tr>" + keys.map(k => `<th>${CC.esc(k)}</th>`).join("") + "</tr></thead><tbody>" +
      rows.map(r => "<tr>" + keys.map(k => `<td>${cell(r[k])}</td>`).join("") + "</tr>").join("") + "</tbody></table>";
  },
  // 带温区徽列的表格：cols 为额外列键，zone 列固定插在 rack_no 之后
  renderZoneTable(el, rows, cols) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = "<p class=\"muted\">暂无数据</p>"; return; }
    const head = ["id", "单号/架号", "rack_no", "温区核对", ...(cols || [])];
    el.innerHTML = "<table><thead><tr>" + head.map(h => `<th>${CC.esc(h)}</th>`).join("") + "</tr></thead><tbody>" +
      rows.map(r => {
        const mainNo = r.flip_no || r.ripen_no || r.crate_no || r.tank_no || r.curd_no || r.press_no || r.brine_no || r.rack_no || "";
        const tds = [
          `<td>${CC.esc(r.id)}</td>`,
          `<td>${CC.esc(mainNo)}</td>`,
          `<td>${CC.esc(r.rack_no || "")}</td>`,
          `<td>${CC.zoneBadge(r)}</td>`,
          ...(cols || []).map(k => `<td>${(Array.isArray(r[k]) ? CC.esc(r[k].join(", ")) : CC.esc(r[k] ?? ""))}</td>`),
        ];
        return "<tr>" + tds.join("") + "</tr>";
      }).join("") + "</tbody></table>";
  },
  flash(msg, err) {
    const bar = document.getElementById("flash-bar");
    if (!bar) { alert(msg); return; }
    bar.classList.remove("hidden");
    bar.classList.toggle("err", !!err);
    bar.textContent = String(msg && msg.message ? msg.message : msg);
  }
};
CC.wireChrome();
