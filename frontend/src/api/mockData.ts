/**
 * Seeded Fixtures and Test Scenarios for CS301 CRM
 * Strictly separated from real credentials or live AWS infrastructure.
 */

import {
  AppUser,
  ClientProfile,
  BankAccount,
  Transaction,
  ImportRunSummary,
  InteractionSource,
  AiProposal,
  ApprovedInteraction,
  FollowUpTask,
  EvidenceObject,
  DocumentOcrJob,
  OnboardingReview,
  KycReviewWorkspace,
  AuditEvent
} from '../types';

export const INITIAL_USERS: AppUser[] = [
  {
    id: 'usr-root-01',
    name: 'Jane Doe (Root)',
    email: 'jane.root@staff.scroogebank.internal',
    role: 'ROOT',
    status: 'ACTIVE',
    lastLoginAt: '2026-10-02T08:15:00Z',
    createdAt: '2026-01-01T00:00:00Z',
    updatedAt: '2026-10-01T12:00:00Z'
  },
  {
    id: 'usr-admin-01',
    name: 'Marcus Lee (Operations Admin)',
    email: 'marcus.lee@staff.scroogebank.internal',
    role: 'ADMIN',
    status: 'ACTIVE',
    lastLoginAt: '2026-10-02T07:45:00Z',
    createdAt: '2026-02-15T00:00:00Z',
    updatedAt: '2026-09-28T09:30:00Z'
  },
  {
    id: 'usr-agent-01',
    name: 'Tan Wei Ming (Senior RM)',
    email: 'weiming.tan@staff.scroogebank.internal',
    role: 'AGENT',
    status: 'ACTIVE',
    assignedClientCount: 3,
    lastLoginAt: '2026-10-02T09:00:00Z',
    createdAt: '2026-03-01T00:00:00Z',
    updatedAt: '2026-10-02T09:00:00Z'
  },
  {
    id: 'usr-agent-02',
    name: 'Sarah Jenkins (Relationship Manager)',
    email: 'sarah.jenkins@staff.scroogebank.internal',
    role: 'AGENT',
    status: 'ACTIVE',
    assignedClientCount: 2,
    lastLoginAt: '2026-10-01T16:20:00Z',
    createdAt: '2026-04-10T00:00:00Z',
    updatedAt: '2026-10-01T16:20:00Z'
  }
];

// Fixture storage includes ownership/lineage; public responses project these out.
export type MockClientRecord = ClientProfile & { assignedAgentId: string };
export type MockTransactionRecord = Transaction & {
  id: string; accountId: string; clientId: string; snapshotTimestamp: string;
};

export const INITIAL_CLIENTS: MockClientRecord[] = [
  {
    id: 'CL-2026-0042',
    version: 3,
    assignedAgentId: 'usr-agent-01',
    assignedAgentName: 'Tan Wei Ming (Senior RM)',
    firstName: 'Boon Keng',
    lastName: 'Chua',
    dateOfBirth: '1982-04-15',
    gender: 'Male',
    email: 'boonkeng.chua@pacific-shipping.example.com',
    phone: '+6591234567',
    address: '18 Marina Gardens Drive, #32-04',
    city: 'Singapore',
    state: 'Central Region',
    country: 'Singapore',
    postalCode: '018953',
    status: 'ACTIVE',
    verificationStatus: 'VERIFIED',
    riskBand: 'MEDIUM',
    createdAt: '2026-02-10T04:22:00Z',
    updatedAt: '2026-09-25T11:15:00Z'
  },
  {
    id: 'CL-2026-0089',
    version: 1,
    assignedAgentId: 'usr-agent-01',
    assignedAgentName: 'Tan Wei Ming (Senior RM)',
    firstName: 'Aisha',
    lastName: 'Rahman',
    dateOfBirth: '1991-09-22',
    gender: 'Female',
    email: 'aisha.rahman@sing-biotech.example.com',
    phone: '+6582345678',
    address: '45 Tanjong Rhu Road, #12-08',
    city: 'Singapore',
    state: 'East Region',
    country: 'Singapore',
    postalCode: '436892',
    status: 'ACTIVE',
    verificationStatus: 'PENDING_REVIEW',
    riskBand: 'LOW',
    createdAt: '2026-06-14T08:10:00Z',
    updatedAt: '2026-09-20T14:40:00Z'
  },
  {
    id: 'CL-2026-0115',
    version: 2,
    assignedAgentId: 'usr-agent-01',
    assignedAgentName: 'Tan Wei Ming (Senior RM)',
    firstName: 'David',
    lastName: 'Seah',
    dateOfBirth: '1975-11-03',
    gender: 'Male',
    email: 'david.seah@crossborder-invest.example.com',
    phone: '+6593456789',
    address: '88 Orchard Boulevard, #20-01',
    city: 'Singapore',
    state: 'Central Region',
    country: 'Singapore',
    postalCode: '248655',
    status: 'INACTIVE',
    verificationStatus: 'UNVERIFIED',
    riskBand: 'HIGH',
    createdAt: '2026-07-02T10:00:00Z',
    updatedAt: '2026-09-29T16:00:00Z'
  },
  {
    id: 'CL-2026-0204',
    version: 1,
    assignedAgentId: 'usr-agent-02',
    assignedAgentName: 'Sarah Jenkins (Relationship Manager)',
    firstName: 'Elena',
    lastName: 'Rostova',
    dateOfBirth: '1988-01-30',
    gender: 'Female',
    email: 'elena.rostova@aurora-asia.example.com',
    phone: '+6584567890',
    address: '10 Ardmore Park, #15-02',
    city: 'Singapore',
    state: 'Central Region',
    country: 'Singapore',
    postalCode: '259956',
    status: 'ACTIVE',
    verificationStatus: 'VERIFIED',
    riskBand: 'LOW',
    createdAt: '2026-05-18T09:30:00Z',
    updatedAt: '2026-08-11T13:20:00Z'
  },
  {
    id: 'CL-2026-0255',
    version: 2,
    assignedAgentId: 'usr-agent-02',
    assignedAgentName: 'Sarah Jenkins (Relationship Manager)',
    firstName: 'Karthik',
    lastName: 'Ramasamy',
    dateOfBirth: '1984-07-19',
    gender: 'Male',
    email: 'karthik.ramasamy@tech-capital.example.com',
    phone: '+6595678901',
    address: '22 Queen Astrid Park',
    city: 'Singapore',
    state: 'Bukit Timah',
    country: 'Singapore',
    postalCode: '266829',
    status: 'ACTIVE',
    verificationStatus: 'VERIFIED',
    riskBand: 'MEDIUM',
    createdAt: '2026-04-05T07:15:00Z',
    updatedAt: '2026-09-12T10:05:00Z'
  }
];

