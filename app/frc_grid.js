// Exercise 1 report grid: Streamlit Custom Component v2 (ADR-0010). Vanilla JS, no external libraries.
// data: { months:[{key,label}], cells:{monthKey|'Total':{line:value}}, ack_seq, error, server_ms }
// Emits trigger 'edit' = { month, line, value, seq }. frcCalc() (frc_calc.js) is concatenated above this file.

const ROWS = [
  { sec: 'BACKORDER' },
  { k: 'total_bo', l: 'Total BO', f: 'int', openingActual: true },
  { k: 'pct_blocked_bo', l: '% blocked BO', f: 'pct', input: true },
  { k: 'free_bo', l: 'Free BO', f: 'int' },
  { k: 'pct_bor', l: '% BOR', f: 'pct', input: true },
  { k: 'free_bo_shipped', l: 'Free BO shipped', f: 'int' },
  { sec: 'ORDER BY DELIVERY DATE' },
  { k: 'total_o', l: 'Total O by delivery date', f: 'int', input: true },
  { k: 'pct_blocked_o', l: '% blocked O', f: 'pct', input: true },
  { k: 'free_o_req', l: 'Free O requested in the month', f: 'int' },
  { k: 'pct_delper', l: '% DELPER', f: 'pct', input: true },
  { k: 'free_o_shipped', l: 'Free O shipped', f: 'int' },
  { k: 'tot_shipped', l: 'TOT shipped (BO + O)', f: 'int' },
  { sec: 'NET SALES' },
  { k: 'price', l: 'Price (net of discounts)', f: 'price', input: true },
  { k: 'gross', l: 'Gross turnover', f: 'int' },
  { k: 'pct_returns', l: '% Returns', f: 'pct', input: true },
  { k: 'returns', l: 'Returns', f: 'int' },
  { k: 'markdown', l: 'Markdown', f: 'int', input: true },
  { k: 'net_turnover', l: 'Net turnover', f: 'int' },
  { k: 'pct_bonus', l: '% End year bonus', f: 'pct', input: true },
  { k: 'net_sales', l: 'Net sales', f: 'int', bold: true },
];
const INPUT_KEYS = ROWS.filter(r => r.input).map(r => r.k);

function fmt(v, f) {
  if (v === null || v === undefined || Number.isNaN(v)) return '';
  if (f === 'pct') return Number((v * 100).toFixed(1)) + '%';
  if (f === 'price') return v.toLocaleString('en-GB', { maximumFractionDigits: 2 });
  return Math.round(v).toLocaleString('en-GB');
}

function parseInput(row, text) {
  const t = String(text).trim().replace(/,/g, '').replace(/%$/, '');
  if (t === '' || Number.isNaN(Number(t))) return { err: 'Enter a number' };
  const n = Number(t);
  if (row.f === 'pct') {
    if (n < 0 || n > 100) return { err: 'Percentages must be between 0% and 100%' };
    return { v: n / 100 };
  }
  if (n < 0) return { err: 'Value cannot be negative' };
  return { v: n };
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let root = parentElement.querySelector('.frc');
  if (!root) {
    root = document.createElement('div');
    root.className = 'frc';
    parentElement.appendChild(root);
    root.__s = { cells: null, sel: { r: 1, m: 0 }, seq: 0, pending: 0, sentAt: 0, changed: new Set(), msg: '', status: '', edit: null, rt: null };
  }
  const S = root.__s;
  S.emit = setTriggerValue;
  const months = data.months.map(m => m.key);
  S.months = months;

  // Adopt server data unless a local edit is still in flight (data.ack_seq < S.seq).
  if (!(S.pending > 0 && data.ack_seq < S.seq)) {
    if (S.pending > 0) { S.rt = Math.round(performance.now() - S.sentAt); S.pending = 0; }
    S.cells = data.cells;
    if (data.error) { S.msg = data.error; S.status = 'err'; S.changed = new Set(); }
    else if (data.ack_seq > 0) { S.msg = ''; S.status = 'ok'; }
  }
  S.data = data;
  render(root, S, data);

  if (!root.__bound) {
    root.__bound = true;
    root.tabIndex = 0;
    root.addEventListener('keydown', (e) => onKey(e, root));
    root.addEventListener('mousedown', (e) => {
      const td = e.target.closest('td[data-r]');
      if (td && !(e.target.tagName === 'INPUT')) {
        if (S.edit) commit(root, null);
        S.sel = { r: +td.dataset.r, m: +td.dataset.m };
        S.edit = null; paintSel(root);
      }
    });
    root.addEventListener('dblclick', (e) => {
      const td = e.target.closest('td[data-r]');
      if (td) beginEdit(root, null);
    });
  }
  return () => {};
}

