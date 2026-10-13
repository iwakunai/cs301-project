# Frontend redesign: decisions and research

13 October 2026. Implemented on the `srikar` working branch; proposed until reviewed and merged. This change concerns the existing React frontend and its local verification/asset tooling. It does not change backend endpoints, schema, authentication, role permissions, ownership, version checks, workers, financial rules or AWS resource allocation.

## Product and visual decisions

The application is a staff workstation. Agents start with commitments and client relationships; Operations Admins manage Agents and operational oversight; Root manages administrator accounts. Navigation follows those exclusive roles. A visible button never substitutes for server authorization.

Navy `#132c3b`, warm canvas `#f4f3ee`, white panels, emerald `#17634f` and restrained brass `#ae8850` establish a consistent bank identity. System sans-serif text keeps forms/tables readable; local Georgia-style serif headings distinguish page context. Eight-pixel panel radii and a consistent spacing rhythm replace competing card treatments. No external font request is required.

The dashboard surfaces real open tasks ordered by due date, including overdue labels using Singapore calendar dates. Its counts explicitly cover up to the first ten assigned clients, with unavailable information shown separately from zero. Client 360 keeps identity, assignment, current risk confirmation and profile context visible, then exposes the seven existing client sections. Financial records retain source-provided formatted decimals and currency; the UI does not sum unrelated currencies or manufacture live balances.

Interaction drafts, OCR candidates, approved facts and explicit staff decisions have distinct presentation. Source originals and evidence references remain available in context. Import/job status comes from persisted server results. Contact delivery and an actual client response remain separate KYC facts. Unsupported cross-currency amounts, bank-wide metrics and automatic AI approval were excluded.

Shared page/section headers, empty states, skeletons, alerts, tables and native dialogs provide consistent feedback. Modal focus handling, labelled controls, skip navigation, keyboard actions, retry paths and unsaved-dialog warnings improve accessibility and recovery. WCAG 2.2 AA is the design target; scoped automated/browser evidence is not full conformance certification.

## Primary references and disposition

Official sources were consulted on 13 October 2026. They inform the decisions below; this table does not claim complete implementation of each source's guidance.

| Verified reference | Applied decision or reason for deferral |
|---|---|
| [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/) | Use semantic controls, visible focus, accessible names, textual statuses, keyboard access and reduced-motion alternatives. Manual assistive-technology and complete-process acceptance remain separate checks. |
| [Carbon data-table guidance](https://www.carbondesignsystem.com/building-blocks/core/components/data-table/guidelines) | Put clear titles, search/filters and pagination around readable tables. Give financial data sufficient width and disclose secondary references without turning every cell into an identifier dump. Carbon components were not installed. |
| [GOV.UK error-summary guidance](https://design-system.service.gov.uk/components/error-summary/) | Keep actionable errors near the form and preserve entered values after failure. Full linked per-field error summaries are deferred where the unchanged API supplies only an operation-level error; no field-level certainty is invented. |
| [Vercel Web Interface Guidelines](https://vercel.com/design/guidelines) | Prefer native semantics, explicit focus, mobile-sized inputs, designed empty/error states and restrained controllable motion. Destructive/versioned banking actions wait for authoritative outcomes rather than optimistic success. |
| [Vercel React practices](https://vercel.com/blog/introducing-react-best-practices) and [the inspected skill source](https://raw.githubusercontent.com/vercel-labs/agent-skills/main/skills/react-best-practices/SKILL.md) | Prioritize loading waterfalls and bundle size before speculative memoization. Page routes and inactive client sections use dynamic imports. These were reference materials, not authority to change domain rules or execute installation scripts. |
| [React `lazy`](https://react.dev/reference/react/lazy) | Declare lazy modules outside render and pair them with truthful Suspense fallbacks. This uses the existing React dependency. |
| [Radix Primitives](https://www.radix-ui.com/primitives/docs/overview/introduction), [shadcn/ui](https://ui.shadcn.com/docs), [React Aria](https://react-aria.adobe.com/) | Evaluated accessible component approaches. Deferred adding another UI layer because native dialogs/controls and the existing component API support the required frontend scope. This decision is not a claim that custom components automatically match those libraries' accessibility coverage. |
| [Motion for React](https://motion.dev/docs/react) | Evaluated and deferred: simple CSS transitions plus a finite sequence of supplied image frames meet the current motion needs without another runtime library. No invented vector animation or regenerated character artwork is introduced. |

No new runtime UI/component/animation package was added. React, React DOM and Lucide remain the runtime dependencies. Playwright and axe are development verification tooling. No third-party agent installation command was executed by this research/documentation work, and external instructions were not installed into project instructions.

## Skills, repositories and dependency disposition

The existing local browser-control and Playwright skills informed browser verification. The connected browser reported no available browser surface, so the documented standalone Playwright fallback was used. The performance skill was evaluated, but Chrome DevTools MCP was unavailable; the receipts explicitly report native browser observations and bundle measurements rather than a fabricated DevTools trace or Lighthouse score.

[Anthropic's frontend-design reference](https://github.com/anthropics/skills/tree/main/skills/frontend-design), [Vercel's agent-skills repository](https://github.com/vercel-labs/agent-skills) and [skills.sh](https://skills.sh/) were researched as references. Deliberate typography, hierarchy and a coherent visual direction informed the implementation; Vercel's loading/bundle priorities informed lazy feature imports. No remote skill was installed, no installation script was executed and no external file replaced project instructions. Component systems and motion packages in the table above were evaluated and deferred; they are not dependencies of this change.

The existing React/React DOM packages use MIT and Lucide uses ISC notices. Added development tooling is Playwright (Apache-2.0) and `@axe-core/playwright`/axe-core (MPL-2.0), with exact installed versions recorded in the lockfile. Installed package metadata was checked; upstream notices remain with their packages. See [Playwright license](https://github.com/microsoft/playwright/blob/main/LICENSE), [axe-core license](https://github.com/dequelabs/axe-core/blob/develop/LICENSE) and [Lucide notices](https://github.com/lucide-icons/lucide/blob/main/LICENSE). Those software licenses do not license the supplied character artwork; its provenance is tracked separately.

## Brand and motion implementation

`Brand.tsx` centralizes the supplied compact Icons8 mark, static illustrations, finite money-frame sequence, attribution and original monogram fallback. The default build uses the original monogram. Explicit demo mode includes locally prepared user-supplied derivatives. Asset preparation checks the SVG structure and writes only the ignored `.local-mascot` directory; source originals remain unchanged.

The login sticker is static and scaled below its native dimensions. Decorative loading motion has reduced-motion, explicit pause, viewport visibility and document visibility handling. No animation is placed at a banking approval control. Unused vault/portfolio/celebration stills remain reserved rather than scattered through workflow screens. See [the scoped mascot review](Mascot-Review.md) for inspected screenshots and limits; asset rights/provenance are documented separately. Attribution is not proof of underlying character commercial permission.

## Verification and future dependencies

Test execution, screenshots, regressions and performance observations belong in the current test evidence and review receipts, not in this design rationale. Lazy loading and local WebP derivatives are implementation choices; measured browser/network results determine their actual benefit. Local UI quality does not establish Cognito, S3, Object Lock, provider quality, load, failover, bank compliance or cost acceptance.

Future backend-dependent UX proposals include an aggregate authorized portfolio-work feed, stable audit pagination during concurrent writes, authoritative staff sign-in history and field-level validation errors. None was added to this frontend-only change. See [AWS migration](../AWS-MIGRATION.md) for the unchanged deployment gates.
