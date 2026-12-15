# Demo video — RouteOrRefund (45s max mission cut)

`route-or-refund-demo.mp4` — 44s, 1920×1080, H.264 + AAC, motion graphics
with burned-in captions and a self-generated ambient music bed (synthesized
in the render script; no external/licensed audio).

## Re-render

```bash
python3 video/render_video.py   # PIL frames -> ffmpeg (libx264)
ffprobe video/route-or-refund-demo.mp4
```

Requires: Python 3 + Pillow + numpy, ffmpeg, Noto Sans / DejaVu fonts.

## Storyboard

1. Hook — "An agent hired a router. The router broke the mandate. Who
   decides the fee?" (all three logos)
2. The mandate — 100 USDC Base → Arbitrum, cost ≤ 0.08%, ETA ≤ 60s,
   output ≥ 99.750000 USDC, 0.1 GEN fee escrow
3. Real LI.FI quote — Polymer Standard, 99.750000 USDC out, ETA 1080s,
   ~25.2 bps: cost and ETA breach the caps; evidence hash-bound on-chain
4. Dispute filed (principal only; third-party attempts rejected on-chain)
5. GenLayer verdict — PARTIAL_BREACH, 75% refund, escrow split
   0.075 GEN → principal / 0.025 GEN → executor, FINALIZED
6. Compliant case — same route, honest caps: COMPLIANT, 0% refund,
   executor paid the full 0.1 GEN
7. Why both — LI.FI evidence → hash-bound → GenLayer jury → escrow split
8. Close — RouteOrRefund, all three logos, Studionet contract address,
   honest-limitations small print

Every number on screen matches `../ONCHAIN_PROOF.md` exactly.

## Logo assets (official)

| Logo | Source | File |
|---|---|---|
| Internet Court (red wordmark) | https://internetcourt.org/brand → `logos/tic-logo-red.svg` | `assets/internet-court-logo.svg` |
| GenLayer (white logo) | https://genlayer.com/brand → `brand/genlayer-logo-white-cropped.svg` | `assets/genlayer-logo-white.svg` |
| LI.FI (white logo) | https://li.fi/brand-guidelines (Framer-hosted PNG) | `assets/lifi-logo-white.png` |

SVG logos were rasterized with ffmpeg's librsvg decoder; PNG crops in
`assets/` are what the renderer composites. No wordmark recreations are
used in the video. (The LI.FI source PNG is 259px wide at native size, so
it is displayed near native resolution.)
