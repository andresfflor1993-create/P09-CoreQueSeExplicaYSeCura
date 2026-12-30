(() => {
  const state = {
    scenarios: [],
    currentScenarioId: "SC-01",
    evaluation: null,
    approvals: { read_only_kill_switch: false, requests: [], audit_log: [] },
    programs: [],
    remedies: [],
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function showToast(msg) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(window.__p09Toast);
    window.__p09Toast = setTimeout(() => el.classList.add("hidden"), 3500);
  }

  function fmtCOP(value) {
    const num = Number(value || 0);
    return "$ " + num.toLocaleString("es-CO", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " COP";
  }

  function verdictPill(verdict) {
    if (verdict === "SEGURO" || verdict === "CUADRADO" || verdict === "OK") {
      return `<span class="pill pill-ok">${verdict}</span>`;
    }
    if (verdict === "NO_SEGURO" || verdict === "DESCUADRADO" || verdict === "ALERTA" || verdict === "DETENIDO") {
      return `<span class="pill pill-alert">${verdict}</span>`;
    }
    return `<span class="pill pill-neutral">${verdict || "SIN_PRUEBA"}</span>`;
  }

  async function apiGet(url) {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  function switchView(viewId) {
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === viewId));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewId}`));
  }

  function renderKillSwitch(enabled) {
    const btn = $("#killSwitchBtn");
    const banner = $("#killBanner");
    const ind = $("#sidebarKillIndicator");
    const lbl = $("#sidebarKillLabel");
    btn.textContent = enabled ? "Solo lectura: ON" : "Solo lectura: OFF";
    btn.classList.toggle("active", enabled);
    banner.classList.toggle("hidden", !enabled);
    ind.classList.toggle("readonly", enabled);
    lbl.textContent = enabled ? "Solo lectura (activo)" : "Modo asistido";
  }

  function renderApertura() {
    const ev = state.evaluation;
    if (!ev) return;
    const sc = ev.scenario;
    const cert = ev.certificate;

    $("#expectedOpening").textContent = `${sc.expected_opening}`;
    const margin = Number(sc.margin_minutes || 0);
    const marginEl = $("#marginBadge");
    marginEl.textContent = `${margin >= 0 ? "+" : ""}${margin} min vs meta ${sc.target_opening}`;
    marginEl.className = `pill ${margin >= 0 ? "pill-ok" : "pill-alert"}`;

    const stageEl = $("#stageBadge");
    stageEl.textContent = ev.opens_on_time ? "EN MARGEN" : `${sc.failed_program || "ALERTA"} · RIESGO`;
    stageEl.className = `pill ${ev.opens_on_time ? "pill-ok" : "pill-alert"}`;

    $("#heroSummary").textContent = sc.summary;
    $("#certHashMeta").textContent = `Certificado SHA-256: ${cert.short_hash} · Vence en ${cert.ttl_minutes} min`;
    $("#certVerdictPill").textContent = `Certificado: ${cert.verdict}`;
    $("#certVerdictPill").className = `pill ${cert.verdict === "SEGURO" ? "pill-ok" : cert.verdict === "NO_SEGURO" ? "pill-alert" : "pill-neutral"}`;

    $("#stageFlowContainer").innerHTML = sc.stages
      .map((st) => {
        const cls = st.status.toLowerCase();
        return `<div class="stage-card ${cls}">
          <div class="stage-status-label">${st.status}</div>
          <div class="stage-name">${st.name}</div>
          <div class="stage-time">${st.time} · ${st.duration_min} min</div>
        </div>`;
      })
      .join("");

    $("#decisionTitle").textContent = `MATRIZ DE DECISIÓN · ${sc.failed_program || "APERTURA"}`;
    $("#decisionMatrix").innerHTML = ev.decision_matrix
      .map((opt) => {
        const disabled = !opt.allowed || state.approvals.read_only_kill_switch;
        const label = opt.option === "CORREGIR" ? "Solicitar corrección" : opt.option === "REINTENTAR" ? "Solicitar reintento" : "Omitir bloqueado";
        return `<div class="decision-card">
          <div>
            <h3>${opt.title}</h3>
            <div class="decision-sub">${opt.subtitle}</div>
          </div>
          <div class="decision-row"><strong>Tiempo estimado:</strong> +${opt.estimated_extra_min} min</div>
          <div class="decision-row"><strong>Efecto contable:</strong> ${opt.accounting_effect}</div>
          <div class="decision-row"><strong>Certificado:</strong> ${verdictPill(opt.verdict)}</div>
          <button class="btn-outline" data-request-opt="${opt.option}" ${disabled ? "disabled" : ""}>
            ${label}
          </button>
        </div>`;
      })
      .join("");

    $$("[data-request-opt]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const tplId = ev.recommended_remedy ? ev.recommended_remedy.id : "TPL-05";
          const res = await apiPost("/api/actions/request", {
            scenario_id: sc.id,
            template_id: tplId,
            actor: "operador_guardia",
          });
          showToast(`Solicitud ${res.request.id} creada (${res.request.status}).`);
          await loadApprovals();
          switchView("aprobaciones");
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    $("#preChecksGrid").innerHTML = sc.pre_checks
      .map(
        (pc) => `<div class="precheck-item">
          <div class="precheck-top">
            <span>${pc.name}</span>
            ${verdictPill(pc.status)}
          </div>
          <div class="precheck-detail">${pc.detail} · Responsable: ${pc.owner}</div>
        </div>`
      )
      .join("");
  }

  function renderDiagnostico() {
    const ev = state.evaluation;
    if (!ev) return;
    const dg = ev.diagnosis;

    $("#audienceGrid").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Para gerencia</div>
        <div style="margin-top:6px;font-size:13px;">${dg.audiences.gerencia}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Para líder funcional</div>
        <div style="margin-top:6px;font-size:13px;">${dg.audiences.lider_funcional}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Para analista de guardia</div>
        <div style="margin-top:6px;font-size:13px;">${dg.audiences.analista.join(" ")}</div>
      </div>
    `;

    $("#causesList").innerHTML = dg.causes.length
      ? dg.causes
          .map(
            (c) => `<div class="item-card">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                <h3>#${c.rank} · ${c.title}</h3>
                <span class="pill pill-alert">${c.layer} · ${(c.confidence * 100).toFixed(0)} %</span>
              </div>
              <div class="item-meta">Evidencia a favor: ${c.evidence_for.join(" · ")}</div>
              <div class="item-meta"><strong>Dato faltante:</strong> ${c.missing_data}</div>
            </div>`
          )
          .join("")
      : `<div class="item-card">Sin causas de falla detectadas en este escenario.</div>`;

    $("#discardedList").innerHTML = dg.discarded
      .map(
        (d) => `<div class="item-card">
          <h3>${d.title} <span class="pill pill-neutral">${d.layer}</span></h3>
          <div class="item-meta">${d.reason}</div>
        </div>`
      )
      .join("");
  }

  function renderCuadre() {
    const ev = state.evaluation;
    if (!ev) return;
    const bal = ev.balance;

    const pill = $("#balanceStatusPill");
    pill.textContent = bal.status;
    pill.className = `pill ${bal.status === "CUADRADO" ? "pill-ok" : bal.status === "DESCUADRADO" ? "pill-alert" : "pill-neutral"}`;

    $("#balanceKpis").innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Total débitos</div><div class="kpi-value">${fmtCOP(bal.total_debits)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Total créditos</div><div class="kpi-value">${fmtCOP(bal.total_credits)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Diferencia neta</div><div class="kpi-value">${fmtCOP(bal.net_difference)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Retraso réplica</div><div class="kpi-value">${bal.replica_lag_seconds} s</div></div>
    `;

    if (bal.unbalanced_refs.length) {
      $("#unbalancedTableWrap").innerHTML = `<table>
        <thead><tr><th>Referencia</th><th>Sucursal</th><th>Débitos</th><th>Créditos</th><th>Diferencia</th></tr></thead>
        <tbody>
          ${bal.unbalanced_refs
            .map(
              (r) => `<tr>
                <td class="mono-meta">${r.trn_ref_no}</td>
                <td>${r.ac_branch}</td>
                <td>${fmtCOP(r.debits)}</td>
                <td>${fmtCOP(r.credits)}</td>
                <td><strong>${fmtCOP(r.difference)}</strong></td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    } else {
      $("#unbalancedTableWrap").innerHTML = `<div class="item-meta">0 referencias descuadradas.</div>`;
    }

    $("#balanceSqlPreview").textContent = bal.query_sql;
  }

  function renderRemedies() {
    $("#remediesList").innerHTML = state.remedies
      .map(
        (tpl) => `<div class="item-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <h3>${tpl.id} · ${tpl.name}</h3>
            <div>
              <span class="pill pill-neutral">${tpl.target_layer}</span>
              ${tpl.accounting_effect ? '<span class="pill pill-alert">2 firmas requeridas</span>' : '<span class="pill pill-ok">Sin efecto contable</span>'}
            </div>
          </div>
          <div class="item-meta">Responsable: ${tpl.owner} · Estimado: ${tpl.estimated_minutes} min · Firma: ${tpl.signature_sha256.slice(0, 12)}</div>
          <pre class="code-block">${tpl.pre_sql}\n\n${tpl.change_sql}\n\n${tpl.post_sql}\n\n${tpl.rollback_sql}</pre>
          <div class="action-row">
            <button class="btn-outline" data-rehearse="${tpl.id}">Ensayar en gemelo</button>
            <button class="btn-primary" data-req-tpl="${tpl.id}" ${state.approvals.read_only_kill_switch ? "disabled" : ""}>Solicitar aprobación</button>
          </div>
        </div>`
      )
      .join("");

    $$("[data-rehearse]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await apiPost("/api/rehearse", { template_id: btn.dataset.rehearse });
          showToast(`Ensayo ${res.template_id}: ${res.twin_rehearsal.status} (${res.twin_rehearsal.total_rehearsal_sec} s).`);
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    $$("[data-req-tpl]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await apiPost("/api/actions/request", {
            scenario_id: state.currentScenarioId,
            template_id: btn.dataset.reqTpl,
            actor: "operador_guardia",
          });
          showToast(`Solicitud ${res.request.id} enviada a aprobaciones.`);
          await loadApprovals();
          switchView("aprobaciones");
        } catch (err) {
          showToast(err.message);
        }
      });
    });
  }

  function renderApprovals() {
    const reqs = state.approvals.requests || [];
    $("#approvalsList").innerHTML = reqs.length
      ? reqs
          .map(
            (r) => `<div class="item-card">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <h3>${r.id} · ${r.template_name}</h3>
                <span class="pill ${r.status.includes("APROBADA") ? "pill-ok" : r.status === "RECHAZADA" ? "pill-alert" : "pill-neutral"}">${r.status}</span>
              </div>
              <div class="item-meta">Escenario: ${r.scenario_id} · Firmas: ${r.signatures.length}/${r.required_signatures} · Certificado: ${r.certificate_verdict} (${r.certificate_hash})</div>
              <div class="action-row">
                <button class="btn-primary" data-sign="${r.id}" data-dec="APPROVE" ${r.status === "APROBADA_Y_ENSAYADA" || r.status === "RECHAZADA" ? "disabled" : ""}>Firmar (aprobador contable)</button>
                <button class="btn-outline btn-danger-outline" data-sign="${r.id}" data-dec="REJECT" ${r.status === "APROBADA_Y_ENSAYADA" || r.status === "RECHAZADA" ? "disabled" : ""}>Rechazar con motivo</button>
              </div>
            </div>`
          )
          .join("")
      : `<div class="item-meta">No hay solicitudes pendientes todavía. Crea una desde la matriz de decisión o desde Correcciones.</div>`;

    $$("[data-sign]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const isReject = btn.dataset.dec === "REJECT";
          const reason = isReject ? "Evidencia contable incompleta; escalar a comité." : "";
          const res = await apiPost("/api/actions/sign", {
            request_id: btn.dataset.sign,
            actor: "lider_contable",
            decision: btn.dataset.dec,
            reason,
          });
          showToast(`Solicitud ${res.request.id}: ${res.request.status}.`);
          await loadApprovals();
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    $("#auditTimeline").innerHTML = (state.approvals.audit_log || [])
      .map(
        (a) => `<div class="item-card">
          <div style="display:flex;justify-content:space-between;gap:8px;">
            <strong>${a.id} · ${a.event}</strong>
            <span class="mono-meta">${a.hash.slice(0, 12)}</span>
          </div>
          <div class="item-meta">${a.actor} · ${a.detail}</div>
        </div>`
      )
      .join("");
  }

  function renderPrograms() {
    $("#programsGrid").innerHTML = state.programs
      .map(
        (p) => `<div class="kpi-card">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${p.code}</strong>
            <span class="pill ${p.accounting_effect ? "pill-alert" : "pill-ok"}">${p.branch_mode}</span>
          </div>
          <div style="font-weight:700;margin:6px 0 4px;">${p.name}</div>
          <div class="item-meta">${p.description}</div>
          <div class="item-meta">Duración media: ${p.avg_duration_min} min · Omitir: ${p.skip_allowed ? "Permitido" : "Bloqueado"}</div>
        </div>`
      )
      .join("");
  }

  async function loadScenario(id) {
    state.currentScenarioId = id;
    state.evaluation = await apiGet(`/api/evaluate?scenario=${encodeURIComponent(id)}`);
    renderKillSwitch(state.evaluation.read_only_kill_switch);
    renderApertura();
    renderDiagnostico();
    renderCuadre();
  }

  async function loadApprovals() {
    state.approvals = await apiGet("/api/approvals");
    renderKillSwitch(state.approvals.read_only_kill_switch);
    renderApprovals();
    renderApertura();
    renderRemedies();
  }

  async function init() {
    $$(".nav-item").forEach((btn) => btn.addEventListener("click", () => switchView(btn.dataset.view)));
    $("#btnGoDiagnose").addEventListener("click", () => switchView("diagnostico"));

    $("#killSwitchBtn").addEventListener("click", async () => {
      try {
        const next = !state.approvals.read_only_kill_switch;
        await apiPost("/api/kill-switch", { enabled: next, actor: "operador_guardia" });
        showToast(next ? "Interruptor de solo lectura ACTIVADO." : "Modo asistido restaurado.");
        await loadApprovals();
      } catch (err) {
        showToast(err.message);
      }
    });

    const [scData, progData, remData, appData] = await Promise.all([
      apiGet("/api/scenarios"),
      apiGet("/api/programs"),
      apiGet("/api/remedies"),
      apiGet("/api/approvals"),
    ]);

    state.scenarios = scData.scenarios;
    state.programs = progData.programs;
    state.remedies = remData.templates;
    state.approvals = appData;

    const sel = $("#scenarioSelect");
    sel.innerHTML = state.scenarios
      .map((s) => `<option value="${s.id}">${s.id} · ${s.title}</option>`)
      .join("");
    sel.addEventListener("change", (e) => loadScenario(e.target.value));

    renderPrograms();
    renderRemedies();
    renderApprovals();
    await loadScenario(state.scenarios[0].id);
  }

  init().catch((err) => {
    console.error(err);
    showToast(`Error iniciando P09: ${err.message}`);
  });
})();
