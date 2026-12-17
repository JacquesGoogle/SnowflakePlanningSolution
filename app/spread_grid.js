// Module B (Exercise 2) report grid: net sales €k by country x month, Full year column, Total row.
// Streamlit Custom Component v2 (ADR-0010), vanilla JS, same pattern as frc_grid.js.
// data: { months:[{key,label}], countries:[{id,name}], report:{countryId|'TOTAL':{monthKey|'FY': €}},
//         ack_seq, error, last:{seq, kind, spread_id, tie_out, target, new_total, server_ms, call_ms, cells_changed,
//         cells_in_slice, method_used, label}|null, undo_id }
// Emits 'spread' = {country, month (key or 'FY'), value (whole €), seq} and 'undo' = {spread_id, seq}.
// Only country-month and country full-year cells are editable; the Total row is derived (ADR-0003, ADR-0012).
// The browser scales the edited row, its Full year and the Total row at once (preview); SP_SPREAD is
// authoritative and the grid redraws from the report it returns (agents.md section 7.5).

const fmtK = v => (v === null || v === undefined || Number.isNaN(v)) ? '' : Math.round(v / 1000).toLocaleString('en-GB');
const fmtE = v => Math.round(v).toLocaleString('en-GB');
const clone = o => JSON.parse(JSON.stringify(o));
const esc = t => String(t ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let root = parentElement.querySelector('.spg');
  if (!root) {
    root = document.createElement('div');
    root.className = 'spg';
    parentElement.appendChild(root);
    root.__s = { rep: null, sel: { r: 0, c: 12 }, seq: 0, pending: 0, sentAt: 0, changed: new Set(), msg: '', status: '',
                 edit: null, rt: null, lr: null, kind: null, snap: {}, before: {} };
  }
  const S = root.__s;
  S.emit = setTriggerValue;
  S.data = data;
  S.cols = [...data.months.map(m => m.key), 'FY'];
  S.rows = [...data.countries.map(c => c.id), 'TOTAL'];

  // Adopt server data unless a local edit is still in flight (data.ack_seq < S.seq).
  if (!(S.pending > 0 && data.ack_seq < S.seq)) {
    if (S.pending > 0) { S.rt = Math.round(performance.now() - S.sentAt); S.pending = 0; }
    S.rep = data.report;
    const last = data.last;
    if (last && last.kind === 'spread' && S.snap[last.seq]) { S.before[last.spread_id] = S.snap[last.seq]; }
    if (data.error) { S.msg = data.error; S.status = 'err'; S.changed = new Set(); }
    else if (data.ack_seq > 0) { S.msg = ''; S.status = 'ok'; }
  }
  render(root);

  if (!root.__bound) {
    root.__bound = true;
    root.tabIndex = 0;
    root.addEventListener('keydown', (e) => onKey(e, root));
    root.addEventListener('mousedown', (e) => {
      const td = e.target.closest('td[data-r]');
      if (td && e.target.tagName !== 'INPUT') {
        if (root.__s.edit) commit(root, null);
        root.__s.sel = { r: +td.dataset.r, c: +td.dataset.c };
        root.__s.edit = null; paintSel(root);
      }
    });
    root.addEventListener('dblclick', (e) => { if (e.target.closest('td[data-r]')) beginEdit(root, null); });
    root.addEventListener('click', (e) => { if (e.target.closest('button.spg-undo')) undo(root); });
  }
  return () => {};
}

function badge(S) {
  if (S.pending > 0) return '<span class="spg-badge busy">' + (S.kind === 'undo' ? 'Undoing...' : 'Spreading...') + '</span>';
  if (S.status === 'err') return '<span class="spg-badge err">Not saved</span>';
  if (S.status === 'ok') return '<span class="spg-badge ok">Confirmed by Snowflake</span>';
  return '<span class="spg-badge">Ready</span>';
}

