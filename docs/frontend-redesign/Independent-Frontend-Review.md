# Independent frontend source review — 13 October 2026

This is a scoped peer source review by the evidence/KYC implementation agent of work authored by the shell and interactions agents. The reviewer did not author the shell, authentication, client finder or Feature 4 changes. It is not a repository security audit, browser acceptance result or cloud acceptance claim.

Reviewed source: uncommitted frontend changes against baseline commit `b8f4c24a707d193ddc93d2bddce6b3e067ae95ef` on 13 October 2026. This is a historical source review, not a statement about the current checkout or branch.

## Actual source scope

- `frontend/src/App.tsx`, `components/Layout.tsx`, `components/ClientFinder.tsx`, `components/ErrorBoundary.tsx`.
- `auth/LoginPage.tsx`, unchanged `auth/AuthContext.tsx` and `api/index.ts`; relevant request/session/API mappings in unchanged `api/httpClient.ts`.
- `features/interactions/InteractionsTab.tsx`, `AiProposalReview.tsx`, `FollowUpTasksTab.tsx`, `ClientChatSimulator.tsx`.
- Relevant client boundary and loading behavior in `features/clients/ClientDetailShell.tsx`; relevant shell/login/finder CSS selectors.
- HEAD diffs for the reviewed existing files. This report does not assert a review of every CSS rule, asset or other feature.

## Contract and workflow findings

Authentication still goes through the existing AuthProvider and cookie-backed HTTP client. Login sends the existing email/password/TOTP arguments, reset retains its existing token/password/TOTP request, and sign-out clears the local session only after the existing logout request succeeds. Session expiry and disabled-account handling remain in unchanged authentication/HTTP code. The password visibility control does not choose an identity or bypass TOTP.

Route checks retain Agent domain access, Administrator client-overview-only access and Root staff-only access. Client Finder uses the existing authorized `listClients` endpoint with search/page/pageSize; it does not introduce client-side impersonation or retrieve financial data. Root has no finder. The frontend's visibility continues to complement authoritative server permission and ownership checks.

Feature 4 keeps captured sources, draft suggestions and approved timeline records separate. Saving a clarified optional action updates the versioned proposal; approval remains a separate explicit request. Optional suggestions start unchecked, dates remain editable recommendations, dismissal needs no date, and approving with zero selected tasks remains available. Ambiguous approval and clarification retain their minimum feedback guard. Profile suggestions remain unapplied. Manual review still requires an explicit approval with source/client versions. Follow-up updates preserve task versions and disable reminders on completion/dismissal or restoration from a closed task.

The simulator retains the real local intake API, five-file/1 MiB guard and microphone cleanup; displayed acceptance follows the awaited API result. This is synthetic local intake, not a live external chat connection. Processing UI continues to show saved jobs, polling errors and provider failures rather than fabricating successful inference.

## Concrete defects identified

1. **Inherited skip-link/router collision — resolved in source.** The original `href="#workspace-main"` changed the hash interpreted by `App` as a route. The integrator added a click handler that prevents default navigation, focuses the focusable main landmark and scrolls it into view. The reviewer reread `Layout.tsx` and verified this handler and unchanged routing code. No browser activation result is claimed here.
2. **Inherited proposal draft identity mismatch — resolved in source.** The original unkeyed `AiProposalReview` could retain summary/tasks/version state when another proposal changed its target props. The integrator added `key={activeProposal.id}`, remounting the panel when proposal identity changes. The reviewer reread `InteractionsTab.tsx` and verified the key. This establishes source isolation; a two-proposal browser scenario remains an integrator regression check.

## Actual checks and limits

A TypeScript AST comparison extracted API/auth call expressions and arguments from HEAD and the working tree, normalized whitespace and compared the ordered lists:

| File | Calls | Result |
|---|---:|---|
| AiProposalReview | 5 | Identical |
| InteractionsTab | 14 | Identical |
| FollowUpTasksTab | 5 | Identical |
| ClientChatSimulator | 2 | Identical |
| LoginPage | 2 | Identical |

`git diff --name-only` returned no changes under backend, frontend API or AuthContext during this review. Identical call expressions establish preserved source arguments, not runtime correctness under every state.

Earlier in this same agent session, `npm.cmd run lint` and `npm.cmd run build` passed against the evolving shared frontend. Those checks cover TypeScript/build validity, not browser behavior. This peer review did not run a browser, log in, record audio or mutate live demo data. The integrator owns browser regression, screenshots and the final post-fix checks, including role routes, skip-link behavior, changing proposal identity, optional task dates/dismissal/zero-task approval and failed/stale save feedback.

The reviewer also opened the integrator's actual `frontend/output/playwright/redesign/login-1440.png` and `interactions-1440.png` captures. The login labels, authenticator field, password visibility button and motion control are legible; the interaction capture/review/approval hierarchy and empty-source actions are visible without apparent clipping. These static images do not establish keyboard behavior, authentication outcomes or populated AI-proposal approval correctness.

## Additional screenshot inspection — self-authored evidence/KYC screens

The reviewer subsequently opened the integrator's actual `frontend/output/playwright/redesign/evidence-1920.png`, `kyc-1920.png`, `evidence-1440.png` and `kyc-1440.png` image files. This was a visual check of screens authored by this reviewer, not an independent review of those screens or a browser run. The rendered sections, labels, readiness warnings, factor controls and primary actions were visible, with no apparent overlap or clipping at the captured 1920- and 1440-pixel widths. These captures show the initial missing-evidence/unknown-factor state; they do not establish populated candidate, HOLD, completed or mobile behavior. No further CSS changes were justified from these four captures.
