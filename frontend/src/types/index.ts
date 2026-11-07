/**

 * CS301 CRM Domain and Contract Types

 * Provisional DTOs representing the proposed /api/v1 contracts.

 */



export type UserRole = 'ROOT' | 'ADMIN' | 'AGENT';



export interface AppUser {
  identityProvider?: 'staff' | 'assessment';

  version?: number;

  id: string;

  name: string;

  email: string;

  role: UserRole;

  status: 'ACTIVE' | 'PENDING' | 'DISABLED' | 'ERROR';

  assignedClientCount?: number;

  lastLoginAt: string;

  createdAt: string;

  updatedAt: string;

}



export type Gender = 'Male' | 'Female' | 'Non-binary' | 'Prefer not to say';



export type ClientStatus = 'ACTIVE' | 'INACTIVE' | 'DORMANT' | 'DELETED';

export type VerificationStatus = 'UNVERIFIED' | 'VERIFIED' | 'PENDING_REVIEW' | 'REJECTED';

export type RiskBand = 'LOW' | 'MEDIUM' | 'HIGH';



export interface ClientProfile {

  id: string;

  version: number;

  assignedAgentName: string;

  firstName: string;

  lastName: string;

  dateOfBirth: string; // YYYY-MM-DD

  gender: Gender;

  email: string;

  phone: string;

  address: string;

  city: string;

  state: string;

  country: string;

  postalCode: string;

  status: ClientStatus;

  verificationStatus: VerificationStatus;

  riskBand: RiskBand;
  riskConfirmed?: boolean;
  riskStatus?: 'CONFIRMED' | 'AWAITING_REVIEW';

  createdAt: string;

  updatedAt: string;

}



export type AccountType = 'CHECKING' | 'HIGH_YIELD_SAVINGS' | 'BUSINESS_OPERATING' | 'MULTI_CURRENCY';

export type AccountStatus = 'ACTIVE' | 'DORMANT' | 'FROZEN' | 'CLOSED';



export interface BankAccount {

  version?: number;

  id: string;

  clientId: string;

  accountType: AccountType;

  accountNumber: string;

  status: AccountStatus;

  currency: string;

  balanceDecimal: string; // Decimal string e.g. "125400.50" - NO floating point math

  balanceFormatted: string; // e.g. "125,400.50 SGD"

  openingDate: string;

  initialDepositDecimal: string;

  branch: string;

  snapshotTimestamp: string;

  isStaleSnapshot?: boolean;

}



export type TransactionType = 'CREDIT' | 'DEBIT' | 'FEE' | 'INTEREST' | 'DIVIDEND' | 'TAX';

export type TransactionStatus = 'POSTED' | 'PENDING' | 'REVERSED';



export interface Transaction {

  type: TransactionType;

  amountDecimal: string;

  currency: string;

  amountFormatted: string;

  description: string;

  bookingDate: string;

  valueDate: string;

  status: TransactionStatus;

  referenceId: string;

}



export type ImportRunStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'PARTIAL' | 'FAILED';



export interface ImportRunSummary {

  id: string;

  sourceFilename: string;

  status: ImportRunStatus;

  startedAt: string;

  completedAt?: string;

  progressPercent: number;

  // Owned projection counters (for Agent) vs operational metadata (for Admin/Root)

  acceptedCount: number;

  rejectedCount: number;

  totalRecordsProcessed: number;

  // Present on runs imported after the per-day export change. acceptedCount = newCount + unchangedCount.
  // newRecordRefs lists source reference IDs only (no amounts or descriptions).
  newCount?: number;

  unchangedCount?: number;

  newRecordRefs?: string[];

  // The export object the run was built from; null when no export file existed for that day.
  sourceObject?: string | null;

  failureReason?: string;

  rejectionDetails?: Array<{

    recordRef: string;

    reason: string;

  }>;

}



export type InteractionChannel = 'IN_PERSON' | 'PHONE_AUDIO' | 'EMAIL' | 'WHATSAPP_MESSAGE' | 'INTERNAL_NOTE';



export interface InteractionSource {
  captureOrigin?: 'RECEIVED_EMAIL' | 'STAFF_ENTERED';
  attachmentRefusals?: Array<{ fileName: string; code: string }>;
  transcriptionNotice?: string | null;
  attachmentIds?: string[];
  attachmentNotice?: string;

  id: string;

  clientId: string;

  channel: InteractionChannel;

  title: string;

  rawContent: string;

  sourceMetadata: {

    sender?: string;

    recipient?: string;

    timestamp: string;

    audioDurationSeconds?: number;

    audioFileName?: string;

    externalMessageId?: string;

  };

  transcriptionJobId?: string;

  transcriptionStatus?: 'NONE' | 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';

