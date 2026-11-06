import { ApiClient, ApiError, EvidenceUploadRegistration } from './types';
import { AuthSession, LoginChallenge, SecuritySession } from '../auth/types';
import { EvidenceObject } from '../types';
import { cognitoMode, currentAccessToken, refresh } from '../auth/cognito';

const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1';
const id = encodeURIComponent;
const client = (clientId: string) => `/clients/${id(clientId)}`;
const query = (params?: object) => {
  const values = new URLSearchParams();
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== '') values.set(key, String(value));
  });
  return values.size ? `?${values}` : '';
};

// Cognito builds: bearer token, no cookies and therefore no CSRF token. Local builds: session cookie + CSRF.
async function authHeaders(method: string): Promise<Record<string, string>> {
  if (cognitoMode) {
    const token = currentAccessToken() || (await refresh() ? currentAccessToken() : null);
    return token ? { Authorization: `Bearer ${token}` } : {};
  }
  const csrf = document.cookie.split('; ').find(value => value.startsWith('csrf_token='))?.split('=')[1];
  return csrf && method !== 'GET' ? { 'X-CSRF-Token': decodeURIComponent(csrf) } : {};
}

export async function request<T>(path: string, method = 'GET', body?: unknown, additionalHeaders?: Record<string, string>, retried = false): Promise<T> {
  let response: Response;
  try { response = await fetch(`${baseUrl}${path}`, {
    method, credentials: cognitoMode ? 'omit' : 'include', cache: 'no-store', signal: AbortSignal.timeout(15000),
    headers: { 'Accept': 'application/json', ...additionalHeaders, ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...await authHeaders(method) },
    body: body === undefined ? undefined : JSON.stringify(body),
  }); } catch (cause) {
    const timeout = cause instanceof DOMException && ['TimeoutError', 'AbortError'].includes(cause.name);
    const outcomeUnknown = !['GET', 'HEAD'].includes(method.toUpperCase());
    throw { status: 0, code: timeout ? 'REQUEST_TIMEOUT' : 'NETWORK_UNAVAILABLE', outcomeUnknown,
      message: outcomeUnknown ? 'The response was lost. Check the record or upload status before submitting again; the action may have reached the server.' : timeout ? 'The request exceeded its 15-second time limit. Refresh this view to try again.' : 'The connection could not be completed. Check your connection and try again.' } satisfies ApiError;
  }
  let data: any = null;
  if (response.status !== 204) {
    try { data = await response.json(); } catch {
      if (response.ok) throw { status: 0, code: 'INVALID_RESPONSE', outcomeUnknown: !['GET', 'HEAD'].includes(method.toUpperCase()), message: 'The response could not be read. If you were saving, check the record before submitting again.' } satisfies ApiError;
    }
  }
  if (!response.ok) {
    const detail = data?.detail || data;
    // Token may have expired between the check and the call: refresh and retry reads once. Never mutations.
    if (cognitoMode && response.status === 401 && method === 'GET' && !retried && detail?.code === 'SESSION_EXPIRED' && await refresh()) {
      return request<T>(path, method, body, additionalHeaders, true);
    }
    if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('crm-session-expired'));
    if (cognitoMode && detail?.code === 'REAUTH_REQUIRED') window.dispatchEvent(new Event('crm-reauth-required'));
    if (detail?.code === 'STAFF_DISABLED') window.dispatchEvent(new Event('crm-session-expired'));
    if (detail?.code === 'FORBIDDEN_OWNERSHIP' && location.hash.startsWith('#client/')) {
      window.dispatchEvent(new Event('crm-ownership-lost'));
      location.hash = '#clients';
    }
    const retryHeader = response.headers.get('Retry-After');
    const retrySeconds = retryHeader ? /^\d+$/.test(retryHeader) ? Number(retryHeader) : Math.ceil((Date.parse(retryHeader) - Date.now()) / 1000) : 0;
    const failure: ApiError = { status: response.status, code: detail?.code || 'REQUEST_FAILED',
      retryAfterSeconds: Number.isFinite(retrySeconds) ? Math.max(0, Math.min(retrySeconds, 86400)) : undefined,
      outcomeUnknown: !['GET', 'HEAD'].includes(method.toUpperCase()) && response.status >= 500,
      message: detail?.code === 'REAUTH_REQUIRED' ? (cognitoMode ? 'For security, sign in again to confirm this change, then try again.' : 'Open Sign-in & security and verify your identity, then return here and try again.') : detail?.message || (typeof detail === 'string' ? detail : `Request failed (${response.status}).`),
      currentVersion: detail?.currentVersion, expectedVersion: detail?.expectedVersion };
    throw failure;
  }
  return data as T;
}