export const INITIAL_ACCOUNTS: BankAccount[] = [
  {
    id: 'ACC-SGD-9001',
    clientId: 'CL-2026-0042',
    accountType: 'CHECKING',
    accountNumber: 'SG-9001-4428-11',
    status: 'ACTIVE',
    currency: 'SGD',
    balanceDecimal: '258450.00',
    balanceFormatted: '258,450.00 SGD',
    openingDate: '2023-01-12',
    initialDepositDecimal: '50000.00',
    branch: 'Scrooge Global Bank — Marina Bay Financial Centre',
    snapshotTimestamp: '2026-10-02T02:00:00Z',
    isStaleSnapshot: false
  },
  {
    id: 'ACC-SGD-9002',
    clientId: 'CL-2026-0042',
    accountType: 'HIGH_YIELD_SAVINGS',
    accountNumber: 'SG-9002-8819-34',
    status: 'ACTIVE',
    currency: 'SGD',
    balanceDecimal: '500000.00',
    balanceFormatted: '500,000.00 SGD',
    openingDate: '2023-06-20',
    initialDepositDecimal: '100000.00',
    branch: 'Scrooge Global Bank — Marina Bay Financial Centre',
    snapshotTimestamp: '2026-10-02T02:00:00Z',
    isStaleSnapshot: false
  },
  {
    id: 'ACC-USD-9003',
    clientId: 'CL-2026-0042',
    accountType: 'MULTI_CURRENCY',
    accountNumber: 'US-9003-1209-77',
    status: 'ACTIVE',
    currency: 'USD',
    balanceDecimal: '78210.45',
    balanceFormatted: '78,210.45 USD',
    openingDate: '2024-03-15',
    initialDepositDecimal: '25000.00',
    branch: 'Scrooge Global Bank — Raffles Place Corporate',
    snapshotTimestamp: '2026-10-02T02:00:00Z',
    isStaleSnapshot: false
  },
  {
    id: 'ACC-SGD-9004',
    clientId: 'CL-2026-0042',
    accountType: 'BUSINESS_OPERATING',
    accountNumber: 'SG-9004-9901-22',
    status: 'DORMANT',
    currency: 'SGD',
    balanceDecimal: '0.00',
    balanceFormatted: '0.00 SGD',
    openingDate: '2024-01-10',
    initialDepositDecimal: '10000.00',
    branch: 'Scrooge Global Bank — Shenton Way Commercial',
    snapshotTimestamp: '2026-10-02T02:00:00Z',
    isStaleSnapshot: false
  },
  {
    id: 'ACC-SGD-9005',
    clientId: 'CL-2026-0042',
    accountType: 'CHECKING',
    accountNumber: 'SG-9005-7731-09',
    status: 'ACTIVE',
    currency: 'SGD',
    balanceDecimal: '12500.00',
    balanceFormatted: '12,500.00 SGD',
    openingDate: '2024-08-01',
    initialDepositDecimal: '5000.00',
    branch: 'Scrooge Global Bank — Marina Bay Financial Centre',
    snapshotTimestamp: '2026-09-15T00:00:00Z',
    isStaleSnapshot: true // To demonstrate stale snapshot blocking
  },
  {
    id: 'ACC-SGD-9101',
    clientId: 'CL-2026-0089',
    accountType: 'HIGH_YIELD_SAVINGS',
    accountNumber: 'SG-9101-5502-88',
    status: 'ACTIVE',
    currency: 'SGD',
    balanceDecimal: '84920.10',
    balanceFormatted: '84,920.10 SGD',
    openingDate: '2026-06-20',
    initialDepositDecimal: '20000.00',
    branch: 'Scrooge Global Bank — Orchard Branch',
    snapshotTimestamp: '2026-10-02T02:00:00Z',
    isStaleSnapshot: false
  },
  {
    id: 'ACC-SGD-9201',
    clientId: 'CL-2026-0204',
    accountType: 'CHECKING',
    accountNumber: 'SG-9201-3312-99',
    status: 'ACTIVE',
    currency: 'SGD',
    balanceDecimal: '340000.00',
    balanceFormatted: '340,000.00 SGD',
    openingDate: '2026-05-25',
    initialDepositDecimal: '50000.00',
    branch: 'Scrooge Global Bank — Tanglin Private Banking',
    snapshotTimestamp: '2026-10-02T02:00:00Z',
    isStaleSnapshot: false
  }
];