  transcribedText?: string;

  provider?: string;

  model?: string;

  language?: string;

  durationSeconds?: number;

  sourceSha256?: string;

  transcriptSegments?: Array<{ startSeconds: number; endSeconds: number; text: string }>;

  aiProposalId?: string;

  aiStatus: 'NONE' | 'AI_REQUESTED' | 'GENERATING' | 'PROPOSAL_READY' | 'APPROVED' | 'REJECTED' | 'FAILED';

  aiError?: string;

  aiStale?: boolean;

  transcriptionError?: string;

  version: number;

  createdAt: string;

}



export interface AiProposal {
  taskDraftStatus?: 'READY' | 'PARTIAL' | 'FALLBACK' | 'EMPTY';
  summaryStatus?: 'READY' | 'UNAVAILABLE' | 'MANUAL';
  summaryNotice?: string | null;
  summaryRetryable?: boolean;
  summaryJobId?: string;
  summaryStatements?: Array<{ text: string; sourceFactIds: string[] }>;
  reviewIssues?: Array<{ id: string; kind: 'SOURCE_COVERAGE' | 'SUMMARY' | 'TASK_GUIDANCE' | 'TASK_UNCERTAINTY'; message: string; blocking: boolean; sourceQuote?: string }>;
  reviewIssueResolutions?: Array<{ issueId: string; disposition: 'RESOLVED' | 'EXCLUDED'; note: string }>;
  sourceVersion?: number;

  coverageNotice?: string | null;

  provider?: string;

  structuredFacts?: Array<{ factId?: string; category: string; quote: string; speaker?: 'AGENT' | 'CLIENT' | 'UNKNOWN' }>;

  ambiguities?: string[];
  dismissedUndatedTaskQuotes?: string[];
  proposedUndatedTasks?: Array<{title: string; description: string; sourceQuote: string; sourceCategory: string; speaker: string; draftMethod?: 'MODEL' | 'SOURCE'; extractionMethod?: 'MODEL_EXTRACTED' | 'SOURCE_DATE_RECOVERY'; deadlineText: string | null; clarificationRequired: string[]; suggestedDueDate?: string | null; dateClarificationReason?: string | null; dateProvenance?: { sourceText: string; yearSource: string; anchorTimestamp?: string; anchorField?: string; needsAgentConfirmation: boolean } | null}>;

  id: string;

  sourceId: string;

  clientId: string;

  version: number;

  status: 'DRAFT' | 'APPROVED' | 'REJECTED' | 'CLARIFICATION_REQUESTED';

  proposedSummary: string;

  sourceEvidenceQuotes: string[];

  proposedClientFields: Partial<Pick<ClientProfile, 'phone' | 'email' | 'address' | 'city' | 'postalCode'>>;

  proposedFollowUpTasks: Array<{

    title: string;

    description: string;

    dueDate: string;

    priority: 'LOW' | 'MEDIUM' | 'HIGH';

  }>;

  staffFeedback?: string;

  createdAt: string;

  reviewedAt?: string;

}



export interface ApprovedInteraction {

  id: string;

  clientId: string;

  sourceId?: string;

  title: string;

  channel: InteractionChannel;

  summary: string;

  keyPoints: string[];

  approvedByStaffId?: string;

  approvedByStaffName: string;

  timestamp: string;

}



export type TaskStatus = 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED';



export interface FollowUpTask {

  version?: number;

  id: string;

  clientId: string;

  title: string;

  description: string;

  status: TaskStatus;

  priority: 'LOW' | 'MEDIUM' | 'HIGH';

  dueDate: string;

  inAppReminderEnabled: boolean;

  reminderNotice: string;

  linkedInteractionId?: string;

  createdAt: string;

  updatedAt: string;

}



export type EvidenceDocumentType = 'IDENTITY_CARD' | 'PASSPORT' | 'PROOF_OF_ADDRESS' | 'BANK_STATEMENT' | 'INCORPORATION_DOC' | 'PAYSLIP' | 'SOURCE_OF_WEALTH_DECLARATION' | 'BROKERAGE_STATEMENT' | 'PROPERTY_SALE_DOC' | 'BUSINESS_OWNERSHIP_DOC' | 'COMPANY_FINANCIAL_STATEMENT' | 'INHERITANCE_GIFT_DOC' | 'EMPLOYER_LETTER';



export interface EvidenceObject {

  id: string;

  clientId: string;

  documentType: EvidenceDocumentType;

  fileName: string;

  fileSizeBytes: number;

  mimeType: string;

  uploadStatus: 'REGISTERED' | 'UPLOAD_IN_PROGRESS' | 'UPLOADED' | 'REJECTED';

  s3Key: string;

  directUploadUrl?: string;