export const authApi = {
  session: () => request<AuthSession>('/auth/session'),
  login: (email: string, password: string, totp: string) => request<AuthSession>('/auth/login', 'POST', { email, password, totp }),
  start: (email: string, password: string) => request<LoginChallenge>('/auth/login/start', 'POST', { email, password }),
  challenge: () => request<LoginChallenge>('/auth/login/challenge'),
  loginSetup: () => request<{ secret: string; otpauthUri: string; expiresAt: number }>('/auth/login/setup', 'POST'),
  verify: (code: string, method: 'TOTP' | 'RECOVERY_CODE' = 'TOTP') => request<AuthSession>('/auth/login/verify', 'POST', { code, method }),
  cancel: () => request<void>('/auth/login/cancel', 'POST'),
  activity: () => request<AuthSession>('/auth/activity', 'POST', undefined, { 'X-User-Activity': '1' }),
  reauthenticate: (password: string, code: string) => request<AuthSession>('/auth/reauthenticate', 'POST', { password, code }),
  sessions: () => request<{ sessions: SecuritySession[] }>('/auth/sessions'),
  revokeSession: (sessionId: string) => request<void>(`/auth/sessions/${id(sessionId)}`, 'DELETE'),
  revokeOthers: () => request<void>('/auth/sessions/revoke-others', 'POST'),
  changePassword: (password: string) => request<void>('/auth/change-password', 'POST', { password }),
  setupMfa: () => request<{ secret: string; otpauthUri: string; expiresAt: number }>('/auth/mfa/setup', 'POST'),
  confirmMfa: (code: string) => request<{ recoveryCodes: string[]; notice: string }>('/auth/mfa/confirm', 'POST', { code }),
  recoveryCodes: () => request<{ recoveryCodes: string[]; notice: string }>('/auth/recovery-codes', 'POST'),
  logout: () => request<void>('/auth/logout', 'POST'),
};

export interface CloudMfaSetup { setupId: string; secret: string; otpauthUri: string; expiresAt: number }
export const cloudSecurityApi = {
  changePassword: (currentPassword: string, newPassword: string) => request<{ notice: string }>('/auth/cloud/change-password', 'POST', { currentPassword, newPassword }),
  setupMfa: () => request<CloudMfaSetup>('/auth/cloud/mfa/setup', 'POST'),
  confirmMfa: (setupId: string, code: string) => request<{ notice: string }>('/auth/cloud/mfa/confirm', 'POST', { setupId, code }),
  discardMfa: (setupId: string) => request<void>(`/auth/cloud/mfa/setup/${id(setupId)}`, 'DELETE'),
};

