import { metricVal, metricColor, wavg, groupColor } from '../lib/metrics.js';

// Treemap data with explicit node ids so we can zoom programmatically
// (S:/I:/T: prefixes).
//
// Sector and industry nodes carry a cap-weighted value and color of their own:
// they are drawn as tiles on mobile (leafDepth:1), and on desktop whenever the
// group is too small to show its stocks. Without a color ECharts fills them
// from its default palette, which reads as a gain or loss that never happened.
export function buildTree(rows, metric) {
  const sectors = {};
  for (const r of rows) {
    const sec = r.gics_sector || 'Unknown', ind = r.gics_sub_industry || 'Other';
    (sectors[sec] = sectors[sec] || {});
    (sectors[sec][ind] = sectors[sec][ind] || []).push(r);
  }
  return Object.entries(sectors).map(([sec, inds]) => {
    const sv = wavg(Object.values(inds).flat(), metric);
    return {
      name: sec,
      id: 'S:' + sec,
      mval: sv,
      itemStyle: { color: groupColor(sv, metric) },
      children: Object.entries(inds).map(([ind, stocks]) => {
        const iv = wavg(stocks, metric);
        return {
          name: ind,
          id: 'I:' + sec + '|' + ind,
          mval: iv,
          itemStyle: { color: groupColor(iv, metric) },
          children: stocks.map((s) => ({
            name: s.ticker,
            id: 'T:' + s.ticker,
            value: s.market_cap,
            mval: metricVal(s, metric),
            itemStyle: { color: metricColor(s, metric) },
            _raw: s,
          })),
        };
      }),
    };
  });
}