function render(root, S, data) {
  const months = data.months;
  let h = '<div class="frc-bar"><span class="frc-badge ' + (S.pending > 0 ? 'busy' : S.status) + '">' +
    (S.pending > 0 ? 'Saving...' : S.status === 'err' ? 'Not saved' : S.status === 'ok' ? 'Saved' : 'Ready') + '</span>' +
    '<span>' + (S.rt != null ? 'Edit to confirmed: ' + (S.rt / 1000).toFixed(2) + ' s' : '') +
    (S.lr != null ? ' &middot; screen update: ' + S.lr + ' ms' : '') + '</span>' +
    '<span class="frc-legend"><span style="background:#fed7aa">Input</span><span style="background:#d1d5db">Actual</span>' +
    '<span style="background:#bfdbfe">Recalculated</span><span>Locked</span></span></div>';
  h += '<table class="frc-t"><tr><th>Line</th>' + months.map(m => '<th>' + m.label + '</th>').join('') + '<th>Total</th></tr>';
  ROWS.forEach((row, r) => {
    if (row.sec) { h += '<tr class="sec"><td colspan="' + (months.length + 2) + '">' + row.sec + '</td></tr>'; return; }
    h += '<tr><td class="lbl"' + (row.bold ? ' style="font-weight:700"' : '') + '>' + row.l + '</td>';
    months.forEach((m, mi) => {
      const v = S.cells && S.cells[m.key] ? S.cells[m.key][row.k] : null;
      const actual = row.openingActual && mi === 0;
      let cls = actual ? 'actual' : row.input ? 'input' : 'calc';
      if (S.changed.has(m.key + '|' + row.k)) cls += ' changed';
      h += '<td data-r="' + r + '" data-m="' + mi + '" class="' + cls + '"' + (row.bold ? ' style="font-weight:700"' : '') + '>' + fmt(v, row.f) + '</td>';
    });
    const tv = S.cells && S.cells.Total ? S.cells.Total[row.k] : null;
    h += '<td data-r="' + r + '" data-m="' + months.length + '" class="tot">' + fmt(tv, row.f) + '</td></tr>';
  });
  h += '</table><div class="frc-msg">' + (S.msg || '') + '</div>';
  root.innerHTML = h;
  paintSel(root);
  if (S.edit) beginEdit(root, S.edit.text);
}

function cellEl(root, r, m) { return root.querySelector('td[data-r="' + r + '"][data-m="' + m + '"]'); }
function paintSel(root) {
  const S = root.__s;
  root.querySelectorAll('td.sel').forEach(e => e.classList.remove('sel'));
  const el = cellEl(root, S.sel.r, S.sel.m);
  if (el) el.classList.add('sel');
}

function isEditable(S, r, m) {
  const row = ROWS[r];
  if (!row || !row.input) return false;
  return m < S.months.length;
}