export const INITIAL_TRANSACTIONS: MockTransactionRecord[] = [
  {
    id: 'TXN-2026-009101',
    accountId: 'ACC-SGD-9001',
    clientId: 'CL-2026-0042',
    type: 'CREDIT',
    amountDecimal: '45000.00',
    currency: 'SGD',
    amountFormatted: '+45,000.00 SGD',
    description: 'Q3 Dividend Distribution - Pacific Logistics Pte Ltd',
    bookingDate: '2026-09-30',
    valueDate: '2026-09-30',
    status: 'POSTED',
    referenceId: 'DIV-REF-2026-0930-101',
    snapshotTimestamp: '2026-10-02T02:00:00Z'
  },
  {
    id: 'TXN-2026-009102',
    accountId: 'ACC-SGD-9001',
    clientId: 'CL-2026-0042',
    type: 'DEBIT',
    amountDecimal: '8450.00',
    currency: 'SGD',
    amountFormatted: '-8,450.00 SGD',
    description: 'Inward Tax Payment - Inland Revenue Authority Singapore',
    bookingDate: '2026-09-28',
    valueDate: '2026-09-28',
    status: 'POSTED',
    referenceId: 'IRAS-GIRO-99120',
    snapshotTimestamp: '2026-10-02T02:00:00Z'
  },
  {
    id: 'TXN-2026-009103',
    accountId: 'ACC-SGD-9001',
    clientId: 'CL-2026-0042',
    type: 'FEE',
    amountDecimal: '50.00',
    currency: 'SGD',
    amountFormatted: '-50.00 SGD',
    description: 'Quarterly Account Maintenance Fee',
    bookingDate: '2026-09-30',
    valueDate: '2026-09-30',
    status: 'POSTED',
    referenceId: 'FEE-Q3-2026-001',
    snapshotTimestamp: '2026-10-02T02:00:00Z'
  },
  {
    id: 'TXN-2026-009104',
    accountId: 'ACC-SGD-9001',
    clientId: 'CL-2026-0042',
    type: 'CREDIT',
    amountDecimal: '12000.00',
    currency: 'SGD',
    amountFormatted: '+12,000.00 SGD',
    description: 'Consulting Retainer - Asian Maritime Advisory',
    bookingDate: '2026-09-20',
    valueDate: '2026-09-20',
    status: 'POSTED',
    referenceId: 'FAST-PAY-2026-0920-88',
    snapshotTimestamp: '2026-10-02T02:00:00Z'
  },
  {
    id: 'TXN-2026-009105',
    accountId: 'ACC-SGD-9002',
    clientId: 'CL-2026-0042',
    type: 'INTEREST',
    amountDecimal: '1458.33',
    currency: 'SGD',
    amountFormatted: '+1,458.33 SGD',
    description: 'Monthly Compound Interest Credit (3.5% p.a.)',
    bookingDate: '2026-09-30',
    valueDate: '2026-09-30',
    status: 'POSTED',
    referenceId: 'INT-CREDIT-202609',
    snapshotTimestamp: '2026-10-02T02:00:00Z'
  }
];

export const INITIAL_IMPORT_RUNS: ImportRunSummary[] = [
  {
    id: 'IMP-2026-1002-01',
    sourceFilename: 'daily_eod_gl_feed_20261001.csv',
    status: 'COMPLETED',
    startedAt: '2026-10-02T01:00:00Z',
    completedAt: '2026-10-02T01:42:00Z',
    progressPercent: 100,
    acceptedCount: 1406,
    rejectedCount: 14,
    totalRecordsProcessed: 1420,
    rejectionDetails: [
      { recordRef: 'ROW-0482 (CL-2026-0042)', reason: 'Duplicate ingestion reference ID detected' },
      { recordRef: 'ROW-1109 (Other client)', reason: 'Malformed swift value date format' }
    ]
  },
  {
    id: 'IMP-2026-1002-02',
    sourceFilename: 'multi_currency_swift_batch_20261001.dat',
    status: 'PARTIAL',
    startedAt: '2026-10-02T02:15:00Z',
    completedAt: '2026-10-02T02:35:00Z',
    progressPercent: 100,
    acceptedCount: 808,
    rejectedCount: 42,
    totalRecordsProcessed: 850,
    failureReason: '42 records quarantine: mismatched foreign exchange settlement timestamps'
  },
  {
    id: 'IMP-2026-1002-03',
    sourceFilename: 'intraday_clearing_feed_20261002.csv',
    status: 'RUNNING',
    startedAt: '2026-10-02T08:00:00Z',
    progressPercent: 64,
    acceptedCount: 512,
    rejectedCount: 3,
    totalRecordsProcessed: 800
  }
];

