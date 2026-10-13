# Positive evidence and KYC browser receipt — 13 October 2026

The new `frontend/tests/browser/evidence-completion.spec.ts` exercises a positive, genuine local browser journey on the frontend code snapshot recorded below. It uses the preserved isolated `scrooge-srikar-qa` services at `localhost:3000`, published synthetic documents and a uniquely addressed new QA client. Every mutation is a real UI command. No API response, worker result, authorization rule or prerequisite is mocked or bypassed.

Run from `frontend`:

```powershell
npx.cmd playwright test tests/browser/evidence-completion.spec.ts --reporter=list --output output/playwright/evidence-completion-test-results
```

**Actual final passing result after the draft-preservation and shared-header fixes: 1 passed in 14.2 seconds** (journey 13.6 seconds). The checkout head was `de7aca00b11035c3fdd79532a0f486647a4b449e`, with the remaining frontend working-tree changes under review. The test SHA-256 for this final passing iteration was `2223010f15d717792e83fbad283fdcedc0813545285ac24fc61cddfccaa333d0`.

The reviewer inspected the actual passport image and the published address-document text before defining expected human-reviewed values. The test created a separate fictional Amelia profile with unique synthetic email/phone, then explicitly verified identity. It saved source-of-funds, source-of-wealth, address and review notes. The declaration intentionally exercised the prototype's default passport/address checklist, without category-specific wealth claims requiring additional originals.

Both PNGs were uploaded through the UI and extracted by the genuine local Tesseract worker. Each exact original was opened through the protected UI action and downloaded by the actual browser. Download hashes matched the inspected source and the job's source hash:

| Published synthetic original | SHA-256 |
| --- | --- |
| `01-client-documents/CL-2026-0204-Amelia-Tan/01-passport.png` | `ddaf5bf6a02dd4ea1e968058ce863b6832619776c6c6731b0e0828fe5adb5a5c` |
| `01-client-documents/CL-2026-0204-Amelia-Tan/02-proof-of-address.png` | `4502bedcb0b9abe5f569747e58bf54515e6122885891e04508f261cd28ce5812` |

The reviewer resolved all **19 bound candidates** individually: **17 approved and 2 corrected**, each with an explicit reason grounded in the inspected source. The passport issue date and address bill date retained separate document-specific values. Unknown, unsupported reference values would be explicitly rejected by the case rather than silently accepted. Assertions confirmed all UI draft selections survived, while the genuine saved candidates remained pending until the final decision.

The final evidence command returned success; the saved onboarding record became `APPROVED`, the review closed, every candidate retained its selected disposition/reviewer/reason and uploads were disabled for the closed cycle. The test then separately saved six current risk determinations, explicitly confirmed the prototype's `LOW` classification, recorded an evidenced phone contact and recorded an actual response linked to that contact. It checked current verified client state, approved onboarding, confirmed risk, actual response and absence of HOLD before invoking formal completion. The authoritative completion command succeeded, the saved KYC record became `COMPLETED`, and exactly one completion-history record retained the confirmed band. Further completion was disabled.

Three PNGs, the two synthetic downloaded originals and a bounded count/status JSON receipt remain under ignored `frontend/output/playwright/evidence-completion/`. The reviewer actually inspected the final completed KYC screen: the shared header showed version 4 and `Risk: LOW`, all four saved milestones were complete, controls were disabled and the saved history was visible. These artifacts contain local synthetic QA evidence, not cloud acceptance or regulatory certification.

The iterations exposed two issues that must not be mistaken for successful tests:

- An initial authentication attempt could not reach the API because all seven local QA containers had exited during a Docker interruption. The services were restarted with their existing volumes; no reset or volume removal occurred. This was an infrastructure interruption before client creation, not an application behavior result.
- The first healthy-runtime journey reached extraction and individual decisions, but background document refresh cleared all candidate drafts before approval. The UI correctly prevented submission. The root reviewer changed background/manual review refresh to preserve unsaved human drafts while retaining explicit clearing after a saved final decision. The passing iteration includes assertions for every surviving draft and the total draft count, then verifies actual saved approval and completion.

A separate shared-header consistency finding was returned to the root reviewer: the header could retain an earlier client version/risk badge after evidence approval or risk confirmation. The root reviewer added an authoritative client-context refresh after these saved decisions and completion, without unmounting the review. The final passing iteration asserts the header version equals the actual saved client after approval, confirmation and completion, and that `Risk: LOW` replaces the awaiting-review badge after confirmation. An earlier passing iteration before this additional header assertion took 15.6 seconds; the final result above supersedes it.

After the individual 14.2-second run, a deterministic refresh-preservation assertion was added: after entering all candidate choices and decision notes, the browser clicks `Refresh review`, waits for the genuine onboarding GET to finish and checks that every disposition, the notes and all 19 drafts remain. This exercises the same `fetchReview` path as terminal document-job polling and would expose the former clearing behavior. The test hash after this addition is `679ff28e1ddbe34df0255daba5cdd03d106c4e537fd97b58142a1a7af02ec1db`. The additional assertion was not run in the individual receipt above; its executed result belongs to the root's subsequent [consolidated verification](Verification.md).

This bounded positive case complements [the guarded evidence/KYC journey](Evidence-and-KYC-Browser-Receipt.md). It establishes the listed local Chromium path for the default two-document checklist. It does not establish category-specific wealth reconciliation, scheduled periodic rollover, all-browser or screen-reader acceptance, provider/cloud integration or regulatory sufficiency.

## Final consolidated follow-up

The root subsequently executed the deterministic refresh assertion and saved-header assertions in the final consolidated suite: 10 passed, one production-only case intentionally skipped there and passed separately. The positive journey passed in 12.2 seconds during that run. See Browser-Receipt.json and Verification.md; the individual 14.2-second receipt above remains its own dated scope.