export const httpApiClient: ApiClient = {
  listOperationsJobs: () => request('/operations/jobs'),
  listReminders: clientId => request(`${client(clientId)}/reminders`),
  receiveChannelDemo: (clientId, message) => request(`${client(clientId)}/channel-demo`, 'POST', message),
  listUsers: role => request(`/users${query({ role })}`),
  provisionUser: data => request('/users', 'POST', data),
  updateUser: (userId, updates, expectedVersion) => request(`/users/${id(userId)}`, 'PATCH', { name: updates.name, expectedVersion }),
  disableAndReassign: (userId, reassignToUserId, reason, expectedVersion) => request(`/users/${id(userId)}/disable`, 'POST', { reassignToUserId, reason, expectedVersion }),
  requestPasswordRecovery: userId => request(`/users/${id(userId)}/password-recovery`, 'POST'),
  listClients: params => request(`/clients${query(params)}`),
  getClient: clientId => request(client(clientId)),
  createClient: data => request('/clients', 'POST', data),
  updateClient: (clientId, data, expectedVersion) => request(client(clientId), 'PATCH', { ...data, expectedVersion }),
  manualVerification: (clientId, notes, expectedVersion) => request(`${client(clientId)}/verify`, 'POST', { notes, expectedVersion }),
  softDeleteClient: (clientId, reason, expectedVersion) => request(client(clientId), 'DELETE', { reason, expectedVersion }),
  listAccounts: clientId => request(`${client(clientId)}/accounts`),
  getAccount: accountId => request(`/accounts/${id(accountId)}`),
  createAccount: (clientId, data) => request(`${client(clientId)}/accounts`, 'POST', data),
  closeAccount: (accountId, reason, expectedVersion) => request(`/accounts/${id(accountId)}/close`, 'POST', { reason, expectedVersion }),
  listTransactions: (accountId, params) => request(`/accounts/${id(accountId)}/transactions${query(params)}`),
  listImportRuns: params => request(`/import-runs${query(params)}`),
  getImportRun: runId => request(`/import-runs/${id(runId)}`),
  startImportRun: date => request('/import-runs', 'POST', { date }),
  listInteractionSources: clientId => request(`${client(clientId)}/interaction-sources`),
  getInteractionSource: (clientId, sourceId) => request(`${client(clientId)}/interaction-sources/${id(sourceId)}`),
  createInteractionSource: (clientId, data) => request(`${client(clientId)}/interaction-sources`, 'POST', data),
  registerAudioUpload: (clientId, fileName, fileSizeBytes, mimeType, sha256) => request(`${client(clientId)}/audio-uploads`, 'POST', { fileName, fileSizeBytes, mimeType, sha256 }),
  queueAiJob: (clientId, sourceId, expectedVersion, expectedClientVersion) => request(`${client(clientId)}/interaction-sources/${id(sourceId)}/ai-jobs`, 'POST', { expectedVersion, expectedClientVersion }),
  retryAiSummary: (clientId, proposalId, expectedVersion, expectedClientVersion) => request(`${client(clientId)}/ai-proposals/${id(proposalId)}/summary-jobs`, 'POST', { expectedVersion, expectedClientVersion }),
  getInteractionJob: (clientId, jobId) => request(`${client(clientId)}/interaction-jobs/${id(jobId)}`),
  getAiProposal: (clientId, proposalId) => request(`${client(clientId)}/ai-proposals/${id(proposalId)}`),
  updateAiProposal: (clientId, proposalId, updates, expectedVersion) => request(`${client(clientId)}/ai-proposals/${id(proposalId)}`, 'PATCH', { ...updates, expectedVersion }),
  reviewAiProposal: (clientId, proposalId, decision, feedback, expectedVersion, expectedClientVersion) => request(`${client(clientId)}/ai-proposals/${id(proposalId)}/review`, 'POST', { decision, feedback, expectedVersion, expectedClientVersion }),
  manualSourceDecision: (clientId, sourceId, decision, manualSummary, tasks, expectedVersion, expectedClientVersion) => request(`${client(clientId)}/interaction-sources/${id(sourceId)}/manual-decision`, 'POST', { decision, manualSummary, tasks, expectedVersion, expectedClientVersion }),
  listApprovedInteractions: clientId => request(`${client(clientId)}/approved-interactions`),
  listFollowUpTasks: clientId => request(`${client(clientId)}/tasks`),
  listFollowUpTasksForClients: clientIds => clientIds.length ? request(`/follow-up-tasks?${clientIds.map(value => `clientId=${id(value)}`).join('&')}`) : Promise.resolve([]),
  createFollowUpTask: (clientId, task) => request(`${client(clientId)}/tasks`, 'POST', task),
  updateFollowUpTask: (clientId, taskId, updates, expectedVersion) => request(`${client(clientId)}/tasks/${id(taskId)}`, 'PATCH', { ...updates, expectedVersion }),
  registerEvidenceUpload: (clientId, docType, fileName, fileSizeBytes, mimeType, sha256) => request(`${client(clientId)}/evidence-uploads`, 'POST', { documentType: docType, fileName, fileSizeBytes, mimeType, ...(sha256 ? { sha256 } : {}) }),
  uploadFile: (registration, file, progress) => uploadFile(registration, file, progress),
  getDocumentJob: (clientId, jobId) => request(`${client(clientId)}/document-jobs/${id(jobId)}`),
  getOnboardingReview: clientId => request(`${client(clientId)}/onboarding`),
  getOnboardingHistory: (clientId, page = 1) => request(`${client(clientId)}/onboarding/history?page=${page}`),
  classifyEvidence: (clientId, evidenceId, documentType, expectedVersion) => request(`${client(clientId)}/evidence/${id(evidenceId)}/document-type`, 'PUT', { documentType, expectedVersion }),
  setDeclarations: (clientId, notes, expectedVersion, structured) => request(`${client(clientId)}/onboarding/declarations`, 'PUT', { notes, expectedVersion, ...structured }),
  reopenOnboarding: (clientId, reason, expectedVersion) => request(`${client(clientId)}/onboarding/reopen`, 'POST', { reason, expectedVersion }),
  decideOnboarding: (clientId, decision, notes, candidateOverrides, expectedVersion, expectedClientVersion, candidateDecisions) => request(`${client(clientId)}/onboarding/decision`, 'PUT', { decision, notes, candidateOverrides, expectedVersion, expectedClientVersion, candidateDecisions }),
  getEvidenceAccessUrl: evidenceId => request(`/evidence/${id(evidenceId)}/access`),
  getKycReview: clientId => request(`${client(clientId)}/kyc`),
  saveRiskInputs: (clientId, inputs, reason, expectedVersion) => {
    const { pepIndicator, highRiskGeography, complexOwnership, multipleWealthSources, materialUnresolvedDiscrepancy, missingImportantEvidence } = inputs as any;
    return request(`${client(clientId)}/kyc/risk-inputs`, 'PUT', {
      pepIndicator: Boolean(pepIndicator),
      highRiskGeography: Boolean(highRiskGeography),
      complexOwnership: Boolean(complexOwnership),
      multipleWealthSources: Boolean(multipleWealthSources),
      materialUnresolvedDiscrepancy: Boolean(materialUnresolvedDiscrepancy),
      missingImportantEvidence: Boolean(missingImportantEvidence),
      reason,
      expectedVersion
    });
  },
  proposeRiskAssessment: (clientId, expectedVersion) => request(`${client(clientId)}/kyc/propose-risk`, 'POST', { expectedVersion }),
  confirmRiskAssessment: (clientId, confirmedBand, reason, nextReviewDate, expectedVersion) => request(`${client(clientId)}/kyc/confirm-risk`, 'PUT', { confirmedBand, reason, nextReviewDate, expectedVersion }),
  recordContactAttempt: (clientId, channel, target, expectedVersion, contactEvidence) => request(`${client(clientId)}/kyc/contacts`, 'POST', { channel, target, expectedVersion, contactEvidence }),
  recordClientResponse: (clientId, evidenceNotes, expectedVersion, contactAttemptId) => request(`${client(clientId)}/kyc/response`, 'POST', { evidenceNotes, expectedVersion, contactAttemptId }),
  setKycHold: (clientId, reason, expectedVersion) => request(`${client(clientId)}/kyc/hold`, 'POST', { reason, expectedVersion }),
  resolveKycHold: (clientId, reason, expectedVersion) => request(`${client(clientId)}/kyc/resolve-hold`, 'POST', { reason, expectedVersion }),
  completeKycReview: (clientId, confirmedBand, nextReviewDate, evidenceNotes, expectedVersion) => request(`${client(clientId)}/kyc/complete`, 'PUT', { confirmedBand, nextReviewDate, evidenceNotes, expectedVersion }),
  queryAuditEvents: params => request(`/audit-events${query(params)}`),
};

