export function failureCopy(error: { status?: number; code?: string; message?: string; outcomeUnknown?: boolean }) {
  const status = error.status;
  if (error.outcomeUnknown) return { title: 'The outcome is not confirmed', recovery: 'Check the record or upload status before submitting again. A lost response does not prove the action failed.' };
  if (error.code === 'REQUEST_TIMEOUT') return { title: 'The request took too long', recovery: 'Try refreshing this view. If you were saving, check the record before submitting again.' };
  if (error.code === 'NETWORK_UNAVAILABLE') return { title: 'Connection interrupted', recovery: 'Check your connection, then try again. Offline detection does not establish whether the server is reachable.' };
  const copy: Record<number, [string, string]> = {
    400: ['Check the request', 'Review the details and correct the highlighted fields.'],
    401: ['Your session expired', 'Sign in again to continue.'],
    403: ['This action is outside your access', 'Return to a page available to your role.'],
    404: ['The record is unavailable', 'Return to your directory or refresh the list.'],
    409: ['This record changed', 'Refresh and review the current record before applying your changes.'],
    413: ['The file is too large', 'Choose a file within the stated limit.'],
    415: ['This file format is not supported', 'Choose one of the supported formats.'],
    422: ['A few details need another look', 'Review the specific validation message before continuing.'],
    429: ['Please wait before trying again', 'Wait for the request limit to reset.'],
    500: ['The request could not be completed', 'Refresh the view. If a save was in progress, check the record before submitting again.'],
    502: ['The service could not be reached', 'Try again shortly. Check any pending save before resubmitting.'],
    503: ['The service is temporarily unavailable', 'Try again shortly. Check any pending save before resubmitting.'],
    504: ['The service response took too long', 'Check the current record or job status before repeating an action.'],
  };
  const [title, recovery] = copy[status || 0] || ['The request could not be completed', 'Review the message and refresh the view when ready.'];
  return { title, recovery };
}
