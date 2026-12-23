// =========================================================================
// 9ROUTER MULTI-PROVIDER GATEWAY & RTK CONTROL CENTER
// =========================================================================
const ROUTER_TAB_META = {
  overview: {
    title: "9Router Overview & Telemetry",
    subtitle: "Universal OpenAI/Anthropic proxy, 3-tier failover, and RTK token compression telemetry."
  },
  providers: {
    title: "Providers & 3-Tier Pool",
    subtitle: "Connect Tier 1 subscriptions, Tier 2 pay-as-you-go APIs, and Tier 3 free/local runtimes."
  },
  combos: {
    title: "Routing Combos & RTK Saver",
    subtitle: "Configure smart fallback stacks, load-balancing strategies, and RTK output compression."
  },
  connect: {
    title: "CLI / IDE Connect & Gateway Keys",
    subtitle: "Point Claude Code, Cursor, Cline, Codex CLI, or OpenAI SDKs to your local 9Router proxy."
  }
};

let _routerStateCache = null;
let _routerActiveSnippet = "claude";

function updateRouterHeaderPill(summary, creditSaver = null) {
  if (!summary && !creditSaver) return;
  if (summary) appState.routerSummary = summary;
  const s = summary || appState.routerSummary || {};
  const cs = creditSaver || appState.creditSaver || {};
  const dot = document.getElementById("header-router-dot");
  const rtkBadge = document.getElementById("header-router-rtk-badge");
  const actDot = document.getElementById("act-router-dot");
  const railStatus = document.getElementById("router-rail-status");

  const isActive = !!s.active_mode;
  const healthy = Number(s.connections_healthy || 0);
  const total = Number(s.connections_total || 0);
  const savedTok = Number(s.rtk_tokens_saved || 0) + Number(cs.tokens_saved || 0);
  const freeOnly = !!s.free_only_mode || !!s.budget_exceeded;

  if (dot) {
    dot.className = `w-1.5 h-1.5 rounded-full ${freeOnly ? "bg-emerald-400" : (isActive ? "bg-emerald-400" : "bg-sky-400")}`;
  }
  if (actDot) {
    actDot.className = `w-1.5 h-1.5 rounded-full absolute top-1.5 right-1.5 ${isActive || freeOnly ? "bg-emerald-400" : "bg-zinc-400"}`;
  }
  if (rtkBadge) {
    if (freeOnly) {
      rtkBadge.textContent = savedTok > 0 ? `Free • -${savedTok}t` : "Free-Only";
    } else if (savedTok > 0) {
      rtkBadge.textContent = `-${savedTok.toLocaleString()} tok`;
    } else if (!s.rtk_enabled) {
      rtkBadge.textContent = "RTK Off";
    } else {
      rtkBadge.textContent = isActive ? `${healthy}/${total} Up` : "Saver On";
    }
  }
  if (railStatus) {
    railStatus.textContent = freeOnly
      ? `Free-Only Guard • ${healthy}/${total} Up`
      : (isActive ? `Active • ${healthy}/${total} Healthy` : `Standby • ${healthy}/${total} Ready`);
  }
}

function renderRouteMetaChip(meta) {
  if (!meta) return;
  const turns = document.querySelectorAll("#chat-messages .assistant-turn");
  const lastTurn = turns.length ? turns[turns.length - 1] : null;
  if (lastTurn) {
    const hdr = lastTurn.querySelector(".assistant-turn-header");
    if (hdr && !hdr.querySelector(".route-meta-chip")) {
      const chip = document.createElement("span");
      chip.className = "route-meta-chip ml-auto";
      const rtkSaved = Number(meta.rtk?.tokens_saved || 0);
      const rtkPart = rtkSaved > 0 ? ` • RTK -${rtkSaved} tok` : "";
      chip.textContent = `9Router • ${meta.connection_id || "router"} (T${meta.tier || 3}) • ${meta.latency_ms || 0}ms${rtkPart}`;
      hdr.appendChild(chip);
    }
  }
  loadRouterState(false).catch(() => {});
}

function switchRouterTab(tabName = "overview") {
  const valid = ROUTER_TAB_META[tabName] ? tabName : "overview";
  document.querySelectorAll("#modal-9router .studio-nav-item[data-router-tab]").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-router-tab") === valid);
  });
  document.querySelectorAll("#modal-9router .router-tab-pane").forEach(pane => {
    pane.classList.toggle("hidden", pane.id !== `router-pane-${valid}`);
  });
  const titleEl = document.getElementById("router-pane-title");
  const subEl = document.getElementById("router-pane-subtitle");
  if (titleEl) titleEl.textContent = ROUTER_TAB_META[valid].title;
  if (subEl) subEl.textContent = ROUTER_TAB_META[valid].subtitle;
}

