# Design System: Incident RCA Console

**Design Read:** High-density operational incident investigation console for SRE and backend engineers, inspired by flight-recorder telemetry instruments. Built with layered obsidian-graphite surfaces, crisp architectural borders, self-hosted IBM Plex typography, purpose-built stroke icons, and a single Signal Amber accent.

**Dial:** `ENERGY 2 / RHYTHM 2 / MOTION 1`

## Decisions (R-31 Rationale)

- **Layered graphite surfaces (`#090b0f` canvas, `#0e1117` rail/topbar, `#131720` panel, `#1a1f2b` raised):** Distinct tonal steps with subtle top-edge inner hairlines establish foreground/background depth without glassmorphism blur or neon glows (R-10, R-13, R-21).
- **Single deliberate accent, Signal Amber (`#f59e0b` / `#fbbf24`):** Marks primary actions, active navigation rail indicator, Rank #1 emphasis, active tab underline, and keyboard focus rings. Dark `#090b0f` ink on `#f59e0b` achieves **9.16:1** contrast.
- **Strictly semantic event colors:** Red (`#f87171`) for P1/errors/alerts, amber (`#fbbf24`) for P2/P3/warnings/bursts, emerald (`#34d399`) for resolved/connected/safe, and slate-blue (`#93c5fd`) strictly for Git commits and code references.
- **Self-hosted typography (`@fontsource/ibm-plex-sans` + `@fontsource/ibm-plex-mono`):** Bundled directly into Vite assets so rendering is identical across Linux/macOS/Windows and offline containers with zero render-blocking third-party requests (R-06, R-40). Monospace is reserved for timestamps, IDs, SHAs, log payloads, CLI snippets, and `tabular-nums` counters.
- **Purpose-built inline SVG icons (`Icons.jsx`):** 16px geometric icons matched to IBM Plex 1.5px stroke weight replace emoji for rapid visual scanning across nav, evidence counts, timeline nodes, and actions (R-04).
- **App chrome and workbench hierarchy:** Fixed left navigation rail (`236px` desktop, slide-over drawer with `Escape` close on mobile) groups Workspace (`Incidents`, `Integrations`) and System (`API Key`). `IncidentDetail` uses a two-column workbench (tabbed investigation canvas + sticky metadata/actions rail) so engineers see context without scrolling away from timelines or hypotheses (C-3, R-05, R-20).
- **Honest real-data telemetry:** Summary counters on the Incidents view are computed live from real returned incident rows (never fabricated deltas or placeholder numbers, R-17, R-38).
- **Motion (`MOTION 1`):** Crisp hover/active/drawer transitions and radial gauge stroke fills; no infinite pulse loops on static status dots; everything obeys `prefers-reduced-motion: reduce` (R-19, R-39).
