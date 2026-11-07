# Supplied mascot artwork and attribution

**Current update, 15 October 2026:** the user approved project use. Reviewed derivatives are tracked and packaged in normal builds with visible Icons8 credits. See [the current theme receipt](../scrooge-theme/README.md). The original inspection and demo-only decisions below are preserved as historical evidence, not the current packaging restriction.

13 October 2026. Sources were supplied directly by the user for this local academic/demo redesign. The preparation script reads the original files without modifying them. No generated character artwork, traced replacement, fabricated frames or external image requests were introduced.

| Supplied file | Actual size and frames | Source cycle | Prepared derivative | Current placement |
|---|---|---|---|---|
| Scrooge Mcduck GIF.gif | 300 × 200; 32 frames; 1,424,777 bytes | 2,140 ms | Frame 0, lossless `vault.webp`, 42,782 bytes; opaque | Reserved; no current workflow placement |
| Scrooge Mcduck Trump GIF.gif | 250 × 188; 42 frames; 1,243,290 bytes | 6,300 ms | Frame 0, lossless `portfolio.webp`, 30,716 bytes; opaque | Reserved; no current workflow placement |
| Scrooge Mcduck Money Sticker.gif | 178 × 157; 6 frames; 20,689 bytes | 480/100/100/100/100/100 ms | Six exact lossless WebP frames, 2,880–3,296 bytes each; effective alpha | Static login illustration; optional finite application-loading sequence |
| Level Up Sticker Sticker by Percolate Galactic.gif | 393 × 480; 6 frames; 337,617 bytes | 600 ms | Frame 0, lossless `celebration.webp`, 65,478 bytes; effective alpha | Reserved; no approval/compliance celebration |
| icons8-scrooge-mcduck-color.zip | Four SVG size variants, same 48 × 48 viewBox | Static | Canonical 48-pixel SVG, 3,044 bytes | Compact login, desktop sidebar and mobile wordmark |

All ten prepared artwork files total **161,228 bytes**. This includes three reserved stills; it is not the first-page network payload. Images keep their aspect ratios, are displayed below their native pixel dimensions and reserve intrinsic space. Originals total 3,026,373 GIF bytes before the ZIP. Complete source hashes, frame durations, selected frame indices and output hashes/effective alpha ranges are in [Asset-Inventory.json](Asset-Inventory.json). A GIF palette transparency flag alone does not establish transparent pixels in a selected output.

## Reproduce the local demo

Install Pillow in the local Python environment if unavailable. Start the backend services and free port 3000 using [the frontend setup guide](../../../frontend/README.md). From `frontend/`, run:

```powershell
python scripts/prepare-mascot.py --source-dir 'YOUR_AUTHORIZED_SOURCE_FOLDER'
npm run dev:demo
```

The source folder must contain the five exact filenames above. The script writes only ignored `.local-mascot/` files. Demo mode serves a fixed filename allowlist and validates the canonical SVG's element/attribute structure. The local originals, ZIP and derivatives are not committed or included in the Docker build context. `npm run build:demo` explicitly produces a local demo bundle including the prepared artwork. Do not publish that bundle commercially without resolving the applicable rights. `npm run build` and the normal Docker build use the original geometric bank monogram and emit no supplied character assets.

## Attribution and rights

The user requested this exact attribution:

```html
<a target="_blank" href="https://icons8.com/icon/g9WlUmKRlfva/scrooge-mcduck">Scrooge Mcduck</a> icon by <a target="_blank" href="https://icons8.com">Icons8</a>
```

The application uses those link destinations and text, with `rel="noopener noreferrer"`. The attribution is visible on desktop/mobile login and in the workspace footer; desktop sidebar also includes it. See the [Icons8 source](https://icons8.com/icon/g9WlUmKRlfva/scrooge-mcduck) and [Icons8 licensing information](https://icons8.com/license). This records the requested attribution; it does not establish permission from the underlying character rights holder. No independent commercial license or rights certificate for the four GIFs was supplied. Production clearance remains unresolved, so the default build keeps original artwork.

## Motion and fallback

Money animation runs one finite sequence using the supplied timing; it never loops continuously. It starts only when requested, visible, document-visible, motion-enabled and outside reduced-motion preference. Explicit pause, changed reduced-motion preference and leaving visibility cancel the timer and return to frame zero. The final source frame is held rather than adding an invented animation. Re-entering visibility can start another finite sequence. The static login artwork does not animate alongside authentication fields.

Failed image loads use the original bank monogram within the reserved slot. Decorative art has empty alternative text and is hidden from assistive technology; real operation status has separate text. Browser component regressions exercise finite playback, pause, reduced motion, offscreen waiting, missing-icon sizing and the exact attribution links. Document visibility handling was reviewed in code; it has not been independently tested through a background-tab lifecycle on a physical device.

The [independent mascot review](Mascot-Review.md) records the original inspection and its scope. Final verification receipts describe subsequent fixes without retroactively changing that earlier evidence.