function openNineRouterModal(tabName = "overview") {
  const modal = document.getElementById("modal-9router");
  if (!modal) return;
  modal.classList.remove("hidden");
  switchRouterTab(tabName);
  loadRouterState(true);
  safeCreateIcons({ root: modal });
}

function closeNineRouterModal() {
  const modal = document.getElementById("modal-9router");
  if (modal) modal.classList.add("hidden");
}

async function loadRouterState(renderModal = true) {
  try {
    const data = await apiJson("/api/router/state");
    if (!data.success) return null;
    _routerStateCache = data;
    const conns = data.connections || [];
    const healthy = conns.filter(c => c.enabled && c.has_key && c.runtime?.healthy).length;
    updateRouterHeaderPill({
      active_mode: appState.config?.provider === "router",
      rtk_enabled: data.rtk_enabled,
      connections_total: conns.length,
      connections_healthy: healthy,
      rtk_tokens_saved: data.usage?.rtk_tokens_saved || 0,
      rtk_savings_pct: data.usage?.rtk_savings_pct || 0
    });
    syncChatModelRouterGroup(data.combos || []);
    if (renderModal) renderRouterModalUI(data);
    return data;
  } catch (err) {
    return null;
  }
}

function syncChatModelRouterGroup(combos) {
  const grp = document.getElementById("chat-model-router-group");
  const sel = document.getElementById("chat-model-select");
  if (!grp || !sel || !Array.isArray(combos) || combos.length === 0) return;
  const prevVal = sel.value;
  grp.innerHTML = "";
  combos.forEach(cb => {
    const opt = document.createElement("option");
    opt.value = cb.id;
    opt.textContent = `${cb.id} (${cb.strategy || "fallback"})`;
    grp.appendChild(opt);
  });
  if (prevVal && Array.from(sel.options).some(o => o.value === prevVal)) {
    sel.value = prevVal;
  }
}

function renderRouterSnippet() {
  const pre = document.getElementById("router-snippet-code");
  if (!pre) return;
  const host = appState.runtime?.host || "127.0.0.1";
  const port = appState.runtime?.port || 8765;
  const baseV1 = `http://${host}:${port}/v1`;
  const baseRoot = `http://${host}:${port}`;
  const combo = _routerStateCache?.default_combo || "combo/smart-3tier";

  const gwUrlEl = document.getElementById("router-gateway-url");
  if (gwUrlEl) gwUrlEl.textContent = baseV1;

  const snippets = {
    claude: `# Claude Code CLI -> 9Router Gateway (Anthropic Messages + RTK)\nexport ANTHROPIC_BASE_URL="${baseRoot}"\nexport ANTHROPIC_AUTH_TOKEN="sk-9r-local"\nexport ANTHROPIC_MODEL="${combo}"\nclaude`,
    cursor: `// Cursor / Cline / Continue Settings (OpenAI Compatible)\n{\n  "openai.baseUrl": "${baseV1}",\n  "openai.apiKey": "sk-9r-local",\n  "model": "${combo}"\n}`,
    codex: `# Codex CLI / OpenCode\nexport OPENAI_BASE_URL="${baseV1}"\nexport OPENAI_API_KEY="sk-9r-local"\ncodex --model "${combo}"`,
    python: `from openai import OpenAI\n\nclient = OpenAI(base_url="${baseV1}", api_key="sk-9r-local")\nresp = client.chat.completions.create(\n    model="${combo}",\n    messages=[{"role": "user", "content": "Refactor this module cleanly"}]\n)\nprint(resp.choices[0].message.content)`
  };
  pre.textContent = snippets[_routerActiveSnippet] || snippets.claude;
}