export const INITIAL_INTERACTIONS: InteractionSource[] = [
  {
    id: 'SRC-INT-001',
    clientId: 'CL-2026-0042',
    channel: 'PHONE_AUDIO',
    title: 'Phone Consultation - Annual Portfolio Review & Address Confirmation',
    rawContent: `[RM Tan Wei Ming]: Good morning Boon Keng, thank you for taking the time today to go through your portfolio.
[Client Chua Boon Keng]: Hi Wei Ming, good to speak. I wanted to let you know that we moved our family residence last month.
[RM Tan Wei Ming]: Understood! Could you share the new residential address so we can initiate the proof of address update?
[Client Chua Boon Keng]: Yes, it is 18 Marina Gardens Drive, #32-04, Singapore 018953. I have the SP Services utility bill ready. Also, my new preferred mobile number is +65 9123 4567.
[RM Tan Wei Ming]: Perfect. We will need you to upload that SP Services bill. Also, regarding your high-yield savings, would you like to review term deposit options?
[Client Chua Boon Keng]: Yes, please send me a comparison of 6-month vs 12-month fixed deposit rates by next Tuesday.`,
    sourceMetadata: {
      timestamp: '2026-10-01T10:30:00Z',
      audioDurationSeconds: 245,
      audioFileName: 'call_rec_20261001_chuabk.mp3'
    },
    transcriptionJobId: 'JOB-TR-88102',
    transcriptionStatus: 'COMPLETED',
    transcribedText: `Client confirmed change of residential address to 18 Marina Gardens Drive, #32-04, Singapore 018953. Client agreed to provide SP utility bill. Requested 6 vs 12 month FD rates by Tuesday.`,
    aiProposalId: 'PROP-AI-001',
    aiStatus: 'PROPOSAL_READY',
    version: 2,
    createdAt: '2026-10-01T10:35:00Z'
  },
  {
    id: 'SRC-INT-002',
    clientId: 'CL-2026-0042',
    channel: 'EMAIL',
    title: 'Inbound Email: Query regarding Corporate Account Offshore Wire',
    rawContent: `From: boonkeng.chua@pacific-shipping.example.com
To: weiming.tan@staff.cs301-crm.internal
Subject: Corporate Wire Transfer query & tax statement request

Hi Wei Ming,
Could you check the settlement timeline for an incoming trade invoice in USD from our Tokyo subsidiary?
Also, our auditor requested the consolidated tax certificates for FY2025 by October 15.
Best regards,
Boon Keng`,
    sourceMetadata: {
      sender: 'boonkeng.chua@pacific-shipping.example.com',
      recipient: 'weiming.tan@staff.cs301-crm.internal',
      timestamp: '2026-09-28T14:12:00Z'
    },
    aiStatus: 'NONE',
    version: 1,
    createdAt: '2026-09-28T14:15:00Z'
  },
  {
    id: 'SRC-INT-003',
    clientId: 'CL-2026-0042',
    channel: 'WHATSAPP_MESSAGE',
    title: 'Inbound WhatsApp: Acknowledged appointment for KYC review',
    rawContent: `[2026-09-25 16:30] Boon Keng Chua: Hi Wei Ming, received your letter on the periodic KYC review. I have gathered my latest passport scan and will upload it through your staff request link.
[2026-09-25 16:35] Tan Wei Ming: Thank you Boon Keng. I will send you the secure upload link today.`,
    sourceMetadata: {
      timestamp: '2026-09-25T16:35:00Z',
      externalMessageId: 'wa-msg-881920-sg'
    },
    aiStatus: 'NONE',
    version: 1,
    createdAt: '2026-09-25T16:40:00Z'
  }
];

export const INITIAL_AI_PROPOSALS: Record<string, AiProposal> = {
  'PROP-AI-001': {
    id: 'PROP-AI-001',
    sourceId: 'SRC-INT-001',
    clientId: 'CL-2026-0042',
    version: 1,
    status: 'DRAFT',
    proposedSummary: 'Annual portfolio review call conducted. Client confirmed residential address relocation and updated primary mobile number. Requested fixed deposit rate sheet by next Tuesday.',
    sourceEvidenceQuotes: [
      '"moved our family residence last month"',
      '"18 Marina Gardens Drive, #32-04, Singapore 018953"',
      '"new preferred mobile number is +65 9123 4567"',
      '"send me a comparison of 6-month vs 12-month fixed deposit rates by next Tuesday"'
    ],
    proposedClientFields: {
      phone: '+6591234567',
      address: '18 Marina Gardens Drive, #32-04',
      city: 'Singapore',
      postalCode: '018953'
    },
    proposedFollowUpTasks: [
      {
        title: 'Send 6-month vs 12-month Fixed Deposit Rate Sheet',
        description: 'Prepare comparative advisory sheet for high-yield savings allocation and email to client.',
        dueDate: '2026-10-06',
        priority: 'HIGH'
      },
      {
        title: 'Verify SP Services Utility Bill for Address Update',
        description: 'Inspect registered utility bill against 18 Marina Gardens Drive declared address once uploaded.',
        dueDate: '2026-10-08',
        priority: 'MEDIUM'
      }
    ],
    createdAt: '2026-10-01T10:36:00Z'
  }
};

