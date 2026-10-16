import { useEffect, useMemo, useRef, useState } from 'react';
import { Pause, Play, Plus, RotateCcw, RotateCw } from 'lucide-react';
import type { InteractionSource } from '../../types';
import { clock, transcriptDocument, transcriptGaps, type TranscriptAnchor } from './transcriptModel';
import { useReviewAudio } from './useReviewAudio';

export type ReviewAnnotation = {key:string; title:string; anchor:TranscriptAnchor; kind:'suggested'|'selected'|'finding'};
export type ReviewSelection = {text:string; from:number; to:number};
type Props = {
  source:InteractionSource; annotations:ReviewAnnotation[];
  focus?:{key:string; serial:number}; onFocus:(key:string)=>void;
  selection:ReviewSelection|null; onSelection:(value:ReviewSelection|null)=>void;
  onAdd?:()=>void; locked?:boolean; editing?:boolean;
};

export function ReviewTranscript({source, annotations, focus, onFocus, selection, onSelection, onAdd, locked, editing}:Props) {
  const audio = useReviewAudio(source);
  const player = useRef<HTMLAudioElement>(null);
  const passageTrigger = useRef<HTMLElement | null>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const document = useMemo(()=>transcriptDocument(source),[source]);
  const gaps = useMemo(()=>transcriptGaps(document.blocks),[document]);
  const [time,setTime] = useState(0);
  const [duration,setDuration] = useState(source.durationSeconds || source.sourceMetadata.audioDurationSeconds || 0);
  const [playing,setPlaying] = useState(false);
  const [ready,setReady] = useState(false);
  const [playError,setPlayError] = useState('');
  const [follow,setFollow] = useState(true);
  const [showGaps,setShowGaps] = useState(false);
  const [passageTasks,setPassageTasks] = useState<ReviewAnnotation[]>([]);
  const [outOfView,setOutOfView] = useState(false);
  const active = document.blocks.find(block=>block.start !== undefined && time >= block.start && time < block.end!);
  function measureCurrent() {
    const root=transcript.current, block=active && root?.querySelector<HTMLElement>(`[data-block="${active.id}"]`);
    if(!root||!block||!root.clientHeight){setOutOfView(false);return;}
    const outer=root.getBoundingClientRect(), inner=block.getBoundingClientRect();
    setOutOfView(inner.top<outer.top-1 || inner.bottom>outer.bottom+1);
  }

  function revealBlock(id:string) {
    const root=transcript.current;
    const block=root?.querySelector<HTMLElement>(`[data-block="${id}"]`);
    if (!root || !block || !root.clientHeight) return;
    const top=block.getBoundingClientRect().top-root.getBoundingClientRect().top+root.scrollTop;
    const bottom=top+block.offsetHeight;
    if (top<root.scrollTop || block.offsetHeight>root.clientHeight) root.scrollTop=top;
    else if (bottom>root.scrollTop+root.clientHeight) root.scrollTop=bottom-root.clientHeight;
  }
  function seek(value:number) {
    if (!player.current || !ready) return;
    player.current.currentTime=Math.max(0,Math.min(value,duration || value));
    const position=player.current.currentTime;
    setTime(position);setFollow(true);
    if (selection) {onSelection(null);window.getSelection()?.removeAllRanges();}
    const timed=document.blocks.filter(block=>block.start!==undefined);
    // A seek must reveal its passage even while paused or after manual scrolling.
    // In uncovered intervals/end-of-recording show nearby text without inventing alignment.
    const block=timed.find(block=>position>=block.start!&&position<block.end!) || timed.find(block=>block.start!>position) || timed.at(-1);
    if (block) revealBlock(block.id);
  }
  useEffect(()=>{
    setReady(false); setPlayError(''); setPlaying(false);
    return ()=>{ player.current?.pause(); };
  },[audio.url]);
  useEffect(()=>{
    const pause = ()=>{player.current?.pause(); setReady(false);};
    window.addEventListener('crm-session-expired',pause); window.addEventListener('crm-ownership-lost',pause);
    return ()=>{window.removeEventListener('crm-session-expired',pause);window.removeEventListener('crm-ownership-lost',pause);};
  },[]);
  useEffect(()=>{
    if (!focus) return;
    const item = annotations.find(item=>item.key === focus.key);
    if (item?.anchor.from === undefined) return;
    const block = document.blocks.find(block=>item.anchor.from! >= block.offset && item.anchor.from! < block.offset + block.text.length);
    if (block) revealBlock(block.id);
    if (item.anchor.start !== undefined) seek(item.anchor.start);
  },[focus]);
  useEffect(()=>{
    if (follow && active && !selection && !editing) revealBlock(active.id);
    measureCurrent();
  },[active?.id,follow,playing,selection,editing]);
  useEffect(()=>{if(editing){setFollow(false);player.current?.pause();}},[editing]);
  useEffect(()=>{if(passageTasks.length)window.requestAnimationFrame(()=>transcript.current?.parentElement?.querySelector<HTMLButtonElement>('.review-passage-menu button')?.focus({preventScroll:true}));},[passageTasks]);
  function openPassage(items:ReviewAnnotation[],target:HTMLElement) {
    if(window.getSelection()?.toString().trim())return;
    passageTrigger.current=target;
    if(items.length===1)onFocus(items[0].key);
    else setPassageTasks(items);
  }

  function captureSelection(clear = false) {
    const value = window.getSelection();
    if (!value?.rangeCount || value.isCollapsed) { if (clear) onSelection(null); return; }
    const range = value.getRangeAt(0);
    if (!transcript.current?.contains(range.commonAncestorContainer)) return;
    const offset = (root:HTMLElement,node:Node,at:number)=>{
      const before = window.document.createRange(); before.selectNodeContents(root); before.setEnd(node,at);
      return Number(root.dataset.transcriptOffset) + before.toString().length;
    };
    const portions = [...transcript.current.querySelectorAll<HTMLElement>('[data-transcript-offset]')].filter(root=>range.intersectsNode(root)).map(root=>({
      from:root.contains(range.startContainer)?offset(root,range.startContainer,range.startOffset):Number(root.dataset.transcriptOffset),
      to:root.contains(range.endContainer)?offset(root,range.endContainer,range.endOffset):Number(root.dataset.transcriptOffset)+(root.textContent?.length||0),
    })).filter(part=>part.to>part.from);
    if (!portions.length) return;
    const from = portions[0].from;
    const to = portions[portions.length-1].to;
    const text = document.text.slice(from,to);
    if (text.trim()) {setFollow(false);onSelection({text,from,to});}
  }
  useEffect(()=>{
    const read = ()=>captureSelection();
    window.document.addEventListener('selectionchange',read);
    return ()=>window.document.removeEventListener('selectionchange',read);
  },[document,onSelection]);

  const markers = useMemo(()=>annotations.filter(item=>item.kind!=='finding'&&item.anchor.start!==undefined&&duration>0),[annotations,duration]);
  const trackBackground = useMemo(()=>{
    if (!duration) return 'linear-gradient(to right, #d2ded5, #d2ded5)';
    const clamp=(value:number)=>Math.max(0,Math.min(duration,value));
    const ranges=markers.map(item=>({start:clamp(item.anchor.start!),end:clamp(item.anchor.end??item.anchor.start!)}));
    const cuts=[...new Set([0,duration,clamp(time),...ranges.flatMap(range=>[range.start,range.end])])].sort((a,b)=>a-b);
    const stops=cuts.slice(0,-1).flatMap((from,index)=>{
      const to=cuts[index+1],middle=(from+to)/2;
      const color=ranges.some(range=>middle>=range.start&&middle<range.end)?'#9a6d1c':middle<time?'#17634f':'#d2ded5';
      return [`${color} ${from/duration*100}%`,`${color} ${to/duration*100}%`];
    });
    return `linear-gradient(to right, ${stops.join(', ')})`;
  },[markers,duration,time]);

  function textParts(text:string,from:number) {
    const cuts = new Set([0,text.length]);
    for (const item of annotations) if (item.anchor.from !== undefined && item.anchor.to !== undefined) {
      if (item.anchor.from < from + text.length && item.anchor.to > from) {
        cuts.add(Math.max(0,item.anchor.from-from)); cuts.add(Math.min(text.length,item.anchor.to-from));
      }
    }
    const unclear = /\[(?:inaudible|unintelligible|unrecognisable|unrecognizable|unclear)[^\]]*\]|<(?:inaudible|unintelligible|unrecognisable|unrecognizable|unclear)[^>]*>/gi;
    for (const match of text.matchAll(unclear)) {cuts.add(match.index!); cuts.add(match.index!+match[0].length);}
    const positions = [...cuts].sort((a,b)=>a-b);
    return positions.slice(0,-1).map((at,index)=>{
      const end = positions[index+1]; const value = text.slice(at,end);
      const matches = annotations.filter(item=>item.anchor.from !== undefined && item.anchor.from <= from+at && item.anchor.to! >= from+end);
      const kind = matches.some(item=>item.kind==='selected') ? 'selected' : matches.some(item=>item.kind==='suggested') ? 'suggested' : matches.length ? 'finding' : '';
      const tasks=matches.filter(item=>item.kind!=='finding');
      unclear.lastIndex = 0;
      return <span key={at} role={tasks.length?'button':undefined} tabIndex={tasks.length?0:undefined} aria-label={tasks.length?(tasks.length===1?`Open task: ${tasks[0].title}`:`Open ${tasks.length} tasks for this passage`):undefined} onClick={event=>{if(tasks.length)openPassage(tasks,event.currentTarget);}} onKeyDown={event=>{if(tasks.length&&!event.altKey&&(event.key==='Enter'||event.key===' ')){event.preventDefault();event.stopPropagation();openPassage(tasks,event.currentTarget);}}} className={`${kind ? `transcript-highlight transcript-highlight-${kind}` : ''} ${unclear.test(value) ? 'transcript-unclear' : ''}`}>{value}</span>;
    });
  }

  return <>
    {source.sourceMetadata.audioFileName && <section className="review-audio" aria-label="Recording player">
      <audio ref={player} src={audio.url} preload="metadata" onLoadedMetadata={event=>{const value=event.currentTarget.duration;if(Number.isFinite(value)&&value>0)setDuration(value);}} onCanPlay={()=>setReady(true)} onTimeUpdate={event=>setTime(event.currentTarget.currentTime)} onPlay={()=>setPlaying(true)} onPause={()=>setPlaying(false)} onEnded={()=>setPlaying(false)} onError={()=>{if(audio.url){setPlayError('This recording cannot be played in this browser. Try another browser or review the transcript.');setReady(false);}}} />
      <div className="review-audio-controls">
        <button type="button" className="review-play" disabled={!ready} aria-label={playing?'Pause recording':'Play recording'} onClick={()=>{if(playing)player.current?.pause();else {setFollow(true);void player.current?.play().catch(()=>setPlayError('Playback could not start. Press play to try again.'));}}}>{playing?<Pause size={19}/>:<Play size={19}/>}</button>
        <button type="button" aria-label="Back 10 seconds" disabled={!ready} onClick={()=>seek(time-10)}><RotateCcw size={17}/></button>
        <button type="button" aria-label="Forward 10 seconds" disabled={!ready} onClick={()=>seek(time+10)}><RotateCw size={17}/></button>
        <div className="review-audio-track"><input type="range" style={{backgroundImage:trackBackground}} aria-label="Recording position" aria-valuetext={`${clock(time)} of ${clock(duration)}`} aria-description={markers.length?'Highlighted sections contain tasks.':undefined} min={0} max={duration||1} step="0.1" value={Math.min(time,duration||1)} disabled={!ready || !duration} onChange={event=>seek(Number(event.target.value))}/></div>
        <span className="review-audio-time">{clock(time)} / {clock(duration)}</span>
        <select aria-label="Playback speed" defaultValue="1" onChange={event=>{if(player.current)player.current.playbackRate=Number(event.target.value);}}>{[.75,1,1.25,1.5,2].map(rate=><option key={rate} value={rate}>{rate}×</option>)}</select>
      </div>
      {audio.loading && <p role="status">Loading original recording…</p>}
      {(audio.error || playError) && <p role="alert">{audio.error || playError} <button type="button" onClick={audio.retry}>Reload audio</button></p>}
    </section>}
    <section className="review-transcript-pane" aria-label="Transcript" onKeyDown={event=>{if(event.key==='Escape'&&passageTasks.length){event.stopPropagation();setPassageTasks([]);passageTrigger.current?.focus({preventScroll:true});}}}>
      <header className="review-pane-heading"><h4>{source.transcribedText?'Transcript':'Source text'}</h4><div className="review-transcript-tools">
        {!follow&&outOfView&&active&&<button type="button" onClick={()=>{setFollow(true);revealBlock(active.id);measureCurrent();}}>Back to audio</button>}
        {onAdd && <button type="button" className={`review-add-task ${selection?'has-selection':''}`} aria-label={selection?'Add task from selection':'Add task manually'} disabled={locked} onPointerDown={()=>captureSelection()} onClick={()=>{player.current?.pause();onAdd();window.getSelection()?.removeAllRanges();}}><Plus size={19}/><span>{selection?'Use selection':'Add task'}</span></button>}
      </div></header>
      {source.transcribedText && !document.blocks.some(block=>block.start!==undefined) && <p className="review-subtle">Transcript timing is unavailable.</p>}
      {gaps.length>0 && <button type="button" className="review-gap-toggle" aria-expanded={showGaps} onClick={()=>setShowGaps(value=>!value)}>{showGaps?'Hide':'Review'} {gaps.length} audio gap{gaps.length===1?'':'s'}</button>}
      {passageTasks.length>0&&<div className="review-passage-menu" role="group" aria-label="Tasks for this passage"><p>{passageTasks.length} tasks for this passage</p>{passageTasks.map(item=><button key={item.key} type="button" onClick={()=>{setPassageTasks([]);onFocus(item.key);}}>{item.title}</button>)}<button type="button" onClick={()=>{setPassageTasks([]);passageTrigger.current?.focus({preventScroll:true});}}>Close task choices</button></div>}
      <div ref={transcript} className="review-transcript-text" tabIndex={0} aria-label="Transcript text" onPointerDown={()=>setFollow(false)} onPointerUp={()=>captureSelection(true)} onKeyUp={()=>captureSelection()} onWheel={()=>setFollow(false)} onTouchStart={()=>setFollow(false)} onScroll={measureCurrent} onKeyDown={event=>{if(['ArrowUp','ArrowDown','PageUp','PageDown','Home','End'].includes(event.key))setFollow(false);}}>
        {!document.text && <p>{source.transcriptionStatus==='FAILED'?'Transcription failed. Listen to the original and use manual review.':'Transcript text is not available yet.'}</p>}
        <p className={source.transcribedText?'review-transcript-flow':'review-source-flow'}>{document.blocks.map(block=>!block.text.trim() ? <span key={block.id} data-transcript-offset={block.offset}>{block.text}</span> : <span key={block.id} tabIndex={0} aria-keyshortcuts="Alt+Enter" title="Alt+Enter to select this passage" onKeyDown={event=>{if(event.altKey&&event.key==='Enter'){event.preventDefault();setFollow(false);onSelection({text:block.text,from:block.offset,to:block.offset+block.text.length});}}} data-block={block.id} className={`review-transcript-block ${active?.id===block.id?'is-playing':''}`}>
          {showGaps && gaps.filter(gap=>gap.end===block.start).map(gap=><button type="button" key={gap.start} className="review-gap" onClick={()=>seek(gap.start)}>No transcript for {clock(gap.start)}–{clock(gap.end)} · Replay</button>)}
          <span data-transcript-offset={block.offset}>{textParts(block.text,block.offset)}</span>
        </span>)}</p>
      </div>
    </section>
  </>;
}
