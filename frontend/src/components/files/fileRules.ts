import { EvidenceDocumentType } from '../../types';
import { EvidenceUploadRegistration } from '../../api/types';
import { uploadMime } from '../../api/mediaMime';

export const DIRECT_FILE_LIMIT = 20 * 1024 * 1024;
export const CHANNEL_FILE_LIMIT = 1024 * 1024;
export const DOCUMENT_CATEGORIES: Array<[EvidenceDocumentType, string]> = [
  ['PASSPORT', 'Passport'], ['IDENTITY_CARD', 'Identity card'], ['PROOF_OF_ADDRESS', 'Proof of address'],
  ['BANK_STATEMENT', 'Bank statement'], ['INCORPORATION_DOC', 'Incorporation / registry certificate'],
  ['PAYSLIP', 'Payslip'], ['SOURCE_OF_WEALTH_DECLARATION', 'Source of wealth declaration'],
  ['BROKERAGE_STATEMENT', 'Brokerage statement'], ['PROPERTY_SALE_DOC', 'Property sale document'],
  ['BUSINESS_OWNERSHIP_DOC', 'Business ownership document'], ['COMPANY_FINANCIAL_STATEMENT', 'Company financial statement'],
  ['INHERITANCE_GIFT_DOC', 'Inheritance / gift document'], ['EMPLOYER_LETTER', 'Employer letter']
];
const documentMimes: Record<string, string> = { pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', tif: 'image/tiff', tiff: 'image/tiff' };
export const AUDIO_MIMES = ['audio/mpeg', 'audio/mp4', 'audio/wav', 'audio/x-wav', 'audio/flac', 'audio/webm', 'audio/ogg'];
export const DOCUMENT_MIMES = ['application/pdf', 'image/png', 'image/jpeg', 'image/tiff'];
export const AUDIO_ACCEPT = '.mp3,.m4a,.wav,.flac,.webm,.ogg,' + AUDIO_MIMES.join(',');
export const DOCUMENT_ACCEPT = '.pdf,.png,.jpg,.jpeg,.tif,.tiff,' + DOCUMENT_MIMES.join(',');
export function fileMime(file: File) {
  const mime = uploadMime(file);
  return !mime || mime === 'application/octet-stream' ? documentMimes[file.name.split('.').at(-1)?.toLowerCase() || ''] || mime : mime === 'image/jpg' ? 'image/jpeg' : mime;
}
export const isAudio = (file: File) => AUDIO_MIMES.includes(fileMime(file));
export const fileSize = (bytes: number) => bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MiB` : `${(bytes / 1024).toFixed(1)} KiB`;
export const clockTime = (seconds: number) => `${Math.floor(seconds / 60)}:${Math.floor(seconds % 60).toString().padStart(2, '0')}`;
export type SelectedFile = {
  id: string; file: File; category?: EvidenceDocumentType;
  status?: 'selected' | 'uploading' | 'saved' | 'failed' | 'uncertain';
  progress?: number; error?: string; duration?: number; registration?: EvidenceUploadRegistration;
};
export function selectionError(file: File, mode: 'audio' | 'documents' | 'mixed', maxBytes = DIRECT_FILE_LIMIT) {
  if (!file.size) return 'This file is empty. Choose a file containing the original document or recording.';
  if (file.name.length > 200) return 'The filename is longer than 200 characters. Shorten the filename before selecting it.';
  if (file.size > maxBytes) {
    const formattedActual = fileSize(file.size);
    const formattedLimit = fileSize(maxBytes);
    if (formattedActual === formattedLimit) {
      return `This file is ${formattedActual} (${file.size.toLocaleString()} bytes), which exceeds the limit of ${formattedLimit} (${maxBytes.toLocaleString()} bytes).`;
    }
    return `This file is ${formattedActual}, which exceeds the limit of ${formattedLimit}.`;
  }
  const allowed = mode === 'audio' ? AUDIO_MIMES : mode === 'documents' ? DOCUMENT_MIMES : [...AUDIO_MIMES, ...DOCUMENT_MIMES];
  if (!allowed.includes(fileMime(file))) return mode === 'audio' ? 'Choose MP3, M4A, WAV, FLAC, WebM or Ogg audio.' : mode === 'documents' ? 'Choose PDF, TIFF, JPEG or PNG. Word documents are not supported.' : 'Choose a supported PDF/image or audio file. Other attachments are not supported.';
  return '';
}
export function readAttachment(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.onerror = () => reject(new Error(`Could not read ${file.name}. Remove it and select the original again.`));
    reader.readAsDataURL(file);
  });
}