export const INITIAL_APPROVED_INTERACTIONS: ApprovedInteraction[] = [
  {
    id: 'APPR-INT-001',
    clientId: 'CL-2026-0042',
    sourceId: 'SRC-INT-HIST-09',
    title: 'In-Person Wealth Planning Session',
    channel: 'IN_PERSON',
    summary: 'Met at Marina Bay Financial Centre branch. Discussed offshore asset allocation and established new Multi-Currency checking facility.',
    keyPoints: [
      'Approved opening of Multi-Currency account US-9003-1209-77',
      'Confirmed source of wealth: shipping operations dividend income',
      'Agreed on conservative-moderate investment mandate'
    ],
    approvedByStaffId: 'usr-agent-01',
    approvedByStaffName: 'Tan Wei Ming (Senior RM)',
    timestamp: '2026-08-15T11:00:00Z'
  }
];

export const INITIAL_TASKS: FollowUpTask[] = [
  {
    id: 'TSK-2026-01',
    clientId: 'CL-2026-0042',
    title: 'Send 6-month vs 12-month Fixed Deposit Rate Sheet',
    description: 'Prepare comparative advisory sheet for high-yield savings allocation and email to client.',
    status: 'PENDING',
    priority: 'HIGH',
    dueDate: '2026-10-06',
    inAppReminderEnabled: true,
    reminderNotice: 'In-app reminder scheduled for 2026-10-06 09:00 SGT (staff notification only)',
    createdAt: '2026-10-01T10:45:00Z',
    updatedAt: '2026-10-01T10:45:00Z'
  },
  {
    id: 'TSK-2026-02',
    clientId: 'CL-2026-0042',
    title: 'Complete Periodic KYC Risk Review Cycle',
    description: 'Review updated passport scan and confirm risk classification band before response deadline.',
    status: 'IN_PROGRESS',
    priority: 'HIGH',
    dueDate: '2026-10-15',
    inAppReminderEnabled: true,
    reminderNotice: 'In-app reminder 3 days prior to anchored deadline (2026-10-12)',
    createdAt: '2026-09-25T09:00:00Z',
    updatedAt: '2026-09-28T10:00:00Z'
  },
  {
    id: 'TSK-2026-03',
    clientId: 'CL-2026-0042',
    title: 'Consolidated Tax Statement for FY2025',
    description: 'Dispatch auditor-formatted tax certificate for Pacific Shipping entity.',
    status: 'COMPLETED',
    priority: 'MEDIUM',
    dueDate: '2026-09-30',
    inAppReminderEnabled: false,
    reminderNotice: 'Task completed and suppressed from active reminders.',
    createdAt: '2026-09-10T08:00:00Z',
    updatedAt: '2026-09-29T15:30:00Z'
  }
];

export const INITIAL_EVIDENCE: EvidenceObject[] = [
  {
    id: 'EVD-2026-8801',
    clientId: 'CL-2026-0042',
    documentType: 'PASSPORT',
    fileName: 'singapore_passport_chuabk_2026.pdf',
    fileSizeBytes: 2450810,
    mimeType: 'application/pdf',
    uploadStatus: 'UPLOADED',
    s3Key: 'clients/CL-2026-0042/evidence/passport/v1_singapore_passport_chuabk_2026.pdf',
    directUploadUrl: 'https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/upload?sig=mock-presigned-url',
    viewAccessUrl: 'https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/view?sig=mock-view-url',
    registeredAt: '2026-09-25T17:00:00Z',
    uploadedAt: '2026-09-25T17:02:15Z'
  },
  {
    id: 'EVD-2026-8802',
    clientId: 'CL-2026-0042',
    documentType: 'PROOF_OF_ADDRESS',
    fileName: 'sp_services_utility_bill_sept2026.pdf',
    fileSizeBytes: 1140500,
    mimeType: 'application/pdf',
    uploadStatus: 'UPLOADED',
    s3Key: 'clients/CL-2026-0042/evidence/address/v1_sp_services_utility_bill_sept2026.pdf',
    directUploadUrl: 'https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/upload?sig=mock-presigned-url',
    viewAccessUrl: 'https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/view?sig=mock-view-url',
    registeredAt: '2026-10-01T14:00:00Z',
    uploadedAt: '2026-10-01T14:03:00Z'
  }
];