function renderRouterModalUI(data) {
  if (!data) return;
  _routerStateCache = data;
  const usage = data.usage || {};
  const conns = data.connections || [];
  const combos = data.combos || [];
  const keys = data.gateway_keys || [];

  const agentSwitch = document.getElementById("router-toggle-agent-mode");
  if (agentSwitch) agentSwitch.checked = (appState.config?.provider === "router");

  const setText = (id, txt) => { const el = document.getElementById(id); if (el) el.textContent = txt; };
  setText("router-kpi-requests", String(usage.total_requests || 0));
  setText("router-kpi-success", `${usage.success_requests || 0} ok • ${usage.fallback_recoveries || 0} fallbacks`);
  const csTot = Number(appState.creditSaver?.tokens_saved || 0) + Number(usage.rtk_tokens_saved || 0);
  setText("router-kpi-rtk", csTot.toLocaleString());
  setText("router-kpi-rtk-pct", `${usage.rtk_savings_pct || 0}% RTK • ${appState.creditSaver?.cache_hits || 0} cache hits`);
  const healthyCount = conns.filter(c => c.enabled && c.has_key && c.runtime?.healthy).length;
  setText("router-kpi-providers", `${healthyCount} / ${conns.length}`);
  setText("router-kpi-combo", data.free_only_mode ? "Free-Only ($0)" : (data.default_combo || "combo/smart-3tier"));
  const cap = Number(data.daily_budget_usd || 0);
  const todaySpend = Number(data.today_spend_usd || 0);
  setText("router-kpi-cost", cap > 0 ? `$${todaySpend.toFixed(3)} / $${cap.toFixed(2)}` : `$${Number(usage.estimated_cost_usd || 0).toFixed(4)}`);
  const cachedTok = Number(usage.cached_tokens || 0);
  setText("router-kpi-tokens", cachedTok > 0
    ? `${Number(usage.total_tokens || 0).toLocaleString()} tok (${cachedTok.toLocaleString()} cached)`
    : `${Number(usage.total_tokens || 0).toLocaleString()} total tokens`);
  const trackedModels = Number(data.model_metrics_tracked || 0);
  setText("router-model-telemetry-badge", `${trackedModels} model${trackedModels === 1 ? "" : "s"} tracked`);

  const rtkChk = document.getElementById("router-rtk-enabled");
  if (rtkChk) rtkChk.checked = !!data.rtk_enabled;
  const rtkChars = document.getElementById("router-rtk-max-chars");
  if (rtkChars) rtkChars.value = String(data.rtk_max_tool_chars || 6000);
  const autoFb = document.getElementById("router-auto-fallback");
  if (autoFb) autoFb.checked = data.auto_fallback !== false;
  const csModeEl = document.getElementById("router-credit-saver-mode");
  if (csModeEl) csModeEl.value = appState.config?.credit_saver_mode || "balanced";
  const freeChk = document.getElementById("router-free-only-mode");
  if (freeChk) freeChk.checked = !!data.free_only_mode;
  const budgetEl = document.getElementById("router-daily-budget");
  if (budgetEl) budgetEl.value = String(data.daily_budget_usd || 0);
  const smartDownChk = document.getElementById("router-smart-downgrade");
  if (smartDownChk) smartDownChk.checked = data.smart_tier_downgrade !== false;
  const reqKey = document.getElementById("router-require-key");
  if (reqKey) reqKey.checked = !!data.require_gateway_key;

  // Usage Table
  const tbody = document.getElementById("router-usage-tbody");
  if (tbody) {
    const recent = usage.recent || [];
    if (recent.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="px-3 py-6 text-center text-zinc-500">No routed requests recorded yet.</td></tr>';
    } else {
      tbody.innerHTML = recent.map(r => {
        const dt = r.ts ? new Date(r.ts * 1000).toLocaleTimeString([], { hour12: false }) : "-";
        const statusCls = r.status === "ok"
          ? "text-emerald-400"
          : (r.status === "fallback_ok" ? "text-amber-400" : "text-rose-400");
        const hopsSafe = parseInt(r.hops, 10) || 1;
        const statusLbl = r.status === "fallback_ok" ? `fallback (${hopsSafe}x)` : (r.status || "ok");
        const tierSafe = Math.max(1, Math.min(3, parseInt(r.tier, 10) || 3));
        const latSafe = Math.max(0, parseInt(r.latency_ms, 10) || 0);
        const rtkSafe = Math.max(0, parseInt(r.rtk_tokens_saved, 10) || 0);
        return `<tr class="hover:bg-white/[0.03]">
          <td class="px-3 py-2 text-zinc-400">${escapeHtml(dt)}</td>
          <td class="px-3 py-2 text-zinc-200 truncate max-w-[140px]" title="${escapeHtml(r.request_model || "")}">${escapeHtml(r.request_model || "-")}</td>
          <td class="px-3 py-2 text-zinc-300 truncate max-w-[180px]">${escapeHtml(r.connection_id || "")}/${escapeHtml(r.actual_model || "")}</td>
          <td class="px-3 py-2"><span class="router-tier-badge router-tier-${tierSafe}">T${tierSafe}</span></td>
          <td class="px-3 py-2 text-zinc-400">${latSafe}ms</td>
          <td class="px-3 py-2 text-sky-400">${rtkSafe ? `-${rtkSafe}` : "0"}</td>
          <td class="px-3 py-2 ${statusCls}">${escapeHtml(statusLbl)}</td>
        </tr>`;
      }).join("");
    }
  }

  // Connections Pool
  const connsBox = document.getElementById("router-connections-list");
  if (connsBox) {
    connsBox.innerHTML = conns.map(c => {
      const rt = c.runtime || {};
      const cdRem = Math.max(0, Number(rt.cooldown_remaining_s || 0));
      const cTier = Math.max(1, Math.min(3, parseInt(c.tier, 10) || 3));
      const keyCnt = Math.max(0, parseInt(c.key_count, 10) || 0);
      const avgLat = Math.max(0, parseInt(rt.avg_latency_ms, 10) || 0);
      const reqCnt = Math.max(0, parseInt(rt.requests, 10) || 0);
      const healthBadge = !c.enabled
        ? '<span class="quota-badge quota-badge-slow">Disabled</span>'
        : (!c.has_key
          ? '<span class="quota-badge quota-badge-limited">No Key</span>'
          : (cdRem > 0
            ? `<span class="quota-badge quota-badge-demand">Cooldown ${cdRem}s</span>`
            : '<span class="quota-badge quota-badge-online">Healthy</span>'));
      const isBuiltin = c.id === "gemini_builtin" || c.id === "ollama_builtin";
      return `<div class="router-card flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="min-w-0 space-y-1">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-[13px] font-semibold text-zinc-100">${escapeHtml(c.name || c.id)}</span>
            <span class="router-tier-badge router-tier-${cTier}">Tier ${cTier}</span>
            ${healthBadge}
            <span class="text-[10px] font-mono text-zinc-500">${escapeHtml(c.id)}</span>
          </div>
          <div class="text-[11px] font-mono text-zinc-400 truncate">
            ${escapeHtml(c.base_url || "")} • Keys: ${keyCnt} ${c.masked_key ? `(${escapeHtml(c.masked_key)})` : ""} • Latency: ${avgLat}ms • Reqs: ${reqCnt}
          </div>
          <div class="text-[10.5px] font-mono text-zinc-500 truncate">Models: ${escapeHtml((c.models || []).join(", ") || "-")}</div>
        </div>
        <div class="flex items-center gap-1.5 flex-wrap shrink-0">
          ${cdRem > 0 ? `<button type="button" class="router-conn-reset px-2.5 py-1 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 text-amber-300 text-[11px]" data-cid="${escapeHtml(c.id)}">Reset Cooldown</button>` : ""}
          <button type="button" class="router-conn-test px-2.5 py-1 rounded-lg bg-[var(--bg-elevated)] hover:bg-white/[0.14] border border-white/[0.08] text-zinc-200 text-[11px]" data-cid="${escapeHtml(c.id)}">Test</button>
          <button type="button" class="router-conn-edit px-2.5 py-1 rounded-lg bg-[var(--bg-elevated)] hover:bg-white/[0.14] border border-white/[0.08] text-zinc-200 text-[11px]" data-cid="${escapeHtml(c.id)}">Edit</button>
          <button type="button" class="router-conn-toggle px-2.5 py-1 rounded-lg bg-[var(--bg-elevated)] hover:bg-white/[0.14] border border-white/[0.08] text-zinc-200 text-[11px]" data-cid="${escapeHtml(c.id)}" data-enabled="${c.enabled ? "1" : "0"}">${c.enabled ? "Disable" : "Enable"}</button>
          ${!isBuiltin ? `<button type="button" class="router-conn-del px-2 py-1 rounded-lg bg-rose-950/40 hover:bg-rose-900/50 border border-rose-500/30 text-rose-300 text-[11px]" data-cid="${escapeHtml(c.id)}">Delete</button>` : ""}
        </div>
      </div>`;
    }).join("");

    connsBox.querySelectorAll(".router-conn-test").forEach(btn => {
      btn.onclick = async () => {
        const cid = btn.getAttribute("data-cid");
        btn.textContent = "Testing...";
        try {
          const r = await apiJson("/api/router/connections/test", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: cid })
          });
          showToast(r.success ? `${cid}: Online (${r.latency_ms}ms)` : `${cid}: ${r.error || r.status}`, r.success ? "success" : "warning");
        } catch (e) {
          showToast(`Test failed: ${e.message}`, "error");
        }
        loadRouterState(true);
      };
    });
    connsBox.querySelectorAll(".router-conn-toggle").forEach(btn => {
      btn.onclick = async () => {
        const cid = btn.getAttribute("data-cid");
        const nextEn = btn.getAttribute("data-enabled") !== "1";
        try {
          const res = await apiJson("/api/router/connections/toggle", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: cid, enabled: nextEn })
          });
          if (res && res.success === false) showToast(res.error || "Failed to toggle connection", "error");
        } catch (e) {
          showToast(`Toggle failed: ${e.message}`, "error");
        }
        loadRouterState(true);
      };
    });
    connsBox.querySelectorAll(".router-conn-reset").forEach(btn => {
      btn.onclick = async () => {
        const cid = btn.getAttribute("data-cid");
        try {
          const res = await apiJson("/api/router/connections/reset-cooldown", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: cid })
          });
          if (res && res.success === false) showToast(res.error || "Failed to reset cooldown", "error");
        } catch (e) {
          showToast(`Cooldown reset failed: ${e.message}`, "error");
        }
        loadRouterState(true);
      };
    });
    connsBox.querySelectorAll(".router-conn-del").forEach(btn => {
      btn.onclick = async () => {
        const cid = btn.getAttribute("data-cid");
        const ok = await showConfirmDialog({
          title: "Delete Connection",
          message: `Remove provider connection '${cid}' from 9Router?`,
          confirmText: "Delete",
          isDanger: true
        });
        if (!ok) return;
        try {
          const res = await apiJson("/api/router/connections/delete", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: cid })
          });
          if (res && res.success === false) {
            showToast(res.error || "Failed to delete connection", "error");
          } else {
            showToast(`Deleted connection ${cid}`, "info");
          }
        } catch (e) {
          showToast(`Delete failed: ${e.message}`, "error");
        }
        loadRouterState(true);
      };
    });
    connsBox.querySelectorAll(".router-conn-edit").forEach(btn => {
      btn.onclick = () => {
        const cid = btn.getAttribute("data-cid");
        const found = conns.find(x => x.id === cid);
        if (!found) return;
        document.getElementById("router-conn-id").value = found.id;
        document.getElementById("router-conn-preset").value = found.preset || "custom";
        document.getElementById("router-conn-name").value = found.name || "";
        document.getElementById("router-conn-tier").value = String(found.tier || 2);
        document.getElementById("router-conn-priority").value = String(found.priority || 50);
        document.getElementById("router-conn-baseurl").value = found.base_url || "";
        document.getElementById("router-conn-apikey").value = "";
        document.getElementById("router-conn-models").value = (found.models || []).join(", ");
      };
    });
  }

  // Combos
  const combosBox = document.getElementById("router-combos-list");
  if (combosBox) {
    combosBox.innerHTML = combos.map(cb => {
      const isDef = cb.id === data.default_combo;
      const targetsTxt = (cb.targets || []).map(t => `${t.connection_id}/${t.model}`).join(" → ");
      return `<div class="router-card space-y-2 ${isDef ? "border-emerald-500/40" : ""}">
        <div class="flex items-center justify-between gap-2">
          <div class="min-w-0">
            <div class="text-[13px] font-semibold text-zinc-100 truncate">${escapeHtml(cb.name || cb.id)}</div>
            <div class="text-[10.5px] font-mono text-zinc-400">${escapeHtml(cb.id)} • ${escapeHtml(cb.strategy || "fallback")}</div>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            ${isDef
              ? '<span class="badge-active-model">Default</span>'
              : `<button type="button" class="router-combo-default px-2.5 py-1 rounded-lg bg-[var(--bg-elevated)] hover:bg-white/[0.14] border border-white/[0.08] text-zinc-200 text-[11px]" data-cbid="${escapeHtml(cb.id)}">Set Default</button>`}
            <button type="button" class="router-combo-del px-2 py-1 rounded-lg bg-rose-950/35 hover:bg-rose-900/50 border border-rose-500/25 text-rose-300 text-[11px]" data-cbid="${escapeHtml(cb.id)}">×</button>
          </div>
        </div>
        <div class="text-[11px] font-mono text-zinc-400 break-all bg-[var(--bg-secondary)] p-2 rounded-lg border border-white/[0.06]">${escapeHtml(targetsTxt || "(auto-include tiers)")}</div>
      </div>`;
    }).join("");

    combosBox.querySelectorAll(".router-combo-default").forEach(btn => {
      btn.onclick = async () => {
        const cbid = btn.getAttribute("data-cbid");
        try {
          const res = await apiJson("/api/router/settings", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ default_combo: cbid })
          });
          if (res && res.success === false) {
            showToast(res.error || "Failed to update default combo", "error");
          } else {
            showToast(`Default combo: ${cbid}`, "success");
          }
        } catch (e) {
          showToast(`Update failed: ${e.message}`, "error");
        }
        loadRouterState(true);
      };
    });
    combosBox.querySelectorAll(".router-combo-del").forEach(btn => {
      btn.onclick = async () => {
        const cbid = btn.getAttribute("data-cbid");
        const ok = await showConfirmDialog({
          title: "Delete Combo",
          message: `Delete routing combo '${cbid}'?`,
          confirmText: "Delete",
          isDanger: true
        });
        if (!ok) return;
        try {
          const res = await apiJson("/api/router/combos/delete", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: cbid })
          });
          if (res && res.success === false) showToast(res.error || "Failed to delete combo", "error");
        } catch (e) {
          showToast(`Delete failed: ${e.message}`, "error");
        }
        loadRouterState(true);
      };
    });
  }

  // Gateway Keys
  const keysBox = document.getElementById("router-keys-list");
  if (keysBox) {
    if (!keys.length) {
      keysBox.innerHTML = '<div class="text-[11px] text-zinc-500 py-2">No gateway keys created yet (local open mode unless "Require Gateway Key" is enabled).</div>';
    } else {
      keysBox.innerHTML = keys.map(k => `<div class="flex items-center justify-between px-3 py-2 rounded-lg bg-[var(--bg-secondary)] border border-white/[0.07] text-xs font-mono">
        <div class="flex items-center gap-2 min-w-0">
          <span class="text-zinc-200 font-sans font-medium">${escapeHtml(k.label || "Client")}</span>
          <span class="text-zinc-400">${escapeHtml(k.masked || "")}</span>
        </div>
        <button type="button" class="router-key-del text-rose-400 hover:text-rose-300 text-[11px]" data-kid="${escapeHtml(k.id)}">Revoke</button>
      </div>`).join("");
      keysBox.querySelectorAll(".router-key-del").forEach(btn => {
        btn.onclick = async () => {
          const kid = btn.getAttribute("data-kid");
          const ok = await showConfirmDialog({
            title: "Revoke Gateway Key",
            message: "Revoke this 9Router Gateway API Key immediately?",
            confirmText: "Revoke",
            isDanger: true
          });
          if (!ok) return;
          try {
            const res = await apiJson("/api/router/keys/delete", {
              method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: kid })
            });
            if (res && res.success === false) showToast(res.error || "Failed to revoke gateway key", "error");
          } catch (e) {
            showToast(`Revoke failed: ${e.message}`, "error");
          }
          loadRouterState(true);
        };
      });
    }
  }

  renderRouterSnippet();
}

