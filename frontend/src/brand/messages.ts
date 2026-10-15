/** Original interface copy. These lines are not attributed character quotations. */
export const brandTips = {
  workspace: 'A tidy ledger starts with a careful count.',
  records: 'Every good fortune starts with a good relationship.',
  import: 'Count twice. Reconcile once.',
  document: 'Even a fortune deserves a look at the fine print.',
  interaction: 'A sharp eye beats a hasty stamp.',
  upload: 'Keep the original. Every good ledger needs its source.',
};
export type TipContext = keyof typeof brandTips;
export const verifiedQuote = { text: 'smarter than the smarties', speaker: 'Scrooge McDuck', source: 'https://d23.com/did-you-know-nine-rich-facts-celebrating-uncle-scrooge/' };

export function failureCopy(error: { status?: number; code?: string; message?: string; outcomeUnknown?: boolean }) {
  const status = error.status;
  if (error.outcomeUnknown) return { title: 'The outcome is not confirmed', hint: '', recovery: 'Check the record or upload status before submitting again. A lost response does not prove the action failed.' };
  if (error.code === 'REQUEST_TIMEOUT') return { title: 'The request took too long', hint: 'That trip to the Money Bin took longer than expected.', recovery: 'Try refreshing this view. If you were saving, check the record before submitting again.' };
  if (error.code === 'NETWORK_UNAVAILABLE') return { title: 'Connection interrupted', hint: 'The route to the Money Bin is unavailable.', recovery: 'Check your connection, then try again. Offline detection does not establish whether the server is reachable.' };
  const copy: Record<number, [string, string, string]> = {
    400: ['Check the request', '', 'Review the details and correct the highlighted fields.'],
    401: ['Your session expired', 'Time for a fresh key to the Money Bin.', 'Sign in again to continue.'],
    403: ['This action is outside your access', 'This vault needs a different key.', 'Return to a page available to your role.'],
    404: ['The record is unavailable', 'This treasure map leads nowhere.', 'Return to your directory or refresh the list.'],
    409: ['This record changed', 'A newer entry reached the ledger first.', 'Refresh and review the current record before applying your changes.'],
    413: ['The file is too large', 'Too much treasure for one parcel.', 'Choose a file within the stated limit.'],
    415: ['This file format is not supported', 'This parcel needs different wrapping.', 'Choose one of the supported formats.'],
    422: ['A few details need another look', '', 'Review the specific validation message before continuing.'],
    429: ['Please wait before trying again', 'Even a busy duck needs a moment.', 'Wait for the request limit to reset.'],
    500: ['The request could not be completed', 'A muddle in the Money Bin.', 'Refresh the view. If a save was in progress, check the record before submitting again.'],
    502: ['The service could not be reached', 'The Money Bin connection needs attention.', 'Try again shortly. Check any pending save before resubmitting.'],
    503: ['The service is temporarily unavailable', 'The Money Bin is taking a short breather.', 'Try again shortly. Check any pending save before resubmitting.'],
    504: ['The service response took too long', 'That trip to the Money Bin took longer than expected.', 'Check the current record or job status before repeating an action.'],
  };
  const [title, hint, recovery] = copy[status || 0] || ['The request could not be completed', '', 'Review the message and refresh the view when ready.'];
  return { title, hint, recovery };
}
