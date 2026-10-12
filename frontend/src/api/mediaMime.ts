// Browser metadata is advisory; the backend still checks actual file signatures.
export function uploadMime(file: File): string {
  const mime = file.type.split(';')[0].toLowerCase();
  const extension = file.name.split('.').at(-1)?.toLowerCase() || '';
  const audio: Record<string, string> = { wav: 'audio/wav', webm: 'audio/webm', ogg: 'audio/ogg', mp3: 'audio/mpeg', m4a: 'audio/mp4', flac: 'audio/flac' };
  if (!mime || (mime === 'video/webm' && extension === 'webm') || mime.startsWith('audio/')) return audio[extension] || mime;
  return mime;
}
