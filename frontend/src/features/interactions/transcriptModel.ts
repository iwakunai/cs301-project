import type { InteractionSource } from '../../types';

export type TranscriptBlock = { id: string; text: string; offset: number; start?: number; end?: number };
export type TranscriptAnchor = { status: 'matched' | 'ambiguous' | 'unmatched'; from?: number; to?: number; start?: number; end?: number };

/** Retain original text bytes/offsets. Invalid timing never manufactures alignment. */
export function transcriptDocument(source: InteractionSource) {
  const text = source.transcribedText || source.rawContent || '';
  const blocks: TranscriptBlock[] = [];
  let cursor = 0;
  let previousEnd = 0;
  for (const [index, segment] of (source.transcriptSegments || []).entries()) {
    const at = text.indexOf(segment.text, cursor);
    if (!segment.text || at < 0) continue;
    if (at > cursor) blocks.push({ id: `text-${cursor}`, text: text.slice(cursor, at), offset: cursor });
    const timed = Number.isFinite(segment.startSeconds) && Number.isFinite(segment.endSeconds)
      && segment.startSeconds >= previousEnd && segment.endSeconds > segment.startSeconds
      && (!source.durationSeconds || segment.endSeconds <= source.durationSeconds + .5);
    blocks.push({ id: `segment-${index}`, text: segment.text, offset: at,
      ...(timed ? {start: segment.startSeconds, end: segment.endSeconds} : {}) });
    if (timed) previousEnd = segment.endSeconds;
    cursor = at + segment.text.length;
  }
  if (cursor < text.length) blocks.push({ id: `text-${cursor}`, text: text.slice(cursor), offset: cursor });
  return { text, blocks };
}

function normalized(text: string) {
  let value = '';
  const offsets: number[] = [];
  for (let index = 0; index < text.length; index++) {
    const character = /\s/.test(text[index]) ? ' ' : text[index];
    if (character === ' ' && value.endsWith(' ')) continue;
    value += character; offsets.push(index);
  }
  return {value, offsets};
}

export function anchorQuote(text: string, blocks: TranscriptBlock[], quote: string): TranscriptAnchor {
  if (!quote.trim()) return {status:'unmatched'};
  const haystack = normalized(text);
  const needle = normalized(quote.trim()).value;
  const first = haystack.value.indexOf(needle);
  if (first < 0) return {status:'unmatched'};
  if (haystack.value.indexOf(needle, first + 1) >= 0) return {status:'ambiguous'};
  const from = haystack.offsets[first];
  const to = haystack.offsets[first + needle.length - 1] + 1;
  return selectionAnchor(blocks, from, to);
}

export function selectionAnchor(blocks: TranscriptBlock[], from: number, to: number): TranscriptAnchor {
  const first = blocks.find(block => from >= block.offset && from < block.offset + block.text.length);
  const last = blocks.find(block => to > block.offset && to <= block.offset + block.text.length);
  return {status:'matched', from, to, ...(first?.start !== undefined && last?.end !== undefined ? {start:first.start, end:last.end} : {})};
}

export function transcriptGaps(blocks: TranscriptBlock[]) {
  const timed = blocks.filter(block => block.start !== undefined && block.end !== undefined);
  return timed.slice(1).flatMap((block, index) => block.start! - timed[index].end! >= 5
    ? [{start:timed[index].end!,end:block.start!}] : []);
}

export function clock(seconds: number) {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
}

/** Human-readable context in the existing description field; no new server fields. */
export function taskExcerpt(description: string) {
  if (description.startsWith('Source excerpt: ')) return description.slice('Source excerpt: '.length);
  const label = '\nSource excerpt: ';
  if (description.includes(label)) return description.slice(description.lastIndexOf(label) + label.length);
  const legacy = description.lastIndexOf('Source: ');
  return legacy >= 0 ? description.slice(legacy + 8) : '';
}
