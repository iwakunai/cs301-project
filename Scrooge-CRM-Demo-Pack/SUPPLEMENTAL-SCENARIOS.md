# Supplemental UHNW evidence scenarios

These six additional document families cover the bounded representative evidence categories in the full Feature 5 brief. Each includes actual HTML, PDF, PNG and JPEG originals in 07-uhnw-scenarios. All are fictional and visibly invalid. Upload a single format of each document; uploading every alternate representation creates deliberate duplicate evidence.

| Client / Agent | Filename | CRM document type | Intended case |
| --- | --- | --- | --- |
| Daniel Lim / Wei Ming | daniel-brokerage-portfolio | BROKERAGE_STATEMENT | SGD 3 million investment portfolio |
| Amelia Tan / Sarah | amelia-property-sale | PROPERTY_SALE_DOC | Gross sale SGD 3.5 million; net proceeds SGD 3.04 million |
| Lucas Wong / Wei Ming | lucas-business-ownership | BUSINESS_OWNERSHIP_DOC | 60% of one million issued shares |
| Lucas Wong / Wei Ming | lucas-company-financials | COMPANY_FINANCIAL_STATEMENT | Corporate profit, assets, liabilities and equity |
| Priya Raman / Sarah | priya-estate-distribution | INHERITANCE_GIFT_DOC | SGD 1.95 million net inheritance distribution |
| Daniel Lim / Wei Ming | daniel-employer-verification | EMPLOYER_LETTER | SGD 6,500 monthly gross income; SGD 78,000 recurring annual income |

Use these as separate onboarding cycles or explicitly changed synthetic declarations. The initial clients declare employment salary and salary savings. Investment liquidation, property proceeds, business ownership/dividends and inheritance intentionally differ from that baseline. Record the scenario's declared Source of Funds and Source of Wealth before comparison. Do not silently change authoritative client information to make evidence match.

Amelia's example declaration is SGD 4 million gross property sale. The specimen shows SGD 3.5 million gross sale and SGD 3.04 million net proceeds. Explain the SGD 500,000 gross-value mismatch and the difference between gross price and net received funds. The current narrow OCR mapper extracts basic labelled profile candidates and raw financial text; it does not yet provide a complete numerical property/portfolio/shareholding candidate model. Demonstrate the discrepancy by reading the original and recording a human decision; do not claim every financial field is automatically compared.

A portfolio statement does not prove liquidation or receipt; a cap table does not establish company market value; corporate profit is not personal dividends; an estate advice does not prove bank receipt. These deliberate evidence gaps support request-additional-evidence demonstrations. Optional supplemental evidence is not mandatory for every client and is not a statutory banking checklist.

All six rendered PNGs were visually inspected at full-page view: headings, tables, totals and synthetic notices are readable and uncut. render-receipt.json records one-A4-page layouts. Real existing worker-container Tesseract read Daniel's portfolio and Amelia's property statement; ocr-smoke-receipt.json contains actual provider text and correct sample totals. No fake OCR success or cloud service call was used. Other four specimens were visually checked but were not individually OCR tested.

Financial consistency: portfolio 1.2m + 1.5m + 0.3m = 3m; sale 3.5m - 0.45m - 0.01m = 3.04m; shares 600k + 250k + 150k = 1m and ownership 60% + 25% + 15% = 100%; profit 8m - 6.2m - 0.3m = 1.5m and assets 12m = liabilities 5m + equity 7m; estate 2m - 50k = 1.95m; monthly salary 6,000 + 500 = 6,500 and annual recurring income 6,500 × 12 = 78,000. All values are SGD.
