/**
 * Typed API Client Interface and Contract Specifications (/api/v1)
 */

import {
  AppUser,
  UserRole,
  ClientProfile,
  ClientStatus,
  RiskBand,
  RiskInputValues,
  BankAccount,
  Transaction,
  TransactionType,
  TransactionStatus,
  ImportRunSummary,
  InteractionSource,
  InteractionChannel,
  AiProposal,
  ApprovedInteraction,
  FollowUpTask,
  EvidenceObject,
  EvidenceDocumentType,
  DocumentOcrJob,
  OnboardingReview,
  OnboardingHistory,
  KycReviewWorkspace,
  ContactChannel,
  AuditEvent,
  AuditAction
} from '../types';

export interface ApiError {
  retryAfterSeconds?: number;
  outcomeUnknown?: boolean;
  status: number; // 400, 403, 404, 409, 422, 500
  code: string;
  message: string;
  details?: Record<string, string>;
  expectedVersion?: number;
  currentVersion?: number;
}

export interface PaginatedResult<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  hasMore: boolean;
  nextCursor?: string;
}

export interface AsyncAcceptedJob {
  jobId: string;
  statusUrl: string;
  message: string;
  acceptedAt: string;
}

export interface EvidenceUploadRegistration {
  evidenceId: string;
  jobId: string;
  directUploadUrl: string;
  requiredHeaders: Record<string, string>;
  expiresInSeconds: number;
  uploadMode?: 'S3_PRESIGNED';
  completionUrl?: string;
}

export interface ApiClient {
  listOperationsJobs(): Promise<Array<{ jobId: string; kind: string; status: string; attempts: number; error?: string }>>;
  listReminders(clientId: string): Promise<Array<{ id: string; taskId: string; title: string; status: string; createdAt: string; notice: string }>>;
  receiveChannelDemo(clientId: string, message: { channel: 'EMAIL' | 'WHATSAPP_MESSAGE'; title: string; text: string; messageId?: string; attachments?: Array<{ fileName: string; mimeType: string; documentType: EvidenceDocumentType; dataBase64: string }> }): Promise<InteractionSource>;
  // Session & Staff (F1)
  listUsers(roleFilter?: UserRole): Promise<AppUser[]>;
  provisionUser(data: { name: string; email: string; role: UserRole }): Promise<AppUser>;
  updateUser(id: string, updates: Pick<AppUser, 'name'>, expectedVersion: number): Promise<AppUser>;
  disableAndReassign(id: string, reassignToUserId: string | undefined, reason: string, expectedVersion: number): Promise<{ success: boolean; reassignedCount: number }>;
  requestPasswordRecovery(userId: string): Promise<{ sent: boolean; notice: string }>;

  // Clients & Profiles (F2)
  listClients(params?: {
    search?: string;
    status?: ClientStatus;
    riskBand?: RiskBand;
    page?: number;
    pageSize?: number;
  }): Promise<PaginatedResult<ClientProfile>>;
  getClient(id: string): Promise<ClientProfile>;
  createClient(data: {
    firstName: string;
    lastName: string;
    dateOfBirth: string;
    gender: ClientProfile['gender'];
    email: string;
    phone: string;
    address: string;
    city: string;
    state: string;
    country: string;
    postalCode: string;
  }): Promise<ClientProfile>;
  updateClient(id: string, data: Partial<ClientProfile>, expectedVersion: number): Promise<ClientProfile>;
  manualVerification(id: string, notes: string, expectedVersion: number): Promise<ClientProfile>;
  softDeleteClient(id: string, reason: string, expectedVersion: number): Promise<{ success: boolean }>;

  // Accounts (F2)
  listAccounts(clientId: string): Promise<BankAccount[]>;
  getAccount(id: string): Promise<BankAccount>;
  createAccount(clientId: string, data: {accountType: BankAccount['accountType']; currency: string; branch: string; initialDepositDecimal: string}): Promise<BankAccount>;
  closeAccount(accountId: string, reason: string, expectedVersion: number): Promise<{ success: boolean; message: string }>;

  // Transactions & Ingestion Runs (F3)
  listTransactions(
    accountId: string,
    params?: { type?: TransactionType; status?: TransactionStatus; cursor?: string; limit?: number }
  ): Promise<PaginatedResult<Transaction>>;
  listImportRuns(params?: { limit?: number; cursor?: string }): Promise<PaginatedResult<ImportRunSummary>>;
  getImportRun(id: string): Promise<ImportRunSummary>;
  startImportRun(date: string): Promise<ImportRunSummary>;