  viewAccessUrl?: string;

  registeredAt: string;

  uploadedAt?: string;

}



export interface OcrCandidateExtraction {
  reviewReasons?: ('LOW_OCR_CONFIDENCE' | 'LAYOUT_REVIEW' | 'REPEATED_FIELD' | 'CONFLICTING_VALUES' | 'PARSE_ISSUE')[];
  decisionReason?: string;
  reviewedAt?: string;
  valueType?: 'TEXT' | 'DATE' | 'MONEY' | 'PERCENT';
  incomePeriod?: 'ANNUAL' | 'MONTHLY' | 'UNKNOWN' | null;
  normalizedValue?: string | null;
  currency?: string | null;
  parseIssue?: string | null;
  documentType?: EvidenceDocumentType;

  candidateId?: string;

  fieldKey: string;

  fieldLabel: string;

  extractedValue: string;

  currentApprovedValue: string;

  confidencePercent: number;

  pageNumber: number;

  boundingBoxLabel: string;

  isMismatch: boolean;

  isLowConfidence: boolean;

  disposition: 'PENDING_REVIEW' | 'APPROVED' | 'REJECTED' | 'OVERRIDDEN';

  overrideValue?: string;

  sourceQuote?: string;

  sourceSha256?: string;

  sourceVersion?: number;

}



export interface DocumentOcrJob {
  acceptedAt?: string;
  processingStage?: 'QUEUED' | 'PREPARING' | 'CHECKING_SAVED_JOB' | 'AWAITING_RESULT' | 'COLLECTING';
  fileName?: string;

  jobId: string;

  evidenceId: string;

  clientId: string;

  status: 'PENDING' | 'RUNNING' | 'PARTIAL' | 'COMPLETED' | 'FAILED';

  progressPercent: number;

  createdAt: string;

  completedAt?: string;

  errorMessage?: string;

  extractions: OcrCandidateExtraction[];

  provider?: string;

  rawText?: string;

  notice?: string;

  pages?: Array<{ pageNumber: number; text: string; width: number; height: number; lines: Array<{ text: string; boundingBox: { left: number; top: number; width: number; height: number }; confidencePercent: number }> }>;

}



export interface WealthSourceDeclaration {
  category: 'EMPLOYMENT_INCOME' | 'INVESTMENT_PORTFOLIO' | 'PROPERTY_SALE' | 'BUSINESS_OWNERSHIP' | 'INHERITANCE_GIFT' | 'OTHER';
  declaredAmount?: string;
  currency?: 'SGD' | 'USD' | 'EUR' | 'GBP' | 'AUD';
  ownerName?: string;
  ownershipPercent?: string;
  description?: string;
}

export interface OnboardingHistory {
  items: Array<{ evidenceId: string; fileName: string; documentType: EvidenceDocumentType;
    uploadedAt?: string; jobId?: string; reviewCycle?: number | null }>;
  decisions: Array<{ reviewCycle: number; decision: string; reason: string; createdAt: string }>;
  page: number;
  pageSize: number;
  hasMore: boolean;
}

export interface OnboardingReview {

  clientId: string;

  reviewVersion: number;

  declarationStatus: 'MISSING' | 'SUBMITTED' | 'VERIFIED' | 'DISCREPANCY';

  declarationNotes: string;

  evidenceChecklist: Array<{

    type: string;
    category?: WealthSourceDeclaration['category'];
    acceptedTypes?: EvidenceDocumentType[];

    label: string;

    isMandatory: boolean;

    isSatisfied: boolean;

    evidenceId?: string;

  }>;

  activeOcrJobs: DocumentOcrJob[];

  /** Emailed documents whose sender stated no category. They satisfy nothing and are not processed until classified. */
  unclassifiedEvidence?: Array<{ evidenceId: string; fileName: string; mimeType?: string; uploadedAt?: string; version: number }>;

  status: 'IN_PROGRESS' | 'PENDING_AGENT_DECISION' | 'APPROVED' | 'ADDITIONAL_EVIDENCE_REQUESTED' | 'REJECTED';

  agentDecisionNotes?: string;

  reviewCycle?: number;

  structuredDeclarations?: { sourceOfFunds: string; sourceOfWealth: string; declaredFields?: Record<string, string>; wealthSources?: WealthSourceDeclaration[] };
  approvedFacts?: Record<string, { fieldKey: string; value: string; valueType: string; currency?: string | null; evidenceId: string; sourceSha256: string; sourceVersion: number }>;
  approvedWealthSources?: WealthSourceDeclaration[];

  reconciliation?: { flags: Array<{ code: string; message: string; candidateIds?: string[]; fieldKey?: string }> };

}



export interface RiskFactor {

  factorCode: string;