function uploadFile(registration: EvidenceUploadRegistration, file: File, progress?: (percent: number) => void): Promise<Pick<EvidenceObject, 'id' | 'uploadStatus' | 'uploadedAt'>> {
  if (registration.uploadMode === 'S3_PRESIGNED') return uploadCloudAudio(registration, file, progress);
  return new Promise((resolve, reject) => {
    const upload = new XMLHttpRequest();
    upload.open('PUT', registration.directUploadUrl);
    upload.timeout = 120000;
    const sameOrigin = new URL(registration.directUploadUrl, location.href).origin === location.origin;
    upload.withCredentials = sameOrigin && !cognitoMode;
    const bearer = cognitoMode && sameOrigin ? currentAccessToken() : null;
    if (bearer) upload.setRequestHeader('Authorization', `Bearer ${bearer}`);
    if (upload.withCredentials) {
      const csrf = document.cookie.split('; ').find(value => value.startsWith('csrf_token='))?.split('=')[1];
      if (csrf) upload.setRequestHeader('X-CSRF-Token', decodeURIComponent(csrf));
    }
    Object.entries(registration.requiredHeaders).forEach(([name, value]) => upload.setRequestHeader(name, value));
    upload.upload.onprogress = event => { if (event.lengthComputable) progress?.(Math.round(event.loaded / event.total * 100)); };
    upload.onerror = () => reject({ status: 0, code: 'UPLOAD_NETWORK', message: 'Upload connection failed. Check whether the original was accepted before retrying.' });
    upload.ontimeout = () => reject({ status: 0, code: 'UPLOAD_TIMEOUT', message: 'Upload response timed out. Check whether the original was accepted before retrying.' });
    upload.onabort = () => reject({ status: 0, code: 'UPLOAD_NETWORK', message: 'The transfer was interrupted. Its acceptance is not confirmed.' });
    upload.onload = () => {
      let data; try { data = upload.responseText ? JSON.parse(upload.responseText) : null; } catch { data = null; }
      if (upload.status >= 200 && upload.status < 300) resolve(data);
      else {
        if (upload.status === 401) window.dispatchEvent(new Event('crm-session-expired'));
        const detail = data?.detail || data;
        if (detail?.code === 'STAFF_DISABLED') window.dispatchEvent(new Event('crm-session-expired'));
        if (detail?.code === 'FORBIDDEN_OWNERSHIP' && location.hash.startsWith('#client/')) {
          window.dispatchEvent(new Event('crm-ownership-lost'));
          location.hash = '#clients';
        }
        reject({ ...(data?.detail || data || {}), status: upload.status, code: upload.status >= 500 || upload.status === 0 ? 'UPLOAD_NETWORK' : data?.detail?.code || data?.code || 'UPLOAD_REJECTED', message: data?.detail?.message || data?.message || `Upload rejected (${upload.status}).` });
      }
    };
    upload.send(file);
  });
}