export const INITIAL_OCR_JOBS: Record<string, DocumentOcrJob> = {
  'JOB-OCR-9901': {
    jobId: 'JOB-OCR-9901',
    evidenceId: 'EVD-2026-8801',
    clientId: 'CL-2026-0042',
    status: 'COMPLETED',
    progressPercent: 100,
    createdAt: '2026-09-25T17:02:20Z',
    completedAt: '2026-09-25T17:03:10Z',
    extractions: [
      {
        fieldKey: 'firstName',
        fieldLabel: 'Given Names',
        extractedValue: 'BOON KENG',
        currentApprovedValue: 'Boon Keng',
        confidencePercent: 99.4,
        pageNumber: 1,
        boundingBoxLabel: 'Line 2 MRZ / Visual Zone 1',
        isMismatch: false,
        isLowConfidence: false,
        disposition: 'APPROVED'
      },
      {
        fieldKey: 'lastName',
        fieldLabel: 'Surname',
        extractedValue: 'CHUA',
        currentApprovedValue: 'Chua',
        confidencePercent: 99.8,
        pageNumber: 1,
        boundingBoxLabel: 'Line 1 MRZ / Visual Zone 1',
        isMismatch: false,
        isLowConfidence: false,
        disposition: 'APPROVED'
      },
      {
        fieldKey: 'dateOfBirth',
        fieldLabel: 'Date of Birth',
        extractedValue: '1982-04-15',
        currentApprovedValue: '1982-04-15',
        confidencePercent: 98.6,
        pageNumber: 1,
        boundingBoxLabel: 'Visual Zone 2 (DOB)',
        isMismatch: false,
        isLowConfidence: false,
        disposition: 'APPROVED'
      },
      {
        fieldKey: 'country',
        fieldLabel: 'Nationality / Issuer',
        extractedValue: 'SINGAPORE',
        currentApprovedValue: 'Singapore',
        confidencePercent: 99.1,
        pageNumber: 1,
        boundingBoxLabel: 'Header Band',
        isMismatch: false,
        isLowConfidence: false,
        disposition: 'APPROVED'
      }
    ]
  },
  'JOB-OCR-9902': {
    jobId: 'JOB-OCR-9902',
    evidenceId: 'EVD-2026-8802',
    clientId: 'CL-2026-0042',
    status: 'COMPLETED',
    progressPercent: 100,
    createdAt: '2026-10-01T14:03:05Z',
    completedAt: '2026-10-01T14:03:45Z',
    extractions: [
      {
        fieldKey: 'address',
        fieldLabel: 'Service Address',
        extractedValue: '18 Marina Gardens Dr, #32-04, Singapore 018953',
        currentApprovedValue: '18 Marina Gardens Drive, #32-04',
        confidencePercent: 94.2,
        pageNumber: 1,
        boundingBoxLabel: 'Top Left Address Box',
        isMismatch: false,
        isLowConfidence: false,
        disposition: 'PENDING_REVIEW'
      },
      {
        fieldKey: 'postalCode',
        fieldLabel: 'Postal Code',
        extractedValue: '018953',
        currentApprovedValue: '018953',
        confidencePercent: 96.5,
        pageNumber: 1,
        boundingBoxLabel: 'Address Line 3',
        isMismatch: false,
        isLowConfidence: false,
        disposition: 'APPROVED'
      }
    ]
  }
};

export const INITIAL_ONBOARDING_REVIEWS: Record<string, OnboardingReview> = {
  'CL-2026-0042': {
    clientId: 'CL-2026-0042',
    reviewVersion: 2,
    declarationStatus: 'VERIFIED',
    declarationNotes: 'Customer source of wealth verified via audited financial statements of Pacific Shipping Pte Ltd. Declared residence matches SP Services invoice.',
    evidenceChecklist: [
      {
        type: 'PASSPORT',
        label: 'Government-Issued Photo ID (Passport)',
        isMandatory: true,
        isSatisfied: true,
        evidenceId: 'EVD-2026-8801'
      },
      {
        type: 'PROOF_OF_ADDRESS',
        label: 'Proof of Residential Address (Utility / Bank Statement < 3 months)',
        isMandatory: true,
        isSatisfied: true,
        evidenceId: 'EVD-2026-8802'
      },
      {
        type: 'INCORPORATION_DOC',
        label: 'ACRA Business Profile (For Business/Corporate Signatories)',
        isMandatory: false,
        isSatisfied: true
      }
    ],
    activeOcrJobs: [INITIAL_OCR_JOBS['JOB-OCR-9901'], INITIAL_OCR_JOBS['JOB-OCR-9902']],
    status: 'PENDING_AGENT_DECISION',
    agentDecisionNotes: 'OCR extractions inspected side-by-side with original document scans. All mandatory identity and address elements satisfied.'
  },
  'CL-2026-0089': {
    clientId: 'CL-2026-0089',
    reviewVersion: 1,
    declarationStatus: 'SUBMITTED',
    declarationNotes: 'Client self-declaration received during account onboarding. Awaiting proof of address.',
    evidenceChecklist: [
      {
        type: 'PASSPORT',
        label: 'Government-Issued Photo ID (Passport)',
        isMandatory: true,
        isSatisfied: false
      },
      {
        type: 'PROOF_OF_ADDRESS',
        label: 'Proof of Residential Address (Utility / Bank Statement < 3 months)',
        isMandatory: true,
        isSatisfied: false
      }
    ],
    activeOcrJobs: [],
    status: 'IN_PROGRESS'
  },
  'CL-2026-0115': {
    clientId: 'CL-2026-0115',
    reviewVersion: 1,
    declarationStatus: 'DISCREPANCY',
    declarationNotes: 'Address on older tax filing differs from declared Singapore residence. On hold pending response.',
    evidenceChecklist: [
      {
        type: 'PASSPORT',
        label: 'Government-Issued Photo ID (Passport)',
        isMandatory: true,
        isSatisfied: false
      }
    ],
    activeOcrJobs: [],
    status: 'ADDITIONAL_EVIDENCE_REQUESTED'
  }
};

