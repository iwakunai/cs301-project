# Real document OCR and audio transcription locally

The Docker worker now reads actual accepted private uploads. **Tesseract OCR** reads PNG/JPEG/TIFF and rendered PDF pages; **faster-whisper** runs the multilingual `small` speech model on CPU with int8 precision. Neither inference path calls AWS or sends your uploaded bytes to a cloud AI service. These are real providers, not the earlier profile-copy/document/transcript fixtures. Use synthetic documents and recordings for this student project.

## Start and prepare the model once

```sh
docker compose up --build -d
docker compose exec worker-media python -m app.media warmup
```

Image building requires internet for public packages. The warmup command downloads public model weights from Hugging Face through faster-whisper; allow roughly 0.5 GB for the default small model, with some extra cache/metadata space. **This download retrieves a model; it does not upload recordings.** The named `models` volume survives container recreation. Downloading/model loading can take several minutes. OCR's English language data is installed in the image and needs no runtime download.

After warmup, require offline-only inference by setting `MEDIA_OFFLINE=1` in a local `.env` file and recreating the worker with `docker compose up -d worker-media`. With that switch an absent cache fails visibly; it never silently switches to fixture output. Default `MEDIA_OFFLINE=0` permits downloading missing model weights. Your choice does not change the local-only processing of media bytes. `WHISPER_MODEL=base` is a smaller, generally less accurate CPU option; only tiny/base/small and their English-only variants are allowed. Warm the cache again if changing models.

## Try it from the UI

An Agent uploads a document in the client's Evidence tab. The server binds the exact uploaded bytes, checksum and accepted version, saves a durable job, and returns immediately. The worker renders/decodes pages and records recognized text, page coordinates and confidence. The Agent compares the result with the retained original and approved profile. An OCR result **never changes a profile by itself**.

Field mapping is intentionally narrow: lines such as `First name: Synthetic`, `Last name: Person`, `Address: 10 Synthetic Street`, `Postal code: 123456`, `City: Singapore` and `Country: Singapore` become candidate fields. Only values actually read from a labelled line are mapped. Unlabelled passport layouts, handwriting, tables and multi-line addresses can produce useful raw text without reliably mapped fields. Inspect the raw output and original; do not treat missing fields as proof that the document is valid. OCR does not establish authenticity or detect forgery. Duplicate labels, low confidence and mismatches require human correction/review.

An Agent uploads a recording from the client's Interactions tab. Its durable job produces actual recognized text and timestamped segments. The source retains the original digest/version, model, language and duration. Read and correct recognition mistakes through the human interaction workflow before relying on the result. This version does not identify speakers, prove consent or distinguish staff from client statements. Source audio and full transcripts can contain PII: they stay within the current owner/role protected local store; the existing AI prompt masking is separate and does not anonymize those originals.

## Laptop limits and failure behavior

Windows and macOS run the Linux containers through Docker Desktop. A 16 GB laptop is a reasonable starting point; allocate about 6–8 GB to Docker, keep one worker, and run short test recordings first. A 32 GB laptop has more headroom. No NVIDIA GPU is required. Actual latency depends on CPU, Docker VM resources, recording length/language/noise and model choice; no 5-second or full-load SLA is claimed.

Limits: uploads at most 20 MiB; documents at most 10 pages, 20 million rendered pixels per page and 64,000 recognized characters; audio at most 10 minutes and 32,000 transcript characters. Each media subprocess has a 10-minute execution timeout. A media claim lasts 11 minutes and is fenced by attempt ID. Inference runs outside SQL transactions; the result commit checks current active owner, evidence version/digest and current claim again. A crashed worker's claim can be reclaimed after lease expiry. Malformed media, silence, missing model and timeout are explicit failed jobs with safe error messages. No fixture fallback, invented transcript or profile-derived OCR values are allowed. The separate media worker serializes AI/document/audio inference, while a general worker processes notifications/imports/audit/reminders so long inference does not block them. Production SQS concurrency/isolation still belongs to the AWS migration.

Recognized text and coordinates are private evidence, not safe telemetry. Error responses/logs do not contain decoder traces or extracted content. Local mounted files/SQL/cache are not at-rest KMS encryption or a malware sandbox. Provider libraries decode untrusted files with finite size/page/time bounds; synthetic-only scope still applies.

## Migration to AWS

Keep registration, exact original lineage, durable state, ownership checks, candidate/proposal DTOs and Agent decisions. Replace this local provider subprocess with the architecture's bounded Textract and Transcribe start/result/recovery adapters. Do not copy a 10-minute local inference request into the synchronous Core Lambda. Docker images can be deployed to Lambda only after Lambda entry/runtime/network/permissions/storage changes; the current Compose image is not that deployment. Local OCR/speech accuracy does not prove Textract/Transcribe output, Singapore residency, IAM/KMS, queue semantics or cloud cost.

## Verification

`backend/tests/test_media.py` includes a real synthetic PNG/PDF OCR check when native Tesseract is available. Other tests verify label provenance, corrupt input and timeout behavior. Domain acceptance tests use an explicit `TEST_OCR_ADAPTER`; they do not claim OCR accuracy.

`scripts/media-smoke.py`, run inside the worker, creates a synthetic image/PDF and uses installed eSpeak to create a spoken WAV. It invokes actual Tesseract and faster-whisper and verifies expected words, timestamps and original digests. See `Local-Media-Receipt.json` for an actual completed run when present; a script's existence alone is not a pass. This clean speech smoke is not a realistic accent/noise/handwriting evaluation.

Actual completed provider smoke: all four document formats plus WAV/WebM/Ogg passed with offline-only cached weights. The 7.67-second synthetic audio took about 8.6–11.1 seconds including process/model startup; peak child RSS was about 620 MiB on this test machine. One word was misrecognized in the WAV, demonstrating why review remains mandatory. These timings and memory are measurements of this small smoke only. See `Local-Media-Receipt.json`. Ready-to-upload synthetic examples are in `backend/fixtures/media/`.

The real HTTP end-to-end check is scripts/local/media-http-check.py; its receipt is Local-Media-HTTP-Receipt.json only after a successful running-stack check.

Official provider references: [faster-whisper CPU int8, cache and inference API](https://github.com/SYSTRAN/faster-whisper), [Tesseract TSV output](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html), [PDFium Python renderer](https://pypi.org/project/pypdfium2/).
