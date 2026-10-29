# Which documents should you use?

The full Feature 5 brief is `sources/user-pasted/02-feature-4-brief.txt`, “Supported Synthetic Onboarding Documents” and “Source-of-Wealth and Source-of-Funds Evidence Reconciliation”. It calls for a bounded representative set, candidate extraction, declaration-specific checklists and Agent approval. It explicitly says prototype evidence requirements are project assumptions, not statutory requirements. The core assignment requires manual verification; later Q&A excludes NRIC as a required field. Therefore this pack is not a universal real-bank compliance checklist.

| Document | Demo use | Required or conditional? | Upload category |
|---|---|---|---|
| Fictional passport or synthetic identity card | Identity information, DOB, nationality, expiry | Identity evidence in the configured individual onboarding checklist; use either alternative | PASSPORT or IDENTITY_CARD |
| Utility bill | Residential address and date | Mandatory in this prototype's configured address checklist | PROOF_OF_ADDRESS |
| Bank statement | Funding/account evidence and amounts | Supporting financial evidence; required when the case checklist asks for it, not universally mandated by the course | BANK_STATEMENT |
| Payslip | Employer, salary and pay period | Conditional when employment income is the declared source | PAYSLIP |
| Wealth declaration | Client's declared sources and estimated holdings | Supporting declaration; not proof of assets by itself | SOURCE_OF_WEALTH_DECLARATION |
| Corporate registry specimen | Company/director details | Conditional business/corporate scenario only; these four seeded clients are individuals | INCORPORATION_DOC |
| Brokerage/investment statement | Portfolio holder/value/date | Conditional investment scenario; Daniel's actual originals are in `07-uhnw-scenarios` | BROKERAGE_STATEMENT |
| Property sale/ownership evidence | Owner, gross sale amount, net proceeds, date | Conditional property scenario; Amelia's actual originals deliberately show SGD3.5m versus a SGD4m declaration | PROPERTY_SALE_DOC |
| Inheritance/gift evidence | Beneficiary, source, value/date | Conditional inheritance/gift scenario; Priya's actual estate advice is included | INHERITANCE_GIFT_DOC |
| Shareholder register | Company, applicant ownership percentage | Conditional business-ownership case; Lucas's register lists60% for the applicant | BUSINESS_OWNERSHIP_DOC |
| Company financial statement | Company revenue and profit | Additional business support; corporate profit is not personal received funds | COMPANY_FINANCIAL_STATEMENT |
| Employer verification letter | Employer/title/status/start date and annual gross income | Alternative employment category support; Daniel's actual original is included | EMPLOYER_LETTER |

Do not upload every document for every client. The corporate specimens illustrate a format; they do not make these individual clients corporate clients. The contradictory Amelia utility bill is intentionally inconsistent. Her matching documents and conflicting document should be demonstrated as alternative evidence scenarios, with explicit decisions.

The pack includes the four-client salary/savings scenario and six distinct UHNW originals in HTML/PDF/PNG/JPEG. It covers representative categories in the selected brief, not all real-bank evidence. Identity and address enable the simple onboarding demonstration. Selecting a wealth category in the declarations form activates its prototype supporting-document checklist; do not upload every category for every client. Reviewed extraction/financial facts remain candidates until explicit Agent approval. See `../docs/F5-IMPLEMENTATION-UPDATE.md` for the current bounded mapper and actual provider test scope.

Each document family now has its own issuer and format: teal utility bill, navy account ledger, monochrome payroll record, serif declaration form, and cream registry specimen. They deliberately share only the conspicuous invalid-demo notice and coherent client details. OCR is extraction, not authenticity verification.

Amelia and Daniel's printed account statement balances reference the synthetic 8 October 2026 source snapshot. Run and inspect the source import before claiming that the displayed CRM balance equals the statement. Priya and Lucas's financial statements are document-only examples before eligible accounts exist. A total wealth declaration includes other holdings and does not equal one checking-account balance.