function render(root) {
  const S = root.__s, d = S.data, last = d.last;
  let h = '<div class="spg-bar">' + badge(S);
  if (last && S.pending === 0 && !d.error) {
    if (last.kind === 'spread') {
      h += '<span class="spg-badge ' + (last.tie_out ? 'ok' : 'err') + '" title="Leaves under the slice sum exactly to the typed target">' +
        (last.tie_out ? 'Tie-out exact: ' : 'Tie-out FAILED: ') + esc(last.label) + ' = &euro;' + fmtE(last.new_total) +
        (last.tie_out ? '' : ' vs &euro;' + fmtE(last.target)) + '</span>';
    } else {
      h += '<span class="spg-badge ok">Undone spread ' + last.spread_id + ': ' + fmtE(last.cells_restored) + ' cells restored</span>';
    }
  }
  h += '<button class="spg-undo"' + (d.undo_id && S.pending === 0 ? '' : ' disabled') + ' title="Undo your last spread">' +
       'Undo last spread' + (d.undo_id ? ' (' + d.undo_id + ')' : '') + '</button></div>';
  h += '<div class="spg-times">' + times(S, last) + '</div>';
  h += '<table class="spg-t"><tr><th>Net sales, &euro;k</th>' + d.months.map(m => '<th>' + m.label + '</th>').join('') +
       '<th>Full year</th></tr>';
  S.rows.forEach((cid, r) => {
    const total = cid === 'TOTAL';
    const name = total ? 'Total' : esc(d.countries[r].name);
    h += '<tr' + (total ? ' class="total"' : '') + '><td class="lbl">' + name + '</td>';
    S.cols.forEach((col, c) => {
      const v = S.rep && S.rep[cid] ? S.rep[cid][col] : null;
      let cls = total ? 'tot' : 'input';
      if (col === 'FY') cls += ' fy';
      if (S.changed.has(cid + '|' + col)) cls += (S.changed.typed === cid + '|' + col ? ' typed' : ' changed');
      h += '<td data-r="' + r + '" data-c="' + c + '" class="' + cls + '">' + fmtK(v) + '</td>';
    });
    h += '</tr>';
  });
  h += '</table><div class="spg-msg">' + esc(S.msg) + '</div>';
  root.innerHTML = h;
  paintSel(root);
  if (S.edit) beginEdit(root, S.edit.text);
}

function times(S, last) {
  const parts = [];
  if (S.lr != null) parts.push('Screen update: ' + S.lr + ' ms');
  if (S.pending > 0) parts.push('waiting for Snowflake...');
  else if (S.rt != null) parts.push('confirmed on screen: ' + (S.rt / 1000).toFixed(2) + ' s');
  if (last && S.pending === 0) {
    parts.push('Snowflake call ' + (last.call_ms / 1000).toFixed(2) + ' s (procedure ' + last.server_ms + ' ms)');
    if (last.kind === 'spread') parts.push(fmtE(last.cells_changed) + ' of ' + fmtE(last.cells_in_slice) + ' cells changed, ' + esc(last.method_used));
  }
  return parts.join(' &middot; ');
}

function cellEl(root, r, c) { return root.querySelector('td[data-r="' + r + '"][data-c="' + c + '"]'); }
function paintSel(root) {
  const S = root.__s;
  root.querySelectorAll('td.sel').forEach(e => e.classList.remove('sel'));
  const el = cellEl(root, S.sel.r, S.sel.c);
  if (el) el.classList.add('sel');
}

function refuse(root, text) {
  const S = root.__s;
  S.msg = text; S.status = 'err';
  const m = root.querySelector('.spg-msg'); if (m) m.textContent = text;
  const b = root.querySelector('.spg-badge'); if (b) { b.className = 'spg-badge err'; b.textContent = 'Refused'; }
}

function beginEdit(root, initial) {
  const S = root.__s;
  const { r, c } = S.sel;
  if (S.rows[r] === 'TOTAL') { refuse(root, 'Total row cells are the sum of the countries and cannot be edited.'); return; }
  if (S.pending > 0) { refuse(root, 'Wait for Snowflake to confirm the previous spread.'); return; }
  const el = cellEl(root, r, c);
  const cur = S.rep[S.rows[r]][S.cols[c]];
  const text = initial != null ? initial : String(Math.round(cur / 1000));
  el.innerHTML = '<input value="' + text.replace(/[^0-9.,\-]/g, '') + '">';
  const inp = el.querySelector('input');
  S.edit = { text };
  inp.focus();
  if (initial == null) inp.select(); else inp.setSelectionRange(text.length, text.length);
  inp.addEventListener('input', () => { S.edit = { text: inp.value }; });
}

function parseK(text) {
  const t = String(text).trim().replace(/,/g, '');
  if (t === '' || !/^-?\d*\.?\d*$/.test(t) || Number.isNaN(Number(t))) return { err: 'Enter a number in €k' };
  const n = Number(t);
  if (n < 0) return { err: 'Net sales cannot be negative' };
  if (n > 1e9) return { err: 'Value too large' };
  return { v: Math.round(n * 1000) };   // €k typed -> exact whole € target (ADR-0012 §5)
}