export const INITIAL_KYC_REVIEWS: Record<string, KycReviewWorkspace> = {
  'CL-2026-0042': {
    clientId: 'CL-2026-0042',
    reviewVersion: 3,
    reviewStatus: 'IN_REVIEW',
    riskAssessment: {
      id: 'RA-2026-0042-01',
      clientId: 'CL-2026-0042',
      policyVersion: 'KYC-POLICY-2026.Q3-DETERMINISTIC',
      calculatedScore: 48,
      suggestedBand: 'MEDIUM',
      factors: [
        {
          factorCode: 'JURISDICTION_DOMICILE',
          description: 'Singapore resident & citizen, standard FATCA/CRS compliance tier',
          impact: 'LOW',
          scoreContribution: 10
        },
        {
          factorCode: 'TRANSACTION_VOLUME',
          description: 'High aggregate account balance (>SGD 500k) with regular dividend transactions',
          impact: 'MEDIUM',
          scoreContribution: 22
        },
        {
          factorCode: 'INDUSTRY_SECTOR',
          description: 'Maritime shipping logistics industry subject to periodic sanctions screening',
          impact: 'MEDIUM',
          scoreContribution: 16
        }
      ],
      missingOrStaleInputs: [],
      isConfirmedByStaff: true,
      confirmedBand: 'MEDIUM',
      confirmedByStaffName: 'Tan Wei Ming (Senior RM)',
      confirmationReason: 'Client is an established business owner in Singapore with transparent corporate dividend income.',
      confirmedAt: '2026-09-25T11:00:00Z',
      nextReviewDate: '2027-09-25'
    },
    contactAttempts: [
      {
        id: 'CNT-2026-001',
        clientId: 'CL-2026-0042',
        channel: 'EMAIL',
        attemptedAt: '2026-09-25T11:30:00Z',
        initiatedByStaffName: 'Tan Wei Ming (Senior RM)',
        targetAddressOrNumber: 'boonkeng.chua@pacific-shipping.example.com',
        deliveryStatus: 'DELIVERED',
        sesMessageId: 'ses-msg-20260925-sg-88190',
        deliveryFeedbackNote: 'SES status: 250 OK - Delivered to recipient mailserver',
        qualifiesDeadlineAnchor: true,
        deadlineAnchorDate: '2026-10-15',
        clientResponded: true,
        clientResponseEvidence: 'Client responded via WhatsApp on 2026-09-25 and phone consultation on 2026-10-01.',
        clientResponseRecordedAt: '2026-10-01T10:40:00Z'
      }
    ],
    responseDeadlineDate: '2026-10-15',
    isDeadlineAnchored: true,
    isOnHold: false,
    completionHistory: [
      {
        completedAt: '2025-09-20T08:00:00Z',
        completedByStaffName: 'Tan Wei Ming (Senior RM)',
        confirmedRiskBand: 'MEDIUM',
        nextReviewDate: '2026-09-25',
        evidenceNotes: 'Annual cycle completed with updated ACRA corporate registry and passport.'
      }
    ]
  },
  'CL-2026-0115': {
    clientId: 'CL-2026-0115',
    reviewVersion: 2,
    reviewStatus: 'ON_HOLD',
    riskAssessment: {
      id: 'RA-2026-0115-01',
      clientId: 'CL-2026-0115',
      policyVersion: 'KYC-POLICY-2026.Q3-DETERMINISTIC',
      calculatedScore: 78,
      suggestedBand: 'HIGH',
      factors: [
        {
          factorCode: 'CROSS_BORDER_INFLOW',
          description: 'High proportion of non-OECD cross-border inbound wires',
          impact: 'HIGH',
          scoreContribution: 45
        },
        {
          factorCode: 'MISSING_SOURCE_OF_WEALTH',
          description: 'Source of initial wealth documentation has not been verified by agent',
          impact: 'HIGH',
          scoreContribution: 33
        }
      ],
      missingOrStaleInputs: ['Audited Source of Wealth statement', 'Updated passport scan'],
      isConfirmedByStaff: false,
      nextReviewDate: '2026-10-20'
    },
    contactAttempts: [
      {
        id: 'CNT-2026-002',
        clientId: 'CL-2026-0115',
        channel: 'EMAIL',
        attemptedAt: '2026-09-20T10:00:00Z',
        initiatedByStaffName: 'Tan Wei Ming (Senior RM)',
        targetAddressOrNumber: 'david.seah@crossborder-invest.example.com',
        deliveryStatus: 'DELIVERED',
        sesMessageId: 'ses-msg-20260920-sg-44102',
        deliveryFeedbackNote: 'SES Delivered; client has not replied within initial 7-day window',
        qualifiesDeadlineAnchor: true,
        deadlineAnchorDate: '2026-10-10',
        clientResponded: false
      }
    ],
    responseDeadlineDate: '2026-10-10',
    isDeadlineAnchored: true,
    isOnHold: true,
    holdReason: 'Pending customer verification of beneficial ownership for overseas investment vehicle.',
    holdSetAt: '2026-09-29T16:00:00Z',
    completionHistory: []
  }
};