let _nineRouterBound = false;
function initNineRouterModal() {
  if (_nineRouterBound) return;
  _nineRouterBound = true;

  const modal = document.getElementById("modal-9router");
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeNineRouterModal();
    });
  }
  document.getElementById("btn-close-9router-modal")?.addEventListener("click", closeNineRouterModal);
  document.getElementById("btn-router-refresh")?.addEventListener("click", () => loadRouterState(true));

  document.querySelectorAll("#modal-9router .studio-nav-item[data-router-tab]").forEach(btn => {
    btn.addEventListener("click", () => switchRouterTab(btn.getAttribute("data-router-tab") || "overview"));
  });

  document.getElementById("router-toggle-agent-mode")?.addEventListener("change", async (e) => {
    const enabled = !!e.target.checked;
    const nextProv = enabled ? "router" : "gemini_api";
    const nextModel = enabled ? (_routerStateCache?.default_combo || "combo/smart-3tier") : "gemini-flash-lite-latest";
    try {
      const data = await apiJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ settings: { provider: nextProv, model: nextModel } })
      });
      if (data.success) {
        appState.config = { ...appState.config, ...(data.config || {}), provider: nextProv, model: nextModel };
        const chatSel = document.getElementById("chat-model-select");
        if (chatSel && Array.from(chatSel.options).some(o => o.value === nextModel)) chatSel.value = nextModel;
        const stModel = document.getElementById("status-model-name");
        if (stModel) stModel.textContent = nextModel;
        showToast(enabled ? "9Router Smart Gateway Activated!" : "Switched back to Direct Gemini API", "success");
        loadRouterState(true);
      }
    } catch (err) {
      showToast(`Switch failed: ${err.message}`, "error");
    }
  });

  document.getElementById("router-conn-preset")?.addEventListener("change", (e) => {
    const presetId = e.target.value;
    const presets = _routerStateCache?.presets || [];
    const found = presets.find(p => p.id === presetId);
    const idInp = document.getElementById("router-conn-id");
    if (found) {
      if (idInp && !idInp.value) idInp.value = "";
      document.getElementById("router-conn-name").value = found.label || "";
      document.getElementById("router-conn-baseurl").value = found.base_url || "";
      document.getElementById("router-conn-tier").value = String(found.default_tier || 2);
      document.getElementById("router-conn-models").value = (found.default_models || []).join(", ");
    } else if (presetId === "custom") {
      document.getElementById("router-conn-name").value = "";
      document.getElementById("router-conn-baseurl").value = "";
    }
  });

  document.getElementById("btn-router-reset-form")?.addEventListener("click", () => {
    ["router-conn-id", "router-conn-name", "router-conn-baseurl", "router-conn-apikey", "router-conn-models"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = "";
    });
    const presetSel = document.getElementById("router-conn-preset");
    if (presetSel) presetSel.value = "custom";
    const tierSel = document.getElementById("router-conn-tier");
    if (tierSel) tierSel.value = "2";
    const prioInp = document.getElementById("router-conn-priority");
    if (prioInp) prioInp.value = "50";
  });

  document.getElementById("btn-router-fetch-models")?.addEventListener("click", async () => {
    const btn = document.getElementById("btn-router-fetch-models");
    if (btn) btn.disabled = true;
    try {
      const payload = {
        id: document.getElementById("router-conn-id")?.value.trim() || undefined,
        preset: document.getElementById("router-conn-preset")?.value || "custom",
        base_url: document.getElementById("router-conn-baseurl")?.value.trim() || "",
        api_key: document.getElementById("router-conn-apikey")?.value.trim() || ""
      };
      const res = await apiJson("/api/router/connections/models", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (res.models && res.models.length > 0) {
        const modelsInp = document.getElementById("router-conn-models");
        if (modelsInp) modelsInp.value = res.models.slice(0, 12).join(", ");
        showToast(
          res.success ? `Fetched ${res.models.length} model(s)` : `Loaded ${res.models.length} preset model(s) (${res.error || "offline"})`,
          res.success ? "success" : "info"
        );
      } else {
        showToast(res.error || "No models returned by endpoint", "warning");
      }
    } catch (err) {
      showToast(`Fetch models error: ${err.message}`, "error");
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  document.getElementById("btn-router-save-conn")?.addEventListener("click", async () => {
    try {
      const payload = {
        id: document.getElementById("router-conn-id")?.value.trim() || undefined,
        preset: document.getElementById("router-conn-preset")?.value || "custom",
        name: document.getElementById("router-conn-name")?.value.trim() || undefined,
        tier: parseInt(document.getElementById("router-conn-tier")?.value || "2", 10) || 2,
        priority: parseInt(document.getElementById("router-conn-priority")?.value || "50", 10) || 50,
        base_url: document.getElementById("router-conn-baseurl")?.value.trim() || "",
        api_key: document.getElementById("router-conn-apikey")?.value.trim() || undefined,
        models: document.getElementById("router-conn-models")?.value.trim() || ""
      };
      const res = await apiJson("/api/router/connections", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
      if (res.success) {
        showToast(`Saved connection: ${res.connection?.name || res.connection?.id}`, "success");
        document.getElementById("btn-router-reset-form")?.click();
        renderRouterModalUI(res);
      } else {
        showToast(res.error || "Failed to save connection", "error");
      }
    } catch (err) {
      showToast(`Save connection error: ${err.message}`, "error");
    }
  });

  document.getElementById("btn-router-save-rtk")?.addEventListener("click", async () => {
    try {
      const csMode = document.getElementById("router-credit-saver-mode")?.value || "balanced";
      const payload = {
        rtk_enabled: !!document.getElementById("router-rtk-enabled")?.checked,
        rtk_max_tool_chars: parseInt(document.getElementById("router-rtk-max-chars")?.value || "6000", 10) || 6000,
        auto_fallback: !!document.getElementById("router-auto-fallback")?.checked,
        credit_saver_mode: csMode,
        free_only_mode: !!document.getElementById("router-free-only-mode")?.checked,
        daily_budget_usd: parseFloat(document.getElementById("router-daily-budget")?.value || "0") || 0,
        smart_tier_downgrade: !!document.getElementById("router-smart-downgrade")?.checked
      };
      const res = await apiJson("/api/router/settings", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
      if (res.success) {
        appState.config = { ...appState.config, credit_saver_mode: csMode };
        const setCs = document.getElementById("setting-credit-saver-mode");
        if (setCs) setCs.value = csMode;
        showToast("Credit Saver, RTK & Budget policy updated", "success");
        loadRouterState(true);
      } else {
        showToast(res.error || "Failed to update router settings", "error");
      }
    } catch (err) {
      showToast(`Update settings error: ${err.message}`, "error");
    }
  });

  document.getElementById("btn-router-save-combo")?.addEventListener("click", async () => {
    try {
      const rawTargets = (document.getElementById("router-combo-targets")?.value || "")
        .split(",").map(s => s.trim()).filter(Boolean);
      const payload = {
        id: document.getElementById("router-combo-id")?.value.trim(),
        name: document.getElementById("router-combo-name")?.value.trim(),
        strategy: document.getElementById("router-combo-strategy")?.value || "fallback",
        targets: rawTargets
      };
      const res = await apiJson("/api/router/combos", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
      if (res.success) {
        showToast(`Combo saved: ${res.combo?.id}`, "success");
        loadRouterState(true);
      } else {
        showToast(res.error || "Failed to save combo", "error");
      }
    } catch (err) {
      showToast(`Save combo error: ${err.message}`, "error");
    }
  });

  document.getElementById("router-require-key")?.addEventListener("change", async (e) => {
    try {
      const res = await apiJson("/api/router/settings", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ require_gateway_key: !!e.target.checked })
      });
      if (res.success) {
        showToast(e.target.checked ? "Gateway Key Auth Enabled" : "Gateway Key Auth Optional", "info");
      } else {
        e.target.checked = !e.target.checked;
        showToast(res.error || "Failed to toggle Gateway Key Auth", "error");
      }
    } catch (err) {
      e.target.checked = !e.target.checked;
      showToast(`Toggle auth error: ${err.message}`, "error");
    }
  });

  document.getElementById("btn-router-create-key")?.addEventListener("click", async () => {
    try {
      const lbl = document.getElementById("router-new-key-label")?.value.trim() || "IDE Client";
      const res = await apiJson("/api/router/keys", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: lbl })
      });
      if (res.success && res.key) {
        const box = document.getElementById("router-newly-created-key");
        const tok = document.getElementById("router-new-key-token");
        if (tok) tok.textContent = res.key.token;
        if (box) box.classList.remove("hidden");
        renderRouterModalUI(res);
      } else {
        showToast(res.error || "Failed to create gateway key", "error");
      }
    } catch (err) {
      showToast(`Create key error: ${err.message}`, "error");
    }
  });

  document.getElementById("btn-copy-new-key")?.addEventListener("click", () => {
    const tok = document.getElementById("router-new-key-token")?.textContent || "";
    copyTextSafe(tok, "Gateway Key copied!");
  });
  document.getElementById("btn-copy-gateway-url")?.addEventListener("click", () => {
    const url = document.getElementById("router-gateway-url")?.textContent || "";
    copyTextSafe(url, "Gateway URL copied!");
  });
  document.getElementById("btn-copy-router-snippet")?.addEventListener("click", () => {
    const code = document.getElementById("router-snippet-code")?.textContent || "";
    copyTextSafe(code, "Snippet copied!");
  });
  document.getElementById("btn-router-export-csv")?.addEventListener("click", () => {
    window.open(withIdeTokenUrl("/api/router/usage/export"), "_blank", "noopener,noreferrer");
  });
  document.getElementById("btn-router-clear-usage")?.addEventListener("click", async () => {
    try {
      await apiJson("/api/router/usage/clear", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      loadRouterState(true);
    } catch (err) {
      showToast(`Clear usage error: ${err.message}`, "error");
    }
  });

  document.querySelectorAll("#router-snippet-tabs .router-pill-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      _routerActiveSnippet = btn.getAttribute("data-snippet") || "claude";
      document.querySelectorAll("#router-snippet-tabs .router-pill-btn").forEach(b => {
        b.classList.toggle("active", b === btn);
      });
      renderRouterSnippet();
    });
  });

  // Fetch initial combos into chat dropdown shortly after boot
  setTimeout(() => { loadRouterState(false); }, 600);
}
