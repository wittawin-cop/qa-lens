# Performance

Measure on a **production build**, never trust dev-server numbers (unbundled, unminified,
hot-reload scripts). For Vite: `npm run build` then `npm run preview`, and pass
`--production-build` to `probe.py`. Take the median of 3 loads.

## Thresholds (Core Web Vitals, 75th percentile of real users)

| Metric | Good | Needs improvement | Poor |
|---|---|---|---|
| LCP (largest content shown) | ≤ 2.5 s | ≤ 4.0 s | > 4.0 s |
| INP (response to input) | ≤ 200 ms | ≤ 500 ms | > 500 ms |
| CLS (layout shift) | ≤ 0.1 | ≤ 0.25 | > 0.25 |

`probe.py` reports LCP, CLS and the longest main-thread task (a stand-in for INP on load).
To check INP by hand: click the main controls while the page is busy; any freeze you can
feel (> 200 ms) is worth a finding.

## Budgets (per page, transfer size)

| Resource | Budget |
|---|---|
| JavaScript | ≤ 500 KB |
| CSS | ≤ 100 KB |
| Total | ≤ 2 MB |
| Requests | ≤ 50 |

Teams may set their own budgets in `qa-lens.config.json` later; until then use these and
say so in the `oracle`.

## Worth checking by hand

- Slow network: throttle to Slow 3G in DevTools; is there a loading state, or a blank page?
- Images: right size for the viewport, lazy-loaded below the fold, width/height set (CLS).
- Fonts: text visible while fonts load (`font-display`).
- Repeat visit: is the second load faster (caching)?

Category `Performance`, oracle names the metric and threshold, e.g.
"CLS 1.01 > 0.25 (Core Web Vitals poor)".