function commit(root, move) {
  const S = root.__s;
  if (!S.edit) return;
  const { r, c } = S.sel;
  const el = cellEl(root, r, c);
  const inp = el && el.querySelector('input');
  const text = inp ? inp.value : S.edit.text;
  S.edit = null;
  const p = parseK(text);
  if (p.err) { render(root); refuse(root, p.err + ' - nothing changed.'); return; }
  const cid = S.rows[r], col = S.cols[c];
  const old = S.rep[cid][col];
  if (p.v === old) { render(root); return; }

  // Instant preview: scale the row, its Full year and the Total row. Snowflake confirms and replaces it.
  const t0 = performance.now();
  const next = clone(S.rep);
  const changed = new Set();
  const months = S.cols.slice(0, -1);
  if (col === 'FY') {
    const oldFY = S.rep[cid].FY;
    months.forEach(m => {
      const nv = oldFY > 0 ? S.rep[cid][m] * p.v / oldFY : p.v / months.length;  // zero base: engine uses LY or even
      next[cid][m] = nv; next.TOTAL[m] += nv - S.rep[cid][m];
      changed.add(cid + '|' + m); changed.add('TOTAL|' + m);
    });
    next[cid].FY = p.v;
  } else {
    next[cid][col] = p.v; next[cid].FY += p.v - old; next.TOTAL[col] += p.v - old;
    changed.add('TOTAL|' + col); changed.add(cid + '|FY');
  }
  next.TOTAL.FY += p.v - old;
  changed.add(cid + '|' + col); changed.add('TOTAL|FY');
  changed.typed = cid + '|' + col;
  S.seq += 1; S.snap[S.seq] = S.rep;
  S.rep = next; S.changed = changed; S.kind = 'spread';
  S.pending += 1; S.sentAt = performance.now(); S.msg = ''; S.status = ''; S.rt = null;
  render(root);
  S.lr = Math.round(performance.now() - t0);
  const tm = root.querySelector('.spg-times'); if (tm) tm.innerHTML = times(S, null);
  S.emit('spread', { country: cid, month: col, value: p.v, seq: S.seq });
  if (move) moveSel(root, move);
}

function undo(root) {
  const S = root.__s, id = S.data.undo_id;
  if (!id || S.pending > 0) return;
  const t0 = performance.now();
  // Preview: the report as it was before this planner's spread (exact unless someone else spread since).
  const prev = S.before[id];
  const changed = new Set();
  if (prev) {
    S.rows.forEach(rid => S.cols.forEach(col => {
      if (fmtK(prev[rid][col]) !== fmtK(S.rep[rid][col])) changed.add(rid + '|' + col);
    }));
    S.rep = prev;
  }
  S.changed = changed; S.kind = 'undo';
  S.seq += 1; S.pending += 1; S.sentAt = performance.now(); S.msg = ''; S.status = ''; S.rt = null;
  render(root);
  S.lr = Math.round(performance.now() - t0);
  const tm = root.querySelector('.spg-times'); if (tm) tm.innerHTML = times(S, null);
  S.emit('undo', { spread_id: id, seq: S.seq });
}

function moveSel(root, move) {
  const S = root.__s;
  let { r, c } = S.sel;
  if (move === 'down') r++;
  if (move === 'up') r--;
  if (move === 'right') c++;
  if (move === 'left') c--;
  if (r < 0 || r >= S.rows.length || c < 0 || c >= S.cols.length) return;
  S.sel = { r, c };
  paintSel(root);
}

function onKey(e, root) {
  const S = root.__s;
  if (S.edit) {
    if (e.key === 'Enter') { e.preventDefault(); commit(root, e.shiftKey ? 'up' : 'down'); }
    else if (e.key === 'Tab') { e.preventDefault(); commit(root, e.shiftKey ? 'left' : 'right'); }
    else if (e.key === 'Escape') { e.preventDefault(); S.edit = null; render(root); root.focus(); }
    return;
  }
  const nav = { ArrowDown: 'down', ArrowUp: 'up', ArrowLeft: 'left', ArrowRight: 'right', Tab: e.shiftKey ? 'left' : 'right', Enter: 'down' };
  if (nav[e.key]) { e.preventDefault(); moveSel(root, nav[e.key]); return; }
  if (e.key === 'F2') { e.preventDefault(); beginEdit(root, null); return; }
  if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); beginEdit(root, e.key); return; }
  if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); beginEdit(root, ''); }
}