  // Interactions & AI Follow-ups (F4)
  listInteractionSources(clientId: string): Promise<InteractionSource[]>;
  getInteractionSource(clientId: string, sourceId: string): Promise<InteractionSource>;
  createInteractionSource(
    clientId: string,
    data: { channel: InteractionChannel; title: string; rawContent: string; metadata?: any }
  ): Promise<InteractionSource>;
  registerAudioUpload(clientId: string, fileName: string, fileSizeBytes: number, mimeType: string, sha256?: string): Promise<EvidenceUploadRegistration>;
  queueAiJob(clientId: string, sourceId: string, expectedVersion: number, expectedClientVersion: number): Promise<AsyncAcceptedJob>;
  retryAiSummary(clientId: string, proposalId: string, expectedVersion: number, expectedClientVersion: number): Promise<AsyncAcceptedJob>;
  getInteractionJob(clientId: string, jobId: string): Promise<{
    jobId: string;
    status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';
    progressPercent: number;
    proposalId?: string;
    error?: string;
  }>;
  getAiProposal(clientId: string, proposalId: string): Promise<AiProposal>;
  updateAiProposal(clientId: string, proposalId: string, updates: Partial<AiProposal>, expectedVersion: number): Promise<AiProposal>;
  reviewAiProposal(
    clientId: string,
    proposalId: string,
    decision: 'APPROVE' | 'REJECT' | 'CLARIFY',
    feedback: string | undefined,
    expectedVersion: number,
    expectedClientVersion: number
  ): Promise<{ approvedInteractionId?: string; status: string }>;
  manualSourceDecision(
    clientId: string,
    sourceId: string,
    decision: 'APPROVE' | 'REJECT',
    manualSummary: string,
    tasks: Array<{ title: string; description: string; dueDate: string; priority: 'LOW' | 'MEDIUM' | 'HIGH' }>,
    expectedVersion: number,
    expectedClientVersion: number
  ): Promise<{ approvedInteractionId?: string }>;
  listApprovedInteractions(clientId: string): Promise<ApprovedInteraction[]>;
  listFollowUpTasks(clientId: string): Promise<FollowUpTask[]>;
  /** Tasks for several of the Agent's own clients in one request (dashboard). */
  listFollowUpTasksForClients(clientIds: string[]): Promise<FollowUpTask[]>;
  createFollowUpTask(clientId: string, task: Omit<FollowUpTask, 'id' | 'createdAt' | 'updatedAt' | 'clientId' | 'version'>): Promise<FollowUpTask>;
  updateFollowUpTask(clientId: string, taskId: string, updates: Partial<FollowUpTask>, expectedVersion: number): Promise<FollowUpTask>;

  // Documents & Human Evidence Review (F5)
  registerEvidenceUpload(
    clientId: string,
    docType: EvidenceDocumentType,
    fileName: string,
    fileSizeBytes: number,
    mimeType: string,
    sha256?: string
  ): Promise<EvidenceUploadRegistration>;
  uploadFile(registration: EvidenceUploadRegistration, file: File, progressCallback?: (percent: number) => void): Promise<Pick<EvidenceObject, 'id' | 'uploadStatus' | 'uploadedAt'>>;
  getDocumentJob(clientId: string, jobId: string): Promise<DocumentOcrJob>;
  getOnboardingReview(clientId: string): Promise<OnboardingReview>;
  getOnboardingHistory(clientId: string, page?: number): Promise<OnboardingHistory>;
  classifyEvidence(clientId: string, evidenceId: string, documentType: EvidenceDocumentType, expectedVersion: number): Promise<{ evidenceId: string; documentType: EvidenceDocumentType; version: number }>;
  setDeclarations(clientId: string, notes: string, expectedVersion: number, structured?: NonNullable<OnboardingReview['structuredDeclarations']>): Promise<OnboardingReview>;
  reopenOnboarding(clientId: string, reason: string, expectedVersion: number): Promise<OnboardingReview>;
  decideOnboarding(
    clientId: string,
    decision: 'APPROVED' | 'REJECTED' | 'ADDITIONAL_EVIDENCE_REQUESTED',
    notes: string,
    candidateOverrides: Record<string, string>,
    expectedVersion: number,
    expectedClientVersion: number,
    candidateDecisions?: Array<{ candidateId: string; disposition: 'APPROVED' | 'REJECTED' | 'OVERRIDDEN'; value?: string; reason: string }>
  ): Promise<OnboardingReview>;
  getEvidenceAccessUrl(evidenceId: string): Promise<{ accessUrl: string; expiresInSeconds: number }>;

  // Risk, KYC & Completion (F6)
  getKycReview(clientId: string): Promise<KycReviewWorkspace>;
  saveRiskInputs(clientId: string, inputs: RiskInputValues, reason: string, expectedVersion: number): Promise<KycReviewWorkspace>;
  proposeRiskAssessment(clientId: string, expectedVersion: number): Promise<KycReviewWorkspace>;
  confirmRiskAssessment(
    clientId: string,
    confirmedBand: RiskBand,
    reason: string,
    nextReviewDate: string,
    expectedVersion: number
  ): Promise<KycReviewWorkspace>;
  recordContactAttempt(clientId: string, channel: ContactChannel, target: string, expectedVersion: number, contactEvidence?: string): Promise<KycReviewWorkspace>;
  recordClientResponse(clientId: string, evidenceNotes: string, expectedVersion: number, contactAttemptId: string): Promise<KycReviewWorkspace>;
  setKycHold(clientId: string, reason: string, expectedVersion: number): Promise<KycReviewWorkspace>;
  resolveKycHold(clientId: string, reason: string, expectedVersion: number): Promise<KycReviewWorkspace>;
  completeKycReview(
    clientId: string,
    confirmedBand: RiskBand,
    nextReviewDate: string,
    evidenceNotes: string,
    expectedVersion: number
  ): Promise<KycReviewWorkspace>;

  // Protected Audit (Feature 7 / Shared)
  queryAuditEvents(params?: {
    startDate?: string;
    endDate?: string;
    actor?: string;
    action?: AuditAction;
    outcome?: string;
    entityType?: string;
    cursor?: string;
    limit?: number;
  }): Promise<PaginatedResult<AuditEvent>>;
}
