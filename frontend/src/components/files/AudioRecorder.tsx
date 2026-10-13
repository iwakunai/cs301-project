import React from 'react';
import { Mic, Pause, Play, Square } from 'lucide-react';
import { useAudioRecorder } from './useAudioRecorder';
import { clockTime } from './fileRules';

export function AudioRecorder({ recorder, maxSeconds, disabled, beforeStart }: {
  recorder: ReturnType<typeof useAudioRecorder>; maxSeconds: number; disabled?: boolean; beforeStart?: () => boolean;
}) {
  return <section className="audio-recorder" aria-label="Audio recorder">
    <strong>Record synthetic audio</strong><p className="capture-helper">Your browser will ask for microphone permission. Nothing is uploaded until you submit. Recording limit: {clockTime(maxSeconds)}.</p>
    <div className="audio-recorder-time" aria-label={`${clockTime(recorder.elapsed)} recorded`}>{clockTime(recorder.elapsed)} <span className="text-sm">/ {clockTime(maxSeconds)}</span></div>
    <p role="status">{recorder.state === 'requesting' ? 'Waiting for microphone permission…' : recorder.state === 'recording' ? 'Microphone recording is active' : recorder.state === 'paused' ? 'Recording paused' : recorder.state === 'stopping' ? 'Preparing the captured audio…' : 'Ready to record'}</p>
    {recorder.state === 'recording' && maxSeconds - recorder.elapsed <= 15 && <p role="status">Less than 15 seconds remain. Recording will stop automatically.</p>}
    {recorder.notice && <p role="status">{recorder.notice}</p>}{recorder.error && <p className="file-errors" role="alert">{recorder.error}</p>}
    <div className="audio-recorder-actions">
      {recorder.state === 'idle' ? <button type="button" disabled={disabled} className="task-button task-button-secondary" onClick={() => { if (!beforeStart || beforeStart()) void recorder.start(); }}><Mic size={16} />Start recording</button> : recorder.state === 'requesting' ? <button type="button" className="task-button task-button-secondary" onClick={() => recorder.stop(true)}>Cancel microphone request</button> : <><button type="button" disabled={recorder.state === 'stopping'} className="task-button task-button-secondary" onClick={recorder.togglePause}>{recorder.state === 'paused' ? <Play size={16} /> : <Pause size={16} />}{recorder.state === 'paused' ? 'Resume recording' : 'Pause recording'}</button><button type="button" disabled={recorder.state === 'stopping'} className="task-button task-button-secondary" onClick={() => recorder.stop()}><Square size={16} />Stop recording</button></>}
    </div>
  </section>;
}
