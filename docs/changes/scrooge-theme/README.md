# Scrooge feedback and runtime artwork - 15 October 2026

The user's requested theme now uses the supplied, reviewed derivatives in normal builds. The earlier demo-only/default-monogram restriction is superseded by the user's project-use approval on 15 October. This records that project decision, not an independently inspected third-party rights certificate. Historical review receipts retain their original scope and wording.

## Runtime assets and credits

Ten original prepared derivatives (161,228 artwork bytes) are tracked under frontend/public/scrooge. Originals, ZIPs and temporary preparation output remain ignored. [The runtime manifest](../../../frontend/public/scrooge/credits.json) records byte hashes and sources. Prepared files are copied byte-for-byte; no new animation or artwork was generated. Icons8 supplies the icon; Scrooge McDuck character art is credited to Disney; the supplied Level Up sticker is credited to Percolate Galactic. Other original GIF uploaders remain unknown rather than invented.

Normal build and Docker now package the assets; dev:demo/build:demo remain compatible commands with the same branding. The existing SVG checks in scripts/prepare-mascot.py remain the reproduction path for authorized source files. Review any regenerated derivatives before copying them into the runtime directory. Runtime image failure uses the original bank monogram.

There is one workspace footer credit area rather than repeated sidebar/footer credits. The visible Icons8 links are retained, with fuller acknowledgements in About & credits. This follows [Icons8's published visible-link requirement](https://intercom.help/icons8-7fb7577e8170/en/articles/5534926-universal-multimedia-license-agreement-for-icons8); hidden HTML is not used as a replacement for that requirement.

## Loading and copy

LoadingState preserves immediate status text and adds a longer-wait explanation after eight seconds. Only full-page startup and route-loading screens explicitly opt into the Scrooge animation, revealed after 180ms. Component loaders, saved-job progress and uploads use plain status text and their existing progress indicators, without mascot decoration or reserved illustration space. A completed view is never delayed to show a mascot. Saved provider jobs explicitly remain background work, not failed page loads. Existing persisted job progress and upload byte/acceptance status remain authoritative; no fake percentage is added.

The user requested removal of quotations, decorative tips and error quips on 15 October. Login, loading, upload and recovery surfaces now use plain copy; the not-found heading is Page not found. Static branding and artwork credits remain.

The finite source-frame animation keeps pause, reduced-motion, viewport and document-visibility guards. Decorative art has empty alt text; real operation status is separate. The existing mobile login deliberately hides its larger illustration panel below 640px. Banking decision buttons keep their original labels and human-approval behavior.

## Error and recovery contracts

RequestError maps 400, 401, 403, 404, 409, 413, 415, 422, 429, 500, 502, 503 and 504 into plain headings/recovery, preserving server detail/code and showing actual HTTP status only when one exists. Network failures, timeouts and unreadable successful responses remain separate local error codes. Retry-After seconds/date headers are parsed and bounded to one day for display. No automatic retry is introduced.

Lost/invalid mutation responses and server 5xx mutation outcomes are explicitly uncertain. They instruct the user to check the record before resubmitting and do not offer an automatic retry. Unreadable 2xx bodies cannot silently become successful null data. Existing session-expiry and ownership-loss events remain intact. Session lookup network/5xx failures now offer a retry instead of silently pretending the user is signed out.

The directory uses structured errors; critical existing decision/validation messages remain explicit. The route denial/not-found and render-error screens use the shared art and recovery controls. Hash-route not-found is a frontend state, not a fabricated backend HTTP response. Upload acceptance checks, source lineage, role/version gates and approval semantics are unchanged.

## Verification

See [verification receipt](Verification.json). Focused Playwright cases exercise actual frontend components with isolated HTTP responses; production/login and read-only route smoke use the real local Docker API. Tests do not create clients, approve proposals, reset data or claim cloud/provider acceptance. Selected synthetic screenshots are retained with their test scope. Full existing business-mutation suites are not run against the shared demo.

CI also runs the 25 isolated feedback/motion cases through the opt-in Playwright webServer. Live Docker smoke remains explicitly requested local verification; CI never signs into or mutates a shared demo.
