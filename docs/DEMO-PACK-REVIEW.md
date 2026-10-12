# Demo pack independent review — 8 October 2026

Reviewed the actual generated files and canonical seed/source configurations. No live database writes or AWS calls were performed by this reviewer.

## Results

All four client names, IDs, addresses and Agent ownership match the demo seed. Each client has six document categories in PNG, JPEG and PDF: passport, address proof, bank statement, payslip, wealth declaration and conditional corporate support. The current mandatory KYC checklist accepts passport or identity card plus address proof; the pack therefore provides both mandatory categories for every client. Additional categories demonstrate supporting evidence, not mandatory requirements for every client.

At review time there were 101 files. Every file is below the direct upload 20 MiB bound. The MIME email contains one 90,379-byte address proof PNG, correctly labelled PROOF_OF_ADDRESS and below the 1 MiB channel attachment total bound. All asset-inventory SHA-256 values matched.

Actual PNG pixels inspected for Amelia's passport and conflicting address specimen: prominent synthetic/invalid notices, readable labels, no text overlap. These are clean teaching specimens rather than realistic issuer replicas or a substitute for photographed-document evaluation.

Actual existing worker container providers, with MEDIA_OFFLINE=1 and cached weights, read Amelia's passport and address PNG correctly using Tesseract. Actual faster-whisper small decoded the 11.78-second voice memo and returned Amelia's request and concern, with the date rendered as “October 12th, 2026”. The recorded repeat inference time is in Demo-Real-Media-Review.json. No provider output was seeded or faked.

## Issues and limits

An accidental passport DOB 1990-04-15 versus seed DOB 1985-04-15 mismatch was found and reported. The root corrected all four seed dates to 1990-04-15 before this final file check. This matters because the current narrow OCR candidate mapper does not compare DOB automatically.

Spoken dates are not reliably transcribed to ISO YYYY-MM-DD. The AI task approval contract requires a verbatim ISO date. Use the supplied explicit-date written input to demonstrate a dated AI task; use voice memos to demonstrate real transcription, concern extraction and date ambiguity requiring human review. Do not claim the recording automatically creates a dated task.

Corrupt-document.png and corrupt-recording.webm are intentionally invalid decoder failure inputs. They must not be described as successful format-validation specimens. OCR cannot authenticate passports, classify fraud or certify financial facts. Speech recognition cannot identify speakers. Provider smoke is not evidence that every app workflow, AWS implementation, sustained load requirement or bank security requirement passed.

## Reset safety review

The reset script requires --execute-local-reset, checks the exact Compose project name, local APP_ENV, demo seed profile, fixed local PostgreSQL URL and /data/objects path, stops application writers, restricts SQL truncation to a declared table allowlist, removes only children of the checked object root and clears loopback Mailpit. Model volumes are retained. No AWS CLI or AWS resource deletion occurs. These checks were read; this reviewer did not execute the destructive reset. Remaining caveat: assertions are safety guards and must not be disabled with Python optimization options.

See DEMO-PACK-REVIEW.json for mechanical checks and Demo-Real-Media-Review.json for actual provider text.
