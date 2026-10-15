import { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import type { InteractionSource } from '../../types';

const MAX_AUDIO_BYTES = 20 * 1024 * 1024;

/** Authenticated original only; bytes and object URLs stay in this mounted review. */
export function useReviewAudio(source: InteractionSource) {
  const api = useApi();
  const apiRef = useRef(api);
  apiRef.current = api;
  const [url, setUrl] = useState<string>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!source.sourceMetadata.audioFileName) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    let live = true;
    const revoke = () => { live = false; controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); setUrl(undefined); setLoading(false); };
    window.addEventListener('crm-session-expired', revoke);
    window.addEventListener('crm-ownership-lost', revoke);
    setLoading(true); setError(''); setUrl(undefined);
    void (async () => {
      try {
        const access = await apiRef.current.getEvidenceAccessUrl(source.id);
        if (!live) return;
        const endpoint = new URL(access.accessUrl, location.href);
        if (endpoint.protocol !== 'https:' && endpoint.origin !== location.origin) throw new Error('The original audio address is unavailable.');
        const response = await fetch(endpoint, {credentials: endpoint.origin === location.origin ? 'include' : 'omit', cache:'no-store', signal:AbortSignal.any([controller.signal,AbortSignal.timeout(30000)])});
        if (!response.ok) {
          if (response.status === 401) window.dispatchEvent(new Event('crm-session-expired'));
          if (response.status === 403 && endpoint.origin === location.origin) window.dispatchEvent(new Event('crm-ownership-lost'));
          throw new Error(`Original audio could not be loaded (${response.status}).`);
        }
        if (Number(response.headers.get('Content-Length')) > MAX_AUDIO_BYTES || !response.body) throw new Error('Original audio exceeds the supported size.');
        const reader = response.body.getReader();
        const chunks: Uint8Array<ArrayBuffer>[] = [];
        let size = 0;
        while (true) {
          const {done, value} = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > MAX_AUDIO_BYTES) { await reader.cancel(); throw new Error('Original audio exceeds the supported size.'); }
          chunks.push(new Uint8Array(value));
        }
        if (!size) throw new Error('Original audio is empty.');
        if (!live) return;
        objectUrl = URL.createObjectURL(new Blob(chunks, {type: response.headers.get('Content-Type') || 'audio/mpeg'}));
        setUrl(objectUrl);
      } catch (failure) {
        if (live) setError(failure instanceof DOMException && failure.name === 'TimeoutError' ? 'The recording took too long to load. Reload audio to try again.' : failure instanceof Error ? failure.message : 'Original audio is unavailable.');
      } finally { if (live) setLoading(false); }
    })();
    return () => { revoke(); window.removeEventListener('crm-session-expired', revoke); window.removeEventListener('crm-ownership-lost', revoke); };
  }, [source.id, source.sourceSha256, source.sourceMetadata.audioFileName, attempt]);
  return {url, error, loading, retry:() => setAttempt(value => value + 1)};
}
