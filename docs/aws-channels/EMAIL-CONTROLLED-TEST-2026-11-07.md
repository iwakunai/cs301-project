# Shared email controlled-test activation - 7 November 2026

## First live mail checkpoint - 7 November, recorded12:35Asia/Singapore

The operator reports the first controlled plain-text email now appears in the intended client's sources list with status Awaiting review. This is operator-reported end-to-end arrival after a real send, not independent browser/API observation. Exact arrival latency, source count/ID, raw SES headers, message body, audit delivery, automatic AI/task state and duplicate handling were not separately inspected. No sender address or private content is retained in this receipt.

The existing SES/S3/SQS/adapter/CRM path successfully produced a visible source for this case; individual permission and authentication-negative cases remain unverified. The last deployment configuration remains acceptance=true/mime-q=true/publication=false; no setting changed for this test. User performed the authorized send and client preparation; assistant made no cloud write. Account426909276917/prod/ap-southeast-1, prior run's reused backend tag and full slices unchanged; no new source SHA/digest was supplied. Normal message/storage/KMS/queue/Lambda/SQL/audit costs apply. Preserve the unapproved source/original; no purge/replay/deletion or automatic approval.

Next requested test is a second controlled email with one small exploration-pack PDF, checking unclassified/held evidence and original access without classification, extracted-field writes, AI or approval. No PDF result has arrived yet. Audio/refusal/ownership/duplicates/KYC Reply-To and publication acceptance remain pending. Earlier pending-first-mail text below is historical at its stated checkpoint.


Recorded approximately12:32Asia/Singapore. User ran the reviewed manual Deploy apply after the supplied activation plan showed only foundation0/1/0 (receipt rule false->true) and workloads0/1/0 (mime-q mapping false->true). Account426909276917/prod/ap-southeast-1; complete slices core-audit,imports,channels,transcribe,reminders-kyc-notify,ai,textract retained. No assistant cloud write. Last independently verified source baseline04224fcf6ba69552e562e6723c2d5123f2386553; exact new run SHA/ID/start/end were not supplied.

## Prior paused readback

Operator Console confirmed active project set, disabled rule, TLS Required, scanning Enabled and recipient crm@inbox.itsag1t7.com. Filtered describe-receipt-rule output confirmed S3Action BucketName=g4t1-crm-prod-mime-426909276917 and ObjectKeyPrefix=raw/, with no receipt-action KmsKeyArn. Lambda trigger Disabled; mime-q and dlq-mime-q each0available/0inflight. Those counts preceded activation, not a current delivery-health measurement. No configuration changed during readback.

## Reported activation outcome

The new apply excerpt begins inside foundation outputs: stack.inbound_email provisioned=true, accepting=true and the shared address. Exact foundation update/completion lines are absent, so its actual resource count is not independently asserted. Workflow continuation reached migrations/images/workloads and finished.

Workloads explicitly completed mime-q enabled=false->true: Apply complete0added/1changed/0destroyed. email_intake remains available=false/address empty, so Agent address guidance and derived KYC Reply-To remain unpublished. Migrations pending:none. Backend unchanged, reused backend-82b1ffc8ea9ceb4406df91145c103375d5dc72d2; no fresh image digest or SPA release shown. Saved IAM policy contents and direct API/state/Lambda readback remain unavailable. Do not infer real SES/KMS/S3 delivery or CRM acceptance from the green workflow.

## First live test and remaining gates

User is preparing a separate fictional client under the current active Agent using an inbox they own, unique among saved clients, leaving grading examples unchanged. First test is one plain-text email with no attachments to the shared address; inspect the current owner's unapproved received EMAIL source after Refresh. No automatic AI/task/approval/KYC response is expected. Do not record private sender addresses, message bodies, raw MIME or provider exports in evidence. No message has been sent or accepted at this checkpoint.

After this test, verify actual SES verdict/header parsing, scoped KMS/S3 access, source/body/ownership and duplicate/refusal behavior, then document/audio classification and lineage. Publication stays false until acceptance; sandbox KYC outbound canary needs a controlled verified recipient, and replies must not mark KYC complete. Operational retry/backlog tests require explicit reviewed scope; no raw message polling, purge, replay or injected failure is implied.

Receiving is now configured to accept matching real mail, while the CRM address is hidden. Normal SES/S3/KMS/SQS/Lambda/SQL/audit usage and retained versions incur costs; files add existing Textract/Transcribe work. No new capacity/resource allocation or schema change is evidenced. To pause, keep resources present, set acceptance=false and availability=false, and pause only mime-q if processing must stop; review/apply that plan, preserve queues/originals/audit/history. No deletion/state rewrite or broad IAM change. Live acceptance and teammate documentation review remain open.
