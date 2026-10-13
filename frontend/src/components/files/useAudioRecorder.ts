import { useEffect, useRef, useState } from 'react';

export function useAudioRecorder(onFile: (file: File) => void, maxSeconds: number, maxBytes: number) {
  const [state, setState] = useState<'idle' | 'requesting' | 'recording' | 'paused' | 'stopping'>('idle');
  const [elapsed, setElapsed] = useState(0); const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const recorder = useRef<MediaRecorder | null>(null); const stream = useRef<MediaStream | null>(null);
  const request = useRef(0); const mounted = useRef(true); const callback = useRef(onFile); callback.current = onFile;
  const started = useRef<number | null>(null); const accumulated = useRef(0);
  const seconds = () => accumulated.current + (started.current === null ? 0 : (performance.now() - started.current) / 1000);
  const release = () => { stream.current?.getTracks().forEach(track => track.stop()); stream.current = null; };
  function stop(discard = false) {
    if (discard) { request.current++; if (recorder.current) recorder.current.onstop = null; }
    accumulated.current = seconds(); started.current = null;
    const active = recorder.current;
    if (active && active.state !== 'inactive') active.stop();
    release(); recorder.current = null;
    if (mounted.current) { setElapsed(Math.min(accumulated.current, maxSeconds)); setState(!discard && active ? 'stopping' : 'idle'); }
  }
  async function start() {
    if (state !== 'idle') return;
    setError(''); setNotice('');
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { setError('Microphone recording is unavailable. Choose an existing audio file instead.'); return; }
    const attempt = ++request.current; setState('requesting');
    try {
      const captured = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current || request.current !== attempt) { captured.getTracks().forEach(track => track.stop()); return; }
      stream.current = captured;
      const mime = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find(type => MediaRecorder.isTypeSupported(type));
      if (!mime) throw new Error('This browser cannot record a supported format. Upload MP3, M4A or WAV instead.');
      const active = new MediaRecorder(captured, { mimeType: mime, audioBitsPerSecond: 32000 });
      recorder.current = active; const chunks: BlobPart[] = []; let bytes = 0;
      active.ondataavailable = event => {
        if (event.data.size) { chunks.push(event.data); bytes += event.data.size; }
        if (bytes >= maxBytes - 4096 && active.state !== 'inactive') { setNotice('Recording stopped near the file-size limit. Review it before uploading.'); stop(); }
      };
      active.onerror = () => { setError('Recording was interrupted. Choose an existing audio file or try recording again.'); stop(true); };
      captured.getAudioTracks().forEach(track => { track.onended = () => { if (active.state !== 'inactive') { setNotice('The microphone disconnected. Review the captured audio before submitting.'); stop(); } }; });
      active.onstop = () => {
        if (!mounted.current || attempt !== request.current) return;
        const type = active.mimeType.split(';')[0];
        const blob = new Blob(chunks, { type });
        setState('idle');
        if (!blob.size) { setError('No audio was captured. Check your microphone and try again.'); return; }
        if (blob.size > maxBytes) { setError('The recording exceeds the available attachment size. Record a shorter clip or use direct audio upload.'); return; }
        callback.current(new File([blob], `synthetic-recording-${Date.now()}.${type === 'audio/ogg' ? 'ogg' : type === 'audio/mp4' ? 'm4a' : 'webm'}`, { type }));
      };
      accumulated.current = 0; started.current = performance.now(); setElapsed(0);
      active.start(500); setState('recording');
    } catch (failure: any) {
      release();
      if (mounted.current && attempt === request.current) {
        setState('idle');
        setError(failure.name === 'NotAllowedError' ? 'Microphone permission was not granted. Allow it in your browser settings, or choose an audio file.' : failure.name === 'NotFoundError' ? 'No microphone was found. Connect one or choose an audio file.' : failure.message || 'The microphone could not be opened. Choose an audio file instead.');
      }
    }
  }
  function togglePause() {
    const active = recorder.current; if (!active) return;
    if (active.state === 'recording') { accumulated.current = seconds(); started.current = null; active.pause(); setState('paused'); }
    else if (active.state === 'paused') { started.current = performance.now(); active.resume(); setState('recording'); }
  }
  useEffect(() => {
    if (state !== 'recording') return;
    const timer = window.setInterval(() => {
      const value = seconds(); setElapsed(Math.min(value, maxSeconds));
      if (value >= maxSeconds) { setNotice('The recording limit was reached. Your captured audio is ready to review.'); stop(); }
    }, 250);
    return () => window.clearInterval(timer);
  }, [state, maxSeconds]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; stop(true); }; }, []);
  return { state, elapsed, error, notice, start, stop, togglePause, active: state !== 'idle' };
}
