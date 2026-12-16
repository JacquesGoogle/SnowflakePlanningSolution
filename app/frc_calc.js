// Browser-side preview of the Exercise 1 formulas (instant feedback). Snowflake (VW_FRC_WIDE) is authoritative;
// tests/test_ex1_parity.py checks this matches it. Full precision; rounding is display-only.
function frcCalc(inp, months, bo0) {
  const out = {};
  let bo = bo0;
  for (const m of months) {
    const i = inp[m], r = {};
    r.total_bo = bo;
    r.pct_blocked_bo = i.pct_blocked_bo;
    r.free_bo = bo * (1 - i.pct_blocked_bo);
    r.pct_bor = i.pct_bor;
    r.free_bo_shipped = r.free_bo * i.pct_bor;
    r.total_o = i.total_o;
    r.pct_blocked_o = i.pct_blocked_o;
    r.free_o_req = i.total_o * (1 - i.pct_blocked_o);
    r.pct_delper = i.pct_delper;
    r.free_o_shipped = r.free_o_req * i.pct_delper;
    r.tot_shipped = r.free_bo_shipped + r.free_o_shipped;
    r.price = i.price;
    r.gross = r.tot_shipped * i.price;
    r.pct_returns = i.pct_returns;
    r.returns = r.gross * i.pct_returns;
    r.markdown = i.markdown;
    r.net_turnover = r.gross - r.returns - i.markdown;
    r.pct_bonus = i.pct_bonus;
    r.net_sales = r.net_turnover * (1 - i.pct_bonus);
    out[m] = r;
    bo = bo + i.total_o - r.tot_shipped;
  }
  const s = (k) => months.reduce((a, m) => a + out[m][k], 0);
  const d = (a, b) => (b ? a / b : null);
  const t = {};
  for (const k of ['total_bo','free_bo','free_bo_shipped','total_o','free_o_req','free_o_shipped',
                   'tot_shipped','gross','returns','markdown','net_turnover','net_sales']) t[k] = s(k);
  t.pct_blocked_bo = t.total_bo ? 1 - t.free_bo / t.total_bo : null;
  t.pct_bor = d(t.free_bo_shipped, t.free_bo);
  t.pct_blocked_o = t.total_o ? 1 - t.free_o_req / t.total_o : null;
  t.pct_delper = d(t.free_o_shipped, t.free_o_req);
  t.price = d(t.gross, t.tot_shipped);
  t.pct_returns = d(t.returns, t.gross);
  t.pct_bonus = t.net_turnover ? 1 - t.net_sales / t.net_turnover : null;
  out.Total = t;
  return out;
}
