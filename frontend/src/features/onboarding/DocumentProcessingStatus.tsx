import React from 'react';
import type { DocumentOcrJob } from '../../types';

const stages = {
  QUEUED: ['Waiting to start', 'The original is saved. Other documents or automatic checks can delay the start. Refreshing does not restart the job.'],
  PREPARING: ['Checking the original', 'The saved document is being prepared for text recognition.'],
  CHECKING_SAVED_JOB: ['Checking the saved job', 'An automatic status check is pending. Keep the original; do not upload it again while the outcome is being checked.'],
  AWAITING_RESULT: ['Awaiting OCR result', 'Text recognition has started. Its result still needs to be collected before candidates appear.'],
  COLLECTING: ['Collecting the OCR result', 'Recognized text and candidate fields are being saved for your review.'],
} as const;

export function DocumentProcessingStatus({ job }: { job: DocumentOcrJob }) {
  const fallback = job.status === 'PENDING' ? 'QUEUED' : 'PREPARING';
  const [title, message] = stages[job.processingStage || fallback] || stages[fallback];
  const accepted = Date.parse(job.acceptedAt || job.createdAt);
  const seconds = Math.max(0, Math.floor((Date.now() - accepted) / 1000));
  const elapsed = seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  return <div role="status" className="review-help mt-3">
    <strong>{title}</strong>
    {Number.isFinite(accepted) && <span> - {elapsed} since the original was saved</span>}
    <p>{message} You can leave this section and return later. No completion time or queue position is available.</p>
  </div>;
}
