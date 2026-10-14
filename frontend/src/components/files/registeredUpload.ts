import { ApiClient, EvidenceUploadRegistration } from '../../api/types';
import { SelectedFile } from './fileRules';

// A lost PUT response is not evidence that the original was rejected.
// Retry the same single-use registration; renew only after explicit expiry.
export async function sendRegisteredFile(api: ApiClient, item: SelectedFile, register: () => Promise<EvidenceUploadRegistration>, update: (patch: Partial<SelectedFile>) => void) {
  let registration = item.registration;
  const accepted = async () => {
    try { await api.getEvidenceAccessUrl(registration!.evidenceId); return true; }
    catch (error: any) { if (error.status === 404 || error.code === 'ORIGINAL_UNAVAILABLE') return false; throw error; }
  };
  if (registration && item.status === 'uncertain') {
    try { if (await accepted()) return registration; }
    catch (error: any) { throw { ...error, uncertain: true, message: 'Acceptance could not be checked. Keep the original selected and check again when your connection is available.' }; }
  }
  if (!registration) { registration = await register(); update({ registration }); }
  try {
    await api.uploadFile(registration, item.file, progress => update({ progress }));
  } catch (error: any) {
    if (['UPLOAD_NETWORK', 'UPLOAD_TIMEOUT', 'UPLOAD_BOUND', 'UPLOAD_EXPIRED'].includes(error.code)) {
      try { if (await accepted()) return registration; }
      catch { throw { message: 'Acceptance could not be checked. Keep this file and choose Check outcome / retry when your connection is available.', uncertain: true }; }
      if (error.code === 'UPLOAD_EXPIRED') {
        registration = await register(); update({ registration });
        try { await api.uploadFile(registration, item.file, progress => update({ progress })); }
        catch (retryError: any) { throw { ...retryError, uncertain: ['UPLOAD_NETWORK', 'UPLOAD_TIMEOUT', 'UPLOAD_BOUND'].includes(retryError.code) }; }
      } else throw { ...error, uncertain: true, message: 'Acceptance is not confirmed. Check outcome / retry uses this same registration to avoid creating another original.' };
    } else throw error;
  }
  return registration;
}