export const INITIAL_AUDIT_EVENTS: AuditEvent[] = [
  {
    id: 'AUD-2026-9001',
    timestamp: '2026-10-02T02:15:30Z',
    actorUserId: 'usr-admin-01',
    actorName: 'Marcus Lee (Operations Admin)',
    actorRole: 'ADMIN',
    action: 'AUDIT_LOGS_ACCESSED',
    entityType: 'AUDIT_LOG',
    entityId: 'SYSTEM-AUDIT-QUERY',
    outcome: 'SUCCESS',
    safeSummary: 'Admin Marcus Lee executed protected query over range 2026-09-01 to 2026-10-02',
    ipAddress: '10.240.12.8'
  },
  {
    id: 'AUD-2026-9002',
    timestamp: '2026-10-01T10:45:00Z',
    actorUserId: 'usr-agent-01',
    actorName: 'Tan Wei Ming (Senior RM)',
    actorRole: 'AGENT',
    action: 'AI_PROPOSAL_REVIEWED',
    entityType: 'AI_PROPOSAL',
    entityId: 'PROP-AI-001',
    outcome: 'SUCCESS',
    safeSummary: 'Agent generated AI extraction proposal for phone consultation audio recording',
    clientReference: 'CL-2026-0042',
    clientOwnerId: 'usr-agent-01',
    ipAddress: '10.240.14.33'
  },
  {
    id: 'AUD-2026-9003',
    timestamp: '2026-09-29T16:00:00Z',
    actorUserId: 'usr-agent-01',
    actorName: 'Tan Wei Ming (Senior RM)',
    actorRole: 'AGENT',
    action: 'KYC_HOLD_SET',
    entityType: 'KYC_REVIEW',
    entityId: 'CL-2026-0115',
    outcome: 'SUCCESS',
    safeSummary: 'Agent placed KYC review on HOLD with reason: Pending beneficial ownership verification',
    clientReference: 'CL-2026-0115',
    clientOwnerId: 'usr-agent-01',
    ipAddress: '10.240.14.33'
  },
  {
    id: 'AUD-2026-9004',
    timestamp: '2026-09-25T17:02:15Z',
    actorUserId: 'usr-agent-01',
    actorName: 'Tan Wei Ming (Senior RM)',
    actorRole: 'AGENT',
    action: 'EVIDENCE_UPLOAD_REGISTERED',
    entityType: 'EVIDENCE',
    entityId: 'EVD-2026-8801',
    outcome: 'SUCCESS',
    safeSummary: 'Registered passport upload metadata and issued short-lived direct S3 PUT authorization',
    clientReference: 'CL-2026-0042',
    clientOwnerId: 'usr-agent-01',
    ipAddress: '10.240.14.33'
  },
  {
    id: 'AUD-2026-9005',
    timestamp: '2026-09-25T11:00:00Z',
    actorUserId: 'usr-agent-01',
    actorName: 'Tan Wei Ming (Senior RM)',
    actorRole: 'AGENT',
    action: 'KYC_RISK_CONFIRMED',
    entityType: 'KYC_REVIEW',
    entityId: 'CL-2026-0042',
    outcome: 'SUCCESS',
    safeSummary: 'Agent confirmed risk band MEDIUM under policy KYC-POLICY-2026.Q3-DETERMINISTIC',
    clientReference: 'CL-2026-0042',
    clientOwnerId: 'usr-agent-01',
    ipAddress: '10.240.14.33'
  },
  {
    id: 'AUD-2026-9006',
    timestamp: '2026-09-20T14:40:00Z',
    actorUserId: 'usr-agent-01',
    actorName: 'Tan Wei Ming (Senior RM)',
    actorRole: 'AGENT',
    action: 'CLIENT_UPDATED',
    entityType: 'CLIENT',
    entityId: 'CL-2026-0089',
    outcome: 'SUCCESS',
    safeSummary: 'Updated profile contact metadata (expected version 1, committed version 2)',
    clientReference: 'CL-2026-0089',
    clientOwnerId: 'usr-agent-01',
    ipAddress: '10.240.14.33'
  },
  {
    id: 'AUD-2026-9007',
    timestamp: '2026-09-15T09:00:00Z',
    actorUserId: 'usr-root-01',
    actorName: 'Jane Doe (Root)',
    actorRole: 'ROOT',
    action: 'USER_PROVISIONED',
    entityType: 'USER',
    entityId: 'usr-admin-01',
    outcome: 'SUCCESS',
    safeSummary: 'Root Administrator provisioned Operations Admin user Marcus Lee',
    ipAddress: '10.240.10.1'
  }
];
