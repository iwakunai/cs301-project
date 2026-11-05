import { DIRECT_FILE_LIMIT } from './fileRules';

export async function audioChecksum(file: File): Promise<string> {
  if (file.size <= 0 || file.size > DIRECT_FILE_LIMIT) throw new Error('Choose a recording within 20 MiB.');
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
}
