'use strict';
/* Workflows (UI V2): read-only observability panels on top of the existing sequence builder.
   Reads GET /api/v2/workflows/receipts (signed obv4.1-wf receipts), GET /api/v2/automations (upcoming schedules,
   automations, diagnostics & inline traces), and GET /api/v2/skill_packs/suggest (proactive device suggestions).
   Uses textContent/createTextNode only; a textual list is always available; nothing here runs, grants or rolls back anything. */
(function (global) {
  function h(tag, props, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === 'class') n.className = v;
      else if (k === 'text') n.textContent = String(v);
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? '' : String(v));
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return n;
  }
  const NODE = { VERIFIED: ['Verified', 'ok'], EXECUTED: ['Sent · not verified', 'warn'], FAILED: ['Failed', 'bad'], BLOCKED: ['Blocked', 'bad'],
    INCONCLUSIVE: ['Unknown · not retried', 'warn'], SKIPPED: ['Skipped (a dependency did not succeed)', 'muted'], CANCELLED: ['Cancelled', 'muted'] };
  const STATUS_ORDER = ['VERIFIED', 'EXECUTED', 'FAILED', 'BLOCKED', 'INCONCLUSIVE', 'SKIPPED', 'CANCELLED'];
  const RUN = { COMPLETED: 'Completed', PARTIAL: 'Partly completed', FAILED: 'Failed', CANCELLED: 'Cancelled' };
  const TRIGGER_KIND = { schedule: 'schedule', sunrise: 'sunrise', sunset: 'sunset', cron: 'cron' };
  const SUGGEST_STATUS = { ready: ['ready', 'ok'], needs_choice: ['needs a choice', 'warn'], partial: ['partial', 'muted'] };
  let seq = 0;

  function fmtTime(iso) {
    if (!iso) return '—';
    return String(iso).replace('T', ' ').slice(0, 19);
  }

  function errText(e) {
    return e && e.message ? e.message : String(e || 'unavailable');
  }

  function statusClass(st) {
    const up = String(st || '').toUpperCase();
    if (up === 'VERIFIED' || up === 'COMPLETED' || up === 'OK' || up === 'SUCCESS') return 'ok';
    if (up === 'EXECUTED' || up === 'PARTIAL' || up === 'INCONCLUSIVE' || up === 'WARN') return 'warn';
    if (up === 'FAILED' || up === 'BLOCKED' || up === 'ERROR') return 'bad';
    return 'muted';
  }

  function fmtTrigger(tr) {
    if (tr === null || tr === undefined) return '';
    if (typeof tr === 'string') return tr;
    if (typeof tr === 'object') {
      const parts = [tr.kind || tr.type, tr.summary || tr.source || tr.event || tr.cron || tr.at].filter(Boolean);
      return parts.length ? parts.join(' · ') : JSON.stringify(tr);
    }
    return String(tr);
  }

  function fmtVerification(v) {
    if (v === null || v === undefined) return null;
    if (typeof v === 'boolean') return [v ? 'verified' : 'unverified', v ? 'ok' : 'warn'];
    if (typeof v === 'string') return [v, statusClass(v)];
    if (typeof v === 'object') {
      const state = v.status || (v.verified === true ? 'verified' : v.verified === false ? 'unverified' : '');
      const detail = v.detail || v.reason || v.message || '';
      const label = [state, detail].filter(Boolean).join(' · ') || JSON.stringify(v);
      const cls = v.verified === true ? 'ok' : v.verified === false ? 'warn' : statusClass(state);
      return [label, cls];
    }
    return [String(v), 'muted'];
  }

  function fmtRole(r) {
    if (typeof r === 'string') return r;
    if (r && typeof r === 'object') return String(r.role || r.name || r.label || r.id || JSON.stringify(r));
    return String(r);
  }

  function renderConditionResults(conds) {
    if (!conds) return null;
    const chips = [];
    if (Array.isArray(conds)) {
      for (const c of conds) {
        if (c && typeof c === 'object') {
          const name = c.name || c.id || c.condition || c.expr || 'condition';
          const res = c.passed !== undefined ? c.passed : (c.matched !== undefined ? c.matched : c.result);
          const cls = res === true ? 'ok' : res === false ? 'bad' : 'muted';
          const val = res === true ? 'pass' : res === false ? 'fail' : (res !== undefined ? String(res) : '');
          chips.push(h('span', { class: 'tag ' + cls, text: val ? `${name}: ${val}` : String(name) }));
        } else {
          chips.push(h('span', { class: 'tag muted', text: String(c) }));
        }
      }
    } else if (typeof conds === 'object') {
      for (const [k, v] of Object.entries(conds)) {
        const cls = v === true ? 'ok' : v === false ? 'bad' : 'muted';
        chips.push(h('span', { class: 'tag ' + cls, text: `${k}: ${v === true ? 'pass' : v === false ? 'fail' : String(v)}` }));
      }
    }
    if (!chips.length) return null;
    return h('div', { class: 'wf-trace-conditions' }, h('small', { class: 'muted', text: 'Conditions: ' }), ...chips);
  }

  function renderTrace(t) {
    const trig = fmtTrigger(t.trigger);
    const ts = t.started_at || t.ran_at || t.timestamp;
    const steps = Array.isArray(t.steps) ? t.steps : [];
    const stepList = steps.length ? h('ol', { class: 'wf-trace-steps', 'aria-label': 'Trace steps' }, ...steps.map((s, idx) => {
      const label = (s && (s.step_id || s.node_id || s.name || s.action || s.id)) || ('step ' + (idx + 1));
      const ver = s ? fmtVerification(s.verification) : null;
      const hasDur = s && s.duration_ms !== undefined && s.duration_ms !== null;
      return h('li', { class: 'wf-trace-step' },
        h('strong', { text: String(label) }),
        s && s.status ? h('span', { class: 'tag ' + statusClass(s.status), text: String(s.status) }) : null,
        hasDur ? h('span', { class: 'tag muted', text: `${s.duration_ms} ms` }) : null,
        ver ? h('span', { class: 'tag ' + ver[1], text: 'verify: ' + ver[0] }) : null,
        s && s.error ? h('small', { class: 'bad', text: ' — ' + (typeof s.error === 'string' ? s.error : JSON.stringify(s.error)) }) : null
      );
    })) : null;
    return h('li', { class: 'wf-trace' },
      h('div', { class: 'wf-trace-head' },
        h('strong', { text: String(t.run_id || t.id || 'trace') }),
        t.status ? h('span', { class: 'tag ' + statusClass(t.status), text: String(t.status) }) : null,
        trig ? h('span', { class: 'tag muted', text: 'trigger: ' + trig }) : null,
        ts ? h('small', { class: 'muted', text: fmtTime(ts) }) : null
      ),
      renderConditionResults(t.condition_results),
      stepList,
      t.error ? h('pre', { class: 'wf-trace-error', text: typeof t.error === 'string' ? t.error : JSON.stringify(t.error, null, 1) }) : null
    );
  }

  async function loadReceipts(mine, runs) {
    let receipts = [];
    try {
      const data = await request('/api/v2/workflows/receipts');   // eslint-disable-line no-undef
      receipts = (data && Array.isArray(data.receipts)) ? data.receipts : [];
    } catch (e) {
      if (mine === seq) runs.append(h('p', { class: 'muted', text: 'Workflow receipts unavailable: ' + errText(e) }));
      return;
    }
    if (mine !== seq) return;
    if (!receipts.length) {
      runs.append(h('p', { class: 'muted', text: 'No multi-device workflow has run in this session. A workflow is a plan proposed by the AI (obv4.1-wf) that you sign once; each step keeps its own device permission.' }));
      return;
    }
    const counts = Object.fromEntries(STATUS_ORDER.map(s => [s, 0]));
    for (const r of receipts) {
      for (const n of (r.nodes || [])) {
        if (n && Object.prototype.hasOwnProperty.call(counts, n.status)) counts[n.status] += 1;
      }
    }
    const summaryBar = h('div', { class: 'wf-status-summary', role: 'status', 'aria-label': 'Workflow node status summary' },
      ...STATUS_ORDER.map(st => {
        const [word, cls] = NODE[st];
        const count = counts[st];
        return h('span', { class: 'tag ' + (count > 0 ? cls : 'muted'), 'data-status': st, title: word, text: `${st}: ${count}` });
      })
    );
    const ol = h('ol', { class: 'wf-runs' });
    for (const r of receipts.slice().reverse()) {
      const nodes = h('ol', { class: 'wf-nodes', 'aria-label': 'Steps' }, ...(r.nodes || []).map(n => {
        const [word, cls] = NODE[n.status] || [n.status, 'muted'];
        return h('li', { class: 'wf-node ' + cls }, h('strong', { text: n.node_id }), ' · ', word, n.error ? h('small', { text: ' — ' + String(n.error).slice(0, 120) }) : null);
      }));
      const nodeErrors = (r.nodes || []).filter(n => n && n.error);
      const details = h('details', {},
        h('summary', { text: 'Technical details' }),
        h('pre', { text: JSON.stringify({
          operation_id: r.operation_id,
          workflow_hash: r.workflow_hash,
          wgrant_id: r.wgrant_id,
          signature: r.signature,
          ...(r.scope ? { scope: r.scope } : {}),
          ...(r.principal ? { principal: r.principal } : {})
        }, null, 1) }),
        nodeErrors.length ? h('div', { class: 'wf-node-errors' },
          h('strong', { text: 'Full node errors' }),
          ...nodeErrors.map(n => h('div', { class: 'wf-node-error' },
            h('small', { class: 'muted', text: n.node_id }),
            h('pre', { class: 'wf-error-full', text: String(n.error) })
          ))
        ) : null
      );
      ol.append(h('li', { class: 'wf-run' },
        h('div', { class: 'wf-run-head' },
          h('strong', { text: r.workflow_id }),
          h('span', { class: 'tag ' + (r.status === 'COMPLETED' ? 'ok' : r.status === 'PARTIAL' ? 'warn' : r.status === 'FAILED' ? 'bad' : 'muted'), text: RUN[r.status] || r.status }),
          r.scope ? h('span', { class: 'tag muted', text: 'scope: ' + r.scope }) : null,
          r.principal ? h('span', { class: 'tag muted', text: 'principal: ' + r.principal }) : null,
          h('small', { class: 'muted', text: `${fmtTime(r.started_at)} · ${(r.nodes || []).length} step(s)` })
        ),
        nodes,
        details
      ));
    }
    runs.append(summaryBar, ol, h('p', { class: 'muted small', text: 'No atomic rollback is implied: a step is restored only where its own receipt proves the previous state.' }));
  }

  async function loadAutomations(mine, upcomingPanel, automationsPanel) {
    let data = null;
    try {
      data = await request('/api/v2/automations');   // eslint-disable-line no-undef
    } catch (e) {
      if (mine === seq) {
        const msg = 'Automation schedules and traces unavailable: ' + errText(e);
        upcomingPanel.append(h('p', { class: 'muted', text: msg }));
        automationsPanel.append(h('p', { class: 'muted', text: msg }));
      }
      return;
    }
    if (mine !== seq) return;
    data = data && typeof data === 'object' ? data : {};

    const upcoming = (Array.isArray(data.upcoming) ? data.upcoming : []).slice(0, 5);
    if (!upcoming.length) {
      upcomingPanel.append(h('p', { class: 'muted', text: 'No upcoming scheduled runs.' }));
    } else {
      upcomingPanel.append(h('ol', { class: 'wf-upcoming' }, ...upcoming.map(u => {
        const name = u.name || u.automation_name || u.title || u.automation_id || u.id || 'Automation';
        const id = u.automation_id || u.id;
        const rawKind = u.trigger_kind || u.trigger_type || (u.trigger && (u.trigger.kind || u.trigger.type)) || u.kind || 'schedule';
        const kind = TRIGGER_KIND[rawKind] || String(rawKind);
        const tz = u.timezone || u.tz || '';
        return h('li', { class: 'wf-upcoming-item' },
          h('div', { class: 'wf-upcoming-head' },
            h('strong', { text: String(name) }),
            id && id !== name ? h('small', { class: 'muted', text: ` (${id})` }) : null,
            h('span', { class: 'tag', text: kind }),
            u.scope ? h('span', { class: 'tag muted', text: 'scope: ' + u.scope }) : null
          ),
          h('small', { class: 'muted', text: fmtTime(u.next_run_iso) + (tz ? ' · ' + tz : '') })
        );
      })));
    }

    const automations = Array.isArray(data.automations) ? data.automations : (Array.isArray(data.items) ? data.items : []);
    const topTraces = Array.isArray(data.traces) ? data.traces : [];
    const autoIds = new Set(automations.map(a => a && (a.id || a.automation_id)).filter(Boolean));
    const tracesByAuto = new Map();
    const unmatchedTraces = [];
    for (const t of topTraces) {
      const aid = t && (t.automation_id || t.workflow_id);
      if (aid && autoIds.has(aid)) {
        if (!tracesByAuto.has(aid)) tracesByAuto.set(aid, []);
        tracesByAuto.get(aid).push(t);
      } else if (t) {
        unmatchedTraces.push(t);
      }
    }

    if (!automations.length && !unmatchedTraces.length) {
      automationsPanel.append(h('p', { class: 'muted', text: 'No automations configured yet.' }));
      return;
    }
    if (automations.length) {
      automationsPanel.append(h('ol', { class: 'wf-automations' }, ...automations.map(a => {
        const aid = a.id || a.automation_id || '';
        const title = a.name || a.title || aid || 'Automation';
        const draftErrors = Array.isArray(a.draft_errors) ? a.draft_errors : (a.draft_errors ? [a.draft_errors] : []);
        const traces = Array.isArray(a.traces) ? a.traces : (tracesByAuto.get(aid) || []);
        return h('li', { class: 'wf-automation' },
          h('div', { class: 'wf-automation-head' },
            h('strong', { text: String(title) }),
            aid && aid !== title ? h('small', { class: 'muted', text: ` (${aid})` }) : null,
            typeof a.enabled === 'boolean' ? h('span', { class: 'tag ' + (a.enabled ? 'ok' : 'muted'), text: a.enabled ? 'enabled' : 'disabled' }) : null,
            a.paused ? h('span', { class: 'tag warn', text: 'paused' }) : null,
            a.favorite ? h('span', { class: 'tag ok', text: 'favorite' }) : null,
            a.scope ? h('span', { class: 'tag muted', text: 'scope: ' + a.scope }) : null,
            a.source ? h('span', { class: 'tag muted', text: 'source: ' + a.source }) : null,
            draftErrors.length ? h('span', { class: 'tag bad', text: `${draftErrors.length} draft error(s)` }) : null
          ),
          draftErrors.length ? h('details', { class: 'wf-draft-errors' },
            h('summary', { text: `Draft error details (${draftErrors.length})` }),
            h('ul', { class: 'wf-error-list' }, ...draftErrors.map(err =>
              h('li', { text: typeof err === 'string' ? err : (err && err.message ? err.message : JSON.stringify(err)) })
            ))
          ) : null,
          traces.length
            ? h('ol', { class: 'wf-traces', 'aria-label': 'Latest inline traces' }, ...traces.map(renderTrace))
            : h('p', { class: 'muted small', text: 'No inline traces recorded yet.' })
        );
      })));
    }
    if (unmatchedTraces.length) {
      automationsPanel.append(h('div', { class: 'wf-traces-extra' },
        h('h3', { text: 'Recent traces' }),
        h('ol', { class: 'wf-traces', 'aria-label': 'Recent traces' }, ...unmatchedTraces.map(renderTrace))
      ));
    }
  }

  async function loadSuggestions(mine, suggestPanel) {
    let data = null;
    try {
      data = await request('/api/v2/skill_packs/suggest' + (global.OBI18N && global.OBI18N.lang === 'fr' ? '?lang=fr' : ''));   // eslint-disable-line no-undef
    } catch (e) {
      if (mine === seq) suggestPanel.append(h('p', { class: 'muted', text: 'Automation suggestions unavailable: ' + errText(e) }));
      return;
    }
    if (mine !== seq) return;
    const suggestions = Array.isArray(data && data.suggestions) ? data.suggestions : (Array.isArray(data) ? data : []);
    if (!suggestions.length) {
      suggestPanel.append(h('p', { class: 'muted', text: 'No suggested automations for your current devices.' }));
      return;
    }
    suggestPanel.append(h('ul', { class: 'wf-suggestions' }, ...suggestions.map(s => {
      const [stText, stCls] = SUGGEST_STATUS[s.status] || [String(s.status || 'unknown'), 'muted'];
      const pack = s.summary && typeof s.summary === 'object' ? s.summary : {};   // the API sends the pack summary object
      const title = s.title || s.name || pack.title || s.pack_id || s.id || 'Suggested automation';
      const summary = typeof s.summary === 'string' ? s.summary : (pack.description || s.description || '');
      const matched = Array.isArray(s.matched_roles) ? s.matched_roles : (s.roles && Array.isArray(s.roles.matched) ? s.roles.matched : []);
      const missing = Array.isArray(s.missing_roles) ? s.missing_roles : (s.roles && Array.isArray(s.roles.missing) ? s.roles.missing : []);
      const prompt = s.studio_prompt || s.prompt || s.title || s.pack_id || '';
      const href = prompt ? '#/studio/' + encodeURIComponent(prompt) : '#/studio/';
      return h('li', { class: 'wf-suggestion' },
        h('div', { class: 'wf-suggestion-head' },
          h('strong', { text: String(title) }),
          h('span', { class: 'tag ' + stCls, 'data-status': s.status || '', text: stText })
        ),
        summary ? h('p', { class: 'muted', text: summary }) : null,
        matched.length ? h('div', { class: 'wf-roles' },
          h('small', { class: 'muted', text: 'Matched roles: ' }),
          ...matched.map(r => h('span', { class: 'tag ok', text: fmtRole(r) }))
        ) : null,
        missing.length ? h('div', { class: 'wf-roles' },
          h('small', { class: 'muted', text: 'Missing roles: ' }),
          ...missing.map(r => h('span', { class: 'tag warn', text: fmtRole(r) }))
        ) : null,
        h('a', { class: 'wf-suggest-link', href, text: 'Open in Studio →' })
      );
    })));
  }

  async function render() {
    const box = document.getElementById('wf-v2');
    if (!box) return;
    const mine = ++seq;
    const intro = h('div', { class: 'wf-tasks' },
      h('a', { class: 'task-card', href: '#/studio/' + encodeURIComponent('Put my TV volume controls on my watch') },
        h('strong', { text: 'Watch button → TV volume' }), h('small', { text: 'Put real controls on a paired Companion. Preview, approve, then each press runs once.' }), h('span', { class: 'tag ok', text: 'available · Studio' })),
      h('a', { class: 'task-card', href: '#/home' }, h('strong', { text: 'Ask for a one-off action' }), h('small', { text: 'Type a request; you see the plan and approve it before anything runs.' }), h('span', { class: 'tag ok', text: 'available · Ask' })));
    const runs = h('section', { class: 'panel', 'aria-labelledby': 'wf-runs-title' },
      h('div', { class: 'panel-head' }, h('h2', { id: 'wf-runs-title', text: 'Multi-device workflow runs' }), h('span', { class: 'tag', text: 'signed receipts' })));
    const upcomingPanel = h('section', { class: 'panel', 'aria-labelledby': 'wf-upcoming-title' },
      h('div', { class: 'panel-head' }, h('h2', { id: 'wf-upcoming-title', text: 'Upcoming runs' }), h('span', { class: 'tag', text: 'next 5' })));
    const automationsPanel = h('section', { class: 'panel', 'aria-labelledby': 'wf-automations-title' },
      h('div', { class: 'panel-head' }, h('h2', { id: 'wf-automations-title', text: 'Automations & inline logs' }), h('span', { class: 'tag', text: 'read-only' })));
    const suggestPanel = h('section', { class: 'panel', 'aria-labelledby': 'wf-suggest-title' },
      h('div', { class: 'panel-head' }, h('h2', { id: 'wf-suggest-title', text: 'Suggested automations for your devices' }), h('span', { class: 'tag', text: 'skill packs' })));
    box.replaceChildren(intro, runs, upcomingPanel, automationsPanel, suggestPanel);
    await Promise.all([
      loadReceipts(mine, runs),
      loadAutomations(mine, upcomingPanel, automationsPanel),
      loadSuggestions(mine, suggestPanel)
    ]);
  }
  global.OBViews = global.OBViews || {};
  global.OBViews.workflows = { render };
})(window);
