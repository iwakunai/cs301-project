import React, { useEffect, useRef } from 'react';
import { Alert } from '../UI';
export function SubmissionError({ message, title }: { message: string; title: string }) {
  const target = useRef<HTMLDivElement>(null);
  useEffect(() => { if (message) { target.current?.focus({ preventScroll: true }); target.current?.scrollIntoView({ block: 'nearest' }); } }, [message]);
  return message ? <div ref={target} tabIndex={-1}><Alert type="error" title={title}>{message}</Alert></div> : null;
}