async function uploadCloudAudio(registration: EvidenceUploadRegistration, file: File, progress?: (percent: number) => void): Promise<Pick<EvidenceObject, 'id' | 'uploadStatus' | 'uploadedAt'>> {
  const completionPath = `/uploads/${encodeURIComponent(registration.evidenceId)}/complete`;
  if (registration.completionUrl !== `/api/v1${completionPath}` || !/^https:\/\//.test(registration.directUploadUrl)) {
    throw { status: 422, code: 'UPLOAD_REGISTRATION_INVALID', message: 'The upload registration is invalid. Keep your selected file.' };
  }
  const complete = async (versionId?: string) => {
    try { return await request<Pick<EvidenceObject, 'id' | 'uploadStatus' | 'uploadedAt'>>(completionPath, 'POST', versionId ? { versionId } : {}); }
    catch (error: any) {
      if (error.outcomeUnknown) throw { ...error, code: 'UPLOAD_NETWORK' };
      throw error;
    }
  };
  try { return await complete(); } catch (error: any) {
    if (error.status !== 404 || error.code !== 'ORIGINAL_UNAVAILABLE') throw error;
  }
  let version: string | undefined;
  try {
    version = await new Promise<string | undefined>((resolve, reject) => {
      const upload = new XMLHttpRequest();
      upload.open('PUT', registration.directUploadUrl);
      upload.timeout = 120000;
      upload.withCredentials = false;
      Object.entries(registration.requiredHeaders).forEach(([name, value]) => {
        if (['authorization', 'cookie', 'x-csrf-token', 'content-length'].includes(name.toLowerCase())) throw new Error('Invalid upload header.');
        upload.setRequestHeader(name, value);
      });
      upload.upload.onprogress = event => { if (event.lengthComputable) progress?.(Math.round(event.loaded / event.total * 100)); };
      const uncertain = () => reject({ status: 0, code: 'UPLOAD_NETWORK', outcomeUnknown: true, message: 'The upload response was lost. Keep this registration while its acceptance is checked.' });
      upload.onerror = uncertain; upload.ontimeout = uncertain; upload.onabort = uncertain;
      upload.onload = () => {
        if (upload.status >= 200 && upload.status < 300) resolve(upload.getResponseHeader('x-amz-version-id') || undefined);
        else reject({ status: upload.status, code: 'UPLOAD_REJECTED', message: `File upload was rejected (${upload.status}).`, outcomeUnknown: upload.status === 412 || upload.status >= 500 });
      };
      upload.send(file);
    });
  } catch (transfer: any) {
    try { return await complete(); } catch (reconcile: any) {
      if (reconcile.status === 404 && reconcile.code === 'ORIGINAL_UNAVAILABLE') throw { ...transfer, code: transfer.outcomeUnknown ? 'UPLOAD_NETWORK' : transfer.code };
      throw reconcile;
    }
  }
  return complete(version);
}