  description: string;

  impact: 'LOW' | 'MEDIUM' | 'HIGH';

  scoreContribution: number;

}



export type RiskInputKey = 'pepIndicator' | 'highRiskGeography' | 'complexOwnership' | 'multipleWealthSources' | 'materialUnresolvedDiscrepancy' | 'missingImportantEvidence';
export type RiskInputValues = Record<RiskInputKey, boolean>;

export interface RiskAssessment {

  id: string;

  clientId: string;

  policyVersion: string;

  calculatedScore: number;
  scoreMaximum?: number;
  isProvisional?: boolean;
  inputClientVersion?: number;
  inputOnboardingVersion?: number;
  intervalDays?: Record<RiskBand, number>;

  suggestedBand: RiskBand;

  factors: RiskFactor[];

  missingOrStaleInputs: string[];

  isConfirmedByStaff: boolean;

  confirmedBand?: RiskBand;

  confirmedByStaffName?: string;

  confirmationReason?: string;

  confirmedAt?: string;

  nextReviewDate: string;

}



export type ContactChannel = 'EMAIL' | 'PHONE' | 'REGISTERED_MAIL' | 'IN_PERSON';

export type ContactDeliveryStatus = 'REQUESTED' | 'ACCEPTED' | 'UNKNOWN' | 'FAILED' | 'DELIVERED' | 'BOUNCED';



export interface KycContactAttempt {

  id: string;

  clientId: string;

  channel: ContactChannel;

  attemptedAt: string;

  initiatedByStaffName: string;

  targetAddressOrNumber: string;

  deliveryStatus: ContactDeliveryStatus;

  sesMessageId?: string;

  deliveryFeedbackNote?: string;
  contactEvidence?: string;

  qualifiesDeadlineAnchor: boolean;

  deadlineAnchorDate?: string;

  clientResponded: boolean;

  clientResponseEvidence?: string;

  clientResponseRecordedAt?: string;

}



export interface KycReviewWorkspace {
  riskInputs?: RiskInputValues & { notes: string; version: number; confirmedAt: string };

  clientId: string;

  reviewVersion: number;

  reviewStatus: 'IN_REVIEW' | 'ON_HOLD' | 'COMPLETED' | 'EXPIRED';

  riskAssessment: RiskAssessment;

  contactAttempts: KycContactAttempt[];

  responseDeadlineDate?: string; // Anchored once on first qualifying contact

  isDeadlineAnchored: boolean;

  isOnHold: boolean;

  holdReason?: string;

  holdSetAt?: string;

  holdResolutionReason?: string;

  completionHistory: Array<{

    completedAt: string;

    completedByStaffName: string;

    confirmedRiskBand: RiskBand;

    nextReviewDate: string;

    evidenceNotes: string;

  }>;

}



export type AuditAction =

  | 'USER_PROVISIONED'

  | 'USER_DEACTIVATED'

  | 'USER_REASSIGNED'

  | 'PASSWORD_RESET_REQUESTED'

  | 'CLIENT_CREATED'

  | 'CLIENT_UPDATED'

  | 'CLIENT_VERIFIED'

  | 'CLIENT_SOFT_DELETED'

  | 'ACCOUNT_CREATED'

  | 'ACCOUNT_CLOSED'

  | 'EVIDENCE_UPLOAD_REGISTERED'

  | 'ONBOARDING_DECIDED'

  | 'AI_PROPOSAL_REVIEWED'

  | 'KYC_RISK_CONFIRMED'

  | 'KYC_CONTACT_RECORDED'

  | 'KYC_HOLD_SET'

  | 'KYC_HOLD_RESOLVED'

  | 'KYC_REVIEW_COMPLETED'

  | 'AUDIT_LOGS_ACCESSED';



export interface AuditEvent {

  id: string;

  timestamp: string;

  actorUserId: string;

  actorName: string;

  actorRole: UserRole;

  action: AuditAction;

    entityType: 'USER' | 'CLIENT' | 'ACCOUNT' | 'EVIDENCE' | 'KYC_REVIEW' | 'AI_PROPOSAL' | 'AUDIT_LOG' | 'IMPORT' | 'JOB';

  entityId: string;

  outcome: 'SUCCESS' | 'DENIED' | 'FAILED' | 'CONFLICT';

  safeSummary: string; // Excludes monetary balances and sensitive PII

    processing?: {
      status?: string;
      startedAt?: string;
      completedAt?: string;
      acceptedCount?: number;
      rejectedCount?: number;
      totalRecordsProcessed?: number;
      rejectionDetails?: { recordRef: string; reason: string }[];
      failureReason?: string;
    };

  clientReference?: string;

  clientOwnerId?: string;

  ipAddress: string;

}