function beginEdit(root, initial) {
  const S = root.__s;
  const { r, m } = S.sel;
  const row = ROWS[r];
  if (!row || row.sec) return;
  if (!isEditable(S, r, m)) {
    const col = m >= S.months.length ? 'Total column' : (row.openingActual && m === 0 ? 'Opening actual' : 'Calculated');
    S.msg = col + ' cells are locked and cannot be edited.';
    S.status = 'err';
    flashMsg(root, S);
    return;
  }
  const el = cellEl(root, r, m);
  const cur = S.cells[S.months[m]][row.k];
  const text = initial != null ? initial : (row.f === 'pct' ? String(Number((cur * 100).toFixed(4))) : String(cur));
  el.innerHTML = '<input value="' + text.replace(/"/g, '') + '">';
  const inp = el.querySelector('input');
  S.edit = { text };
  inp.focus();
  if (initial == null) inp.select(); else inp.setSelectionRange(text.length, text.length);
  inp.addEventListener('input', () => { S.edit = { text: inp.value }; });
}

function flashMsg(root, S) {
  const el = root.querySelector('.frc-msg');
  if (el) el.textContent = S.msg;
  const b = root.querySelector('.frc-badge');
  if (b) { b.className = 'frc-badge err'; b.textContent = 'Refused'; }
}

function commit(root, move) {
  const S = root.__s;
  if (!S.edit) return;
  const { r, m } = S.sel;
  const row = ROWS[r];
  const el = cellEl(root, r, m);
  const inp = el && el.querySelector('input');
  const text = inp ? inp.value : S.edit.text;
  S.edit = null;
  const p = parseInput(row, text);
  if (p.err) {
    S.msg = p.err + ' - nothing changed.'; S.status = 'err';
    render(root, S, S.data); flashMsg(root, S);
    return;
  }
  const mk = S.months[m];
  const old = S.cells[mk][row.k];
  if (Math.abs(p.v - old) < 1e-12) { render(root, S, S.data); return; }

  // Instant local recalculation (preview). Snowflake confirms and replaces it.
  const t0 = performance.now();
  const inputs = {};
  S.months.forEach(k => { inputs[k] = {}; INPUT_KEYS.forEach(i => inputs[k][i] = S.cells[k][i]); });
  inputs[mk][row.k] = p.v;
  const next = frcCalc(inputs, S.months, S.cells[S.months[0]].total_bo);
  const changed = new Set([mk + '|' + row.k]);
  [...S.months, 'Total'].forEach(k => Object.keys(next[k]).forEach(line => {
    if (Math.abs((next[k][line] ?? 0) - ((S.cells[k] || {})[line] ?? 0)) > 1e-9) changed.add(k + '|' + line);
  }));
  S.cells = next;
  S.changed = changed;
  S.seq += 1; S.pending += 1; S.sentAt = performance.now(); S.msg = ''; S.status = '';
  render(root, S, S.data);
  S.lr = Math.round(performance.now() - t0);
  const lr = root.querySelector('.frc-bar span:nth-child(2)');
  if (lr) lr.innerHTML = 'screen update: ' + S.lr + ' ms';
  S.emit('edit', { month: mk, line: row.k, value: p.v, seq: S.seq });
  if (move) moveSel(root, move);
}

function moveSel(root, move) {
  const S = root.__s;
  let { r, m } = S.sel;
  const maxM = S.months.length;
  if (move === 'down') { do { r++; } while (r < ROWS.length && ROWS[r].sec); }
  if (move === 'up') { do { r--; } while (r >= 0 && ROWS[r].sec); }
  if (move === 'right') m++;
  if (move === 'left') m--;
  if (r < 0 || r >= ROWS.length || m < 0 || m > maxM) return;
  S.sel = { r, m };
  paintSel(root);
}

function onKey(e, root) {
  const S = root.__s;
  if (S.edit) {
    if (e.key === 'Enter') { e.preventDefault(); commit(root, e.shiftKey ? 'up' : 'down'); }
    else if (e.key === 'Tab') { e.preventDefault(); commit(root, e.shiftKey ? 'left' : 'right'); }
    else if (e.key === 'Escape') { e.preventDefault(); S.edit = null; render(root, S, S.data); root.focus(); }
    return;
  }
  const nav = { ArrowDown: 'down', ArrowUp: 'up', ArrowLeft: 'left', ArrowRight: 'right', Tab: e.shiftKey ? 'left' : 'right', Enter: 'down' };
  if (nav[e.key]) { e.preventDefault(); moveSel(root, nav[e.key]); return; }
  if (e.key === 'F2') { e.preventDefault(); beginEdit(root, null); return; }
  if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); beginEdit(root, e.key); return; }
  if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); beginEdit(root, ''); }
}
