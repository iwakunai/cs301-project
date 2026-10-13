# Scoped independent brand and mascot review

Reviewed on 13 October 2026 (Singapore time), against the frontend working-tree snapshot subsequently captured in commit `bd6484c2c08286d4cecf7ba9bb73284bb0b47f16`. The reviewer implemented relationship/directory pages but did not author the brand component, motion controls, asset preparation or design-system stylesheet reviewed here. This is an independent review of those specific visual/asset decisions, not independent acceptance of the reviewer's own page implementation or a security audit.

## Evidence actually inspected

- Rendered redesign screenshots: `frontend/output/playwright/redesign/login-1440.png`, `login-390.png`, `dashboard-1440.png`, and `root-staff.png`.
- `frontend/src/brand/Brand.tsx`, `frontend/src/auth/LoginPage.tsx`, `frontend/src/components/Layout.tsx`, `frontend/src/design-system.css` and the demo/default selection in `frontend/vite.config.ts`.
- Asset receipt: `frontend/.local-mascot/inventory.json`.
- Original supplied files in `C:/Users/srika/Downloads`, including the canonical 48-pixel SVG inside `icons8-scrooge-mcduck-color.zip`.
- Decoded output images: first/last money frames, vault, portfolio and celebration. All nine WebP outputs were inspected for dimensions and effective alpha using Pillow.

Original GIF SHA-256 values, frame counts, dimensions and complete duration sequences were independently compared with the inventory. All four matched. The canonical SVG SHA-256 inside the supplied ZIP also matched. This verifies the inspected source receipt; it does not establish commercial rights.

## Source and presentation matrix

| Supplied source | Verified source metadata | Current derivative/presentation |
|---|---|---|
| `Scrooge Mcduck GIF.gif` | 300 × 200; 32 frames; 2,140 ms source cycle | `vault.webp`, 42,782 bytes; opaque RGB still, not a transparent character cutout |
| `Scrooge Mcduck Trump GIF.gif` | 250 × 188; 42 frames; 6,300 ms source cycle | `portfolio.webp`, 30,716 bytes; opaque RGB still with its original rectangular background |
| `Scrooge Mcduck Money Sticker.gif` | 178 × 157; 6 frames; timings 480/100/100/100/100/100 ms | Six RGBA WebP frames, 2,880–3,296 bytes each; static login illustration and optional finite loading sequence |
| `Level Up Sticker Sticker by Percolate Galactic.gif` | 393 × 480; 6 frames; 600 ms source cycle | `celebration.webp`, 65,478 bytes; RGBA still; no current usage visible in the reviewed screens |
| `icons8-scrooge-mcduck-color.zip` | Canonical `icons8-scrooge-mcduck-48.svg`; 48 × 48 | `icon.svg`, 3,044 bytes; compact logo mark, visually rendered at 42 × 42 |

Source GIF transparency metadata does not establish that a selected derivative has transparent pixels. The money and celebration outputs have alpha spanning 0–255; vault and portfolio are RGB. The inventory does not record the selected source-frame indices for its three static derivatives. Exact-frame provenance for those stills remains a documentation gap.

## Findings from actual rendered screenshots

The compact Icons8 mark remains identifiable in the desktop workspace sidebar and both login layouts. Its intrinsic dimensions are now correctly declared as 48 × 48 in the component. It does not visibly collide with the wordmark in the reviewed images.

The desktop login money sticker is placed in the brand story panel, separate from sign-in inputs and the submit button. Its 98 × 92 wrapper uses `object-fit: contain`; the actual 178 × 157 illustration is scaled down, with its aspect ratio preserved and its transparent edges compatible with the navy surface. No obvious clipping, halos or stretching are visible at the inspected scale. The sticker is hidden in the 390-pixel login layout, leaving the compact mark and the staff sign-in workflow clear.

The navy sidebar/story surface, warm canvas, white panels, emerald actions and restrained brass details form a coherent visual hierarchy in the four screenshots. No mascot animation is positioned beside the sign-in submit button, staff deactivation/recovery controls or a banking approval control in this evidence. Static screenshots cannot prove animation timing or measure frame rendering cost.

Icons8 attribution is visibly present on desktop login, mobile login, the desktop workspace sidebar and the two desktop workspace footers. The shared Layout renders the attribution again in its footer, allowing it to remain accessible when the mobile sidebar footer is hidden. That mobile workspace behavior was confirmed in code, not from a mobile workspace screenshot in this review.

## Motion and fallback code review

- Reduced-motion starts conservatively with a static image. The component observes changes to `prefers-reduced-motion`.
- A shared user control pauses motion; the JavaScript sequence cancels its timeout and returns to frame zero. CSS also suppresses decorative animation/transitions.
- Intersection observation suppresses offscreen frame advancement. Document visibility is observed, and hiding the document cancels the sequence.
- Money uses the real supplied frame timings and advances once to the final frame. It does not use an endlessly looping GIF. Re-enabling or re-entering visibility may restart that finite cycle.
- Login uses a static sticker. The reviewed optional animated use is the application loading state, separate from critical confirmation controls.
- Missing demo images fall back to the original geometric bank monogram; the default build selects that monogram without emitting the local demo asset bundle.
- The illustrations are decorative (`aria-hidden`, empty image alternative text); meaningful loading status is supplied separately as text.

One concrete fallback layout issue was reported to the implementation owner: `.mascot .bank-monogram` sets a 64 × 64 fallback inside the 42 × 42 `.brand-icon` slot. If the demo icon fails to load, the larger monogram can exceed its reserved space. A brand-icon-specific 100%-size override is needed. This review observed the source condition; it did not exercise a forced image failure in a browser.

## Acceptance limits

This review covers the four named screenshots, the listed asset outputs/source receipts and the motion/fallback code. It does not certify every screen, every breakpoint, all animation states, missing-image recovery in a running browser, accessibility contrast metrics, CPU/GPU cost, commercial character permission or deployment readiness. The opaque vault/portfolio and celebration assets were inspected at their native decoded size but were not seen embedded in a rendered application screen. They should remain reserved until their actual placements receive equivalent review.

User-supplied academic/demo provenance and Icons8 attribution are recorded. Neither establishes underlying character commercial permission. The separate original-monogram default remains appropriate until the required rights are resolved.

## Implementation-owner follow-up ? 13 October 2026

The initial findings above remain the independent review receipt. The owner subsequently added selected-frame indices and effective output alpha ranges to the preparation inventory, fixed the brand-icon fallback sizing override, and ran the missing-icon browser regression successfully. Exact attribution, finite playback, pause, reduced motion and offscreen waiting also passed component browser tests. See Verification.md and Asset-Inventory.json for current evidence; these later checks were performed by the implementation owner, not retroactively by this reviewer.
