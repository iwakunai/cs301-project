/**
 * In-Memory Mock Implementation of ApiClient (/api/v1)
 * Enforces role restrictions, ownership guards, optimistic locking (409),
 * validation rules (422), asynchronous 202 accepted jobs, and audit capture.
 */

import {
  ApiClient,
  ApiError,
  PaginatedResult,
  AsyncAcceptedJob,
  EvidenceUploadRegistration
} from './types';
import {
  AppUser,
  UserRole,
  ClientProfile,
  ClientStatus,
  RiskBand,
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
  KycReviewWorkspace,
  ContactChannel,
  AuditEvent,
  AuditAction
} from '../types';
import {
  INITIAL_USERS,
  INITIAL_CLIENTS,
  INITIAL_ACCOUNTS,
  INITIAL_TRANSACTIONS,
  INITIAL_IMPORT_RUNS,
  INITIAL_INTERACTIONS,
  INITIAL_AI_PROPOSALS,
  INITIAL_APPROVED_INTERACTIONS,
  INITIAL_TASKS,
  INITIAL_EVIDENCE,
  INITIAL_OCR_JOBS,
  INITIAL_ONBOARDING_REVIEWS,
  INITIAL_KYC_REVIEWS,
  INITIAL_AUDIT_EVENTS
} from './mockData';
import type { MockClientRecord, MockTransactionRecord } from './mockData';

// Mirror Core's public contract without exposing the fixture authorization store.
const publicClient = (row: MockClientRecord): ClientProfile => ({
  id: row.id, version: row.version, assignedAgentName: row.assignedAgentName,
  firstName: row.firstName, lastName: row.lastName, dateOfBirth: row.dateOfBirth,
  gender: row.gender, email: row.email, phone: row.phone, address: row.address,
  city: row.city, state: row.state, country: row.country, postalCode: row.postalCode,
  status: row.status, verificationStatus: row.verificationStatus, riskBand: row.riskBand,
  riskConfirmed: row.riskConfirmed, riskStatus: row.riskStatus,
  createdAt: row.createdAt, updatedAt: row.updatedAt,
});
const publicTransaction = (row: MockTransactionRecord): Transaction => ({
  referenceId: row.referenceId, type: row.type, status: row.status,
  amountDecimal: row.amountDecimal, currency: row.currency, amountFormatted: row.amountFormatted,
  description: row.description, bookingDate: row.bookingDate, valueDate: row.valueDate,
});

const delay = (ms: number = 200) => new Promise((resolve) => setTimeout(resolve, ms));

export class MockApiClient implements ApiClient {
  private currentUser: AppUser;
  private users: AppUser[] = [...INITIAL_USERS];
  private clients: MockClientRecord[] = INITIAL_CLIENTS.map(row => ({ ...row }));
  private accounts: BankAccount[] = [...INITIAL_ACCOUNTS];
  private transactions: MockTransactionRecord[] = [...INITIAL_TRANSACTIONS];
  private importRuns: ImportRunSummary[] = [...INITIAL_IMPORT_RUNS];
  private interactions: InteractionSource[] = [...INITIAL_INTERACTIONS];
  private aiProposals: Record<string, AiProposal> = { ...INITIAL_AI_PROPOSALS };
  private approvedInteractions: ApprovedInteraction[] = [...INITIAL_APPROVED_INTERACTIONS];
  private tasks: FollowUpTask[] = [...INITIAL_TASKS];
  private evidence: EvidenceObject[] = [...INITIAL_EVIDENCE];
  private ocrJobs: Record<string, DocumentOcrJob> = { ...INITIAL_OCR_JOBS };
  private onboardingReviews: Record<string, OnboardingReview> = { ...INITIAL_ONBOARDING_REVIEWS };
  private kycReviews: Record<string, KycReviewWorkspace> = { ...INITIAL_KYC_REVIEWS };
  private auditEvents: AuditEvent[] = [...INITIAL_AUDIT_EVENTS];

  // Async simulated job tracking
  private activeJobs: Map<string, { status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED'; progress: number; proposalId?: string }> = new Map();

  constructor(initialUser: AppUser = INITIAL_USERS[2]) {
    this.currentUser = initialUser;
  }

  public setCurrentUser(user: AppUser) {
    this.currentUser = user;
  }

  public getCurrentUser(): AppUser {
    return this.currentUser;
  }

  private appendAudit(
    action: AuditAction,
    entityType: AuditEvent['entityType'],
    entityId: string,
    safeSummary: string,
    outcome: AuditEvent['outcome'] = 'SUCCESS',
    clientReference?: string
  ) {
    const newAudit: AuditEvent = {
      id: `AUD-2026-${Date.now().toString().slice(-4)}`,
      timestamp: new Date().toISOString(),
      actorUserId: this.currentUser.id,
      actorName: this.currentUser.name,
      actorRole: this.currentUser.role,
      action,
      entityType,
      entityId,
      outcome,
      safeSummary,
      clientReference,
      clientOwnerId: this.currentUser.role === 'AGENT' ? this.currentUser.id : undefined,
      ipAddress: '10.240.14.33'
    };
    this.auditEvents.unshift(newAudit);
  }

  private createError(status: number, code: string, message: string, details?: Record<string, string>): ApiError {
    const error: any = new Error(message);
    error.status = status;
    error.code = code;
    error.details = details;
    return error;
  }

  // --- Session & Staff Lifecycle (Feature 1) ---

  async recordSessionEvent(action: 'LOGIN' | 'LOGOUT' | 'SWITCH_ROLE'): Promise<{ acknowledged: boolean }> {
    await delay(100);
    this.appendAudit('AUDIT_LOGS_ACCESSED', 'USER', this.currentUser.id, `Staff recorded session action: ${action}`);
    return { acknowledged: true };
  }

  async listUsers(roleFilter?: UserRole): Promise<AppUser[]> {
    await delay();
    if (this.currentUser.role === 'AGENT') {
      throw this.createError(403, 'FORBIDDEN', 'Agents do not have permission to access workforce staff management.');
    }
    let list = [...this.users];
    if (this.currentUser.role === 'ROOT') {
      // Root manages Admins (and sees Root)
      list = list.filter((u) => u.role === 'ADMIN' || u.role === 'ROOT');
    } else if (this.currentUser.role === 'ADMIN') {
      // Admin manages Agents
      list = list.filter((u) => u.role === 'AGENT');
    }
    if (roleFilter) {
      list = list.filter((u) => u.role === roleFilter);
    }
    return list;
  }

  async provisionUser(data: { name: string; email: string; role: UserRole }): Promise<AppUser> {
    await delay();
    if (this.currentUser.role === 'ROOT' && data.role !== 'ADMIN') {
      throw this.createError(403, 'FORBIDDEN', 'Root Administrator may only provision Operations Admin accounts.');
    }
    if (this.currentUser.role === 'ADMIN' && data.role !== 'AGENT') {
      throw this.createError(403, 'FORBIDDEN', 'Operations Admins may only provision Relationship Manager (Agent) accounts.');
    }
    if (this.currentUser.role === 'AGENT') {
      throw this.createError(403, 'FORBIDDEN', 'Agents cannot provision staff.');
    }

    if (!data.name || data.name.trim().length < 2) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Staff name must be at least 2 characters.');
    }
    if (!data.email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email)) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A valid corporate email address is required.');
    }

    const newUser: AppUser = {
      id: `usr-${data.role.toLowerCase()}-${Date.now().toString().slice(-4)}`,
      name: data.name.trim(),
      email: data.email.trim().toLowerCase(),
      role: data.role,
      status: 'ACTIVE',
      assignedClientCount: data.role === 'AGENT' ? 0 : undefined,
      lastLoginAt: 'Never',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    };

    this.users.push(newUser);
    this.appendAudit('USER_PROVISIONED', 'USER', newUser.id, `Provisioned new staff user: ${newUser.name} (${newUser.role})`);
    return newUser;
  }

  async updateUser(id: string, updates: Partial<AppUser>): Promise<AppUser> {
    await delay();
    const userIndex = this.users.findIndex((u) => u.id === id);
    if (userIndex === -1) {
      throw this.createError(404, 'NOT_FOUND', `User with ID ${id} was not found.`);
    }
    const target = this.users[userIndex];
    if (target.role === 'ROOT' && updates.status === 'DISABLED') {
      throw this.createError(403, 'FORBIDDEN', 'Root Administrator account is protected against deactivation or deletion.');
    }
    const updated: AppUser = {
      ...target,
      ...updates,
      updatedAt: new Date().toISOString()
    };
    this.users[userIndex] = updated;
    this.appendAudit('USER_DEACTIVATED', 'USER', id, `Updated staff profile and status for ${target.name}`);
    return updated;
  }

  async disableAndReassign(id: string, reassignToUserId?: string, reason?: string): Promise<{ success: boolean; reassignedCount: number }> {
    await delay();
    if (!reason || reason.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A mandatory audit reason is required for staff departure and reassignment.');
    }
    const user = this.users.find((u) => u.id === id);
    if (!user) throw this.createError(404, 'NOT_FOUND', 'User not found.');
    if (user.role === 'ROOT') throw this.createError(403, 'FORBIDDEN', 'Root account cannot be deactivated.');

    let reassignedCount = 0;
    if (user.role === 'AGENT' && reassignToUserId) {
      const targetAgent = this.users.find((u) => u.id === reassignToUserId && u.role === 'AGENT' && u.status === 'ACTIVE');
      if (!targetAgent) {
        throw this.createError(422, 'VALIDATION_ERROR', 'Selected reassignment target must be an active Agent.');
      }
      this.clients = this.clients.map((c) => {
        if (c.assignedAgentId === id) {
          reassignedCount++;
          return {
            ...c,
            assignedAgentId: targetAgent.id,
            assignedAgentName: targetAgent.name,
            version: c.version + 1,
            updatedAt: new Date().toISOString()
          };
        }
        return c;
      });
      targetAgent.assignedClientCount = (targetAgent.assignedClientCount || 0) + reassignedCount;
      user.assignedClientCount = 0;
    }

    user.status = 'DISABLED';
    user.updatedAt = new Date().toISOString();
    this.appendAudit(
      'USER_REASSIGNED',
      'USER',
      id,
      `Deactivated staff ${user.name} and reassigned ${reassignedCount} clients with reason: ${reason}`
    );
    return { success: true, reassignedCount };
  }

  async requestPasswordRecovery(userId: string): Promise<{ sent: boolean; notice: string }> {
    await delay();
    const user = this.users.find((u) => u.id === userId);
    if (!user) throw this.createError(404, 'NOT_FOUND', 'User not found.');
    this.appendAudit('PASSWORD_RESET_REQUESTED', 'USER', userId, `Triggered Cognito-managed password recovery for ${user.email}`);
    return {
      sent: true,
      notice: `Cognito password recovery dispatch initiated for ${user.email}. Verification link dispatched via SES.`
    };
  }

  // --- Clients & Profiles (Feature 2) ---

  async listClients(params?: {
    search?: string;
    status?: ClientStatus;
    riskBand?: RiskBand;
    page?: number;
    pageSize?: number;
  }): Promise<PaginatedResult<ClientProfile>> {
    await delay();
    let result = [...this.clients];

    // Enforce role isolation:
    if (this.currentUser.role === 'AGENT') {
      // Agent only sees currently assigned clients
      result = result.filter((c) => c.assignedAgentId === this.currentUser.id);
    } else if (this.currentUser.role === 'ADMIN') {
      // Admin sees permitted client profiles (read-only)
      // All profiles permitted, but excluding monetary data (enforced in Accounts/Transactions)
    } else if (this.currentUser.role === 'ROOT') {
      // Root manages Admin lifecycle, no agent monetary workflows by default
      result = [];
    }

    if (params?.search) {
      const q = params.search.toLowerCase().trim();
      result = result.filter(
        (c) =>
          c.id.toLowerCase().includes(q) ||
          c.firstName.toLowerCase().includes(q) ||
          c.lastName.toLowerCase().includes(q) ||
          c.email.toLowerCase().includes(q)
      );
    }
    if (params?.status) {
      result = result.filter((c) => c.status === params.status);
    }
    if (params?.riskBand) {
      result = result.filter((c) => c.riskBand === params.riskBand);
    }

    const page = params?.page || 1;
    const pageSize = params?.pageSize || 10;
    const start = (page - 1) * pageSize;
    const items = result.slice(start, start + pageSize).map(publicClient);

    return {
      items,
      total: result.length,
      page,
      pageSize,
      hasMore: start + pageSize < result.length
    };
  }

  private async loadClient(id: string, write = false): Promise<MockClientRecord> {
    await delay();
    const client = this.clients.find((c) => c.id === id);
    if (!client) {
      throw this.createError(404, 'NOT_FOUND', `Client ${id} does not exist.`);
    }

    if (this.currentUser.role === 'AGENT' && client.assignedAgentId !== this.currentUser.id) {
      throw this.createError(
        403,
        'FORBIDDEN_OWNERSHIP',
        `Access Denied: Client ${id} is assigned to ${client.assignedAgentName}. Agents may only access their assigned clients.`
      );
    }
    if (this.currentUser.role === 'ROOT') {
      throw this.createError(403, 'FORBIDDEN_ROLE', 'Root Administrator does not have client portfolio access.');
    }

    if (write && this.currentUser.role !== 'AGENT') {
      throw this.createError(403, 'FORBIDDEN_ROLE', 'Only the assigned Agent can change this client.');
    }
    if (write && client.status === 'DELETED') {
      throw this.createError(409, 'CLIENT_DELETED', 'A deleted client cannot be changed.');
    }

    return client;
  }

  async getClient(id: string): Promise<ClientProfile> {
    return publicClient(await this.loadClient(id));
  }

  async createClient(data: {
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
  }): Promise<ClientProfile> {
    await delay();
    if (this.currentUser.role !== 'AGENT') {
      throw this.createError(403, 'FORBIDDEN', 'Only assigned Agents can create and onboard new clients.');
    }

    // Strict validation rules per brief
    if (!data.firstName || !/^[A-Za-z\s]{2,50}$/.test(data.firstName)) {
      throw this.createError(422, 'VALIDATION_ERROR', 'First name must be 2–50 alphabetic/space characters.');
    }
    if (!data.lastName || !/^[A-Za-z\s]{2,50}$/.test(data.lastName)) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Last name must be 2–50 alphabetic/space characters.');
    }
    if (!data.email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email)) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A valid email address is required.');
    }
    if (!data.phone || !/^\+?[0-9]{10,15}$/.test(data.phone.replace(/[\s-]/g, ''))) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Phone number must be 10–15 digits with optional + prefix.');
    }
    if (!data.address || data.address.trim().length < 5 || data.address.trim().length > 100) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Address must be between 5 and 100 characters.');
    }
    if (!data.city || data.city.trim().length < 2 || data.city.trim().length > 50) {
      throw this.createError(422, 'VALIDATION_ERROR', 'City must be between 2 and 50 characters.');
    }
    if (!data.postalCode || data.postalCode.trim().length < 4 || data.postalCode.trim().length > 10) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Postal code must be between 4 and 10 characters.');
    }

    // Age validation: 18 - 100
    const birthYear = new Date(data.dateOfBirth).getFullYear();
    const currentYear = 2026;
    const age = currentYear - birthYear;
    if (isNaN(age) || age < 18 || age > 100) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Date of birth must indicate client age between 18 and 100.');
    }

    const newId = `CL-2026-0${Math.floor(100 + Math.random() * 900)}`;
    const newClient: MockClientRecord = {
      id: newId,
      version: 1,
      assignedAgentId: this.currentUser.id,
      assignedAgentName: this.currentUser.name,
      firstName: data.firstName.trim(),
      lastName: data.lastName.trim(),
      dateOfBirth: data.dateOfBirth,
      gender: data.gender,
      email: data.email.trim().toLowerCase(),
      phone: data.phone.trim(),
      address: data.address.trim(),
      city: data.city.trim(),
      state: data.state.trim() || 'Central',
      country: data.country.trim() || 'Singapore',
      postalCode: data.postalCode.trim(),
      status: 'INACTIVE',
      verificationStatus: 'UNVERIFIED',
      riskBand: 'MEDIUM',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    };

    this.clients.unshift(newClient);
    this.appendAudit('CLIENT_CREATED', 'CLIENT', newId, `Onboarded client ${newClient.firstName} ${newClient.lastName}`, 'SUCCESS', newId);
    return publicClient(newClient);
  }

  async updateClient(id: string, data: Partial<ClientProfile>, expectedVersion: number): Promise<ClientProfile> {
    await delay();
    const client = await this.loadClient(id, true);

    // Optimistic locking guard
    if (client.version !== expectedVersion) {
      throw this.createError(
        409,
        'VERSION_CONFLICT',
        `Version conflict: The client profile has been modified by another process. Expected version ${expectedVersion}, but current database version is ${client.version}. Please refresh before retrying.`,
        { expectedVersion: String(expectedVersion), currentVersion: String(client.version) }
      );
    }

    const fields = new Set(['firstName', 'lastName', 'dateOfBirth', 'gender', 'email', 'phone',
      'address', 'city', 'state', 'country', 'postalCode']);
    if (Object.keys(data).some(key => !fields.has(key))) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Only personal, contact and address fields can be updated.');
    }
    if (Object.entries(data).every(([key, value]) => client[key as keyof ClientProfile] === value)) {
      return publicClient(client);
    }

    const updated: MockClientRecord = {
      ...client,
      ...data,
      version: client.version + 1,
      updatedAt: new Date().toISOString()
    };

    const index = this.clients.findIndex((c) => c.id === id);
    this.clients[index] = updated;
    this.appendAudit('CLIENT_UPDATED', 'CLIENT', id, `Updated client profile metadata to version ${updated.version}`, 'SUCCESS', id);
    return publicClient(updated);
  }

  async manualVerification(id: string, notes: string, expectedVersion: number): Promise<ClientProfile> {
    await delay();
    if (!notes || notes.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Mandatory verification reason notes are required.');
    }
    const client = await this.loadClient(id, true);
    if (client.version !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Version mismatch. Please refresh client data.');
    }

    const updated: MockClientRecord = {
      ...client,
      verificationStatus: 'VERIFIED',
      status: 'ACTIVE',
      version: client.version + 1,
      updatedAt: new Date().toISOString()
    };
    const index = this.clients.findIndex((c) => c.id === id);
    this.clients[index] = updated;
    this.appendAudit('CLIENT_VERIFIED', 'CLIENT', id, `Manually verified client identity: ${notes}`, 'SUCCESS', id);
    return publicClient(updated);
  }

  async softDeleteClient(id: string, reason: string, expectedVersion: number): Promise<{ success: boolean }> {
    await delay();
    if (!reason || reason.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Mandatory audit justification required for client soft deletion.');
    }
    const client = await this.loadClient(id, true);
    if (client.version !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Version conflict.');
    }

    if (this.accounts.some(account => account.clientId === id && account.status !== 'CLOSED')) {
      throw this.createError(
        422,
        'OPEN_ACCOUNTS',
        'Close all client accounts before deleting this client.'
      );
    }

    const index = this.clients.findIndex((c) => c.id === id);
    this.clients[index] = {
      ...client,
      status: 'DELETED',
      version: client.version + 1,
      updatedAt: new Date().toISOString()
    };
    this.appendAudit('CLIENT_SOFT_DELETED', 'CLIENT', id, `Soft deleted client with justification: ${reason}`, 'SUCCESS', id);
    return { success: true };
  }

  // --- Accounts (Feature 2) ---

  async listAccounts(clientId: string): Promise<BankAccount[]> {
    await delay();
    // Guard against Admin receiving balances
    if (this.currentUser.role === 'ADMIN') {
      throw this.createError(
        403,
        'FORBIDDEN_FINANCIAL_ACCESS',
        'Operations Admins must not receive balances, account financial details, or transactions. Access restricted to assigned Agents.'
      );
    }
    // Verify client ownership
    await this.loadClient(clientId);
    return this.accounts.filter((a) => a.clientId === clientId);
  }

  async getAccount(id: string): Promise<BankAccount> {
    await delay();
    if (this.currentUser.role === 'ADMIN') {
      throw this.createError(403, 'FORBIDDEN_FINANCIAL_ACCESS', 'Admin cannot view financial account balances.');
    }
    const account = this.accounts.find((a) => a.id === id);
    if (!account) throw this.createError(404, 'NOT_FOUND', `Account ${id} not found.`);
    await this.loadClient(account.clientId);
    return account;
  }

  async closeAccount(accountId: string, reason: string, expectedVersion: number): Promise<{ success: boolean; message: string }> {
    await delay();
    if (!reason || reason.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A reason is required to close an account.');
    }
    const account = await this.getAccount(accountId);
    await this.loadClient(account.clientId, true);
    if ((account.version || 1) !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'This account changed. Refresh before retrying.');
    }

    // Guard: fresh zero-balance check
    const snapshot = Date.parse(account.snapshotTimestamp);
    if (account.isStaleSnapshot || !Number.isFinite(snapshot) || Date.now() - snapshot > 24 * 60 * 60 * 1000) {
      throw this.createError(
        422,
        'STALE_BALANCE_SNAPSHOT',
        `Account closure blocked: Balance snapshot (${account.snapshotTimestamp}) is stale. Fresh authoritative EOD reconciliation is required before closure.`
      );
    }
    if (account.balanceDecimal !== '0.00' && parseFloat(account.balanceDecimal) !== 0) {
      throw this.createError(
        422,
        'NON_ZERO_BALANCE',
        `Account closure blocked: Authoritative balance is ${account.balanceFormatted}. Account balance must be exactly 0.00 before closing.`
      );
    }
    if (this.transactions.some(row => row.accountId === accountId && row.status === 'PENDING')) {
      throw this.createError(422, 'PENDING_TRANSACTIONS', 'Pending transactions prevent closing.');
    }

    const index = this.accounts.findIndex((a) => a.id === accountId);
    this.accounts[index] = {
      ...account,
      status: 'CLOSED',
      version: (account.version || 1) + 1,
    };
    this.appendAudit('ACCOUNT_CLOSED', 'ACCOUNT', accountId, `Closed account ${accountId} with reason: ${reason}`, 'SUCCESS', account.clientId);
    return { success: true, message: `Account ${accountId} successfully closed.` };
  }

  // --- Transactions & Ingestion Runs (Feature 3) ---

  async listTransactions(
    accountId: string,
    params?: { type?: TransactionType; status?: TransactionStatus; cursor?: string; limit?: number }
  ): Promise<PaginatedResult<Transaction>> {
    await delay();
    if (this.currentUser.role === 'ADMIN') {
      throw this.createError(403, 'FORBIDDEN', 'Admins are prohibited from accessing account transactions.');
    }
    const account = await this.getAccount(accountId);

    let list = this.transactions.filter((t) => t.accountId === account.id);
    if (params?.type) {
      list = list.filter((t) => t.type === params.type);
    }
    if (params?.status) {
      list = list.filter((t) => t.status === params.status);
    }

    const limit = params?.limit || 10;
    const offset = Number(params?.cursor || '0');
    if (!Number.isInteger(offset) || offset < 0) throw this.createError(422, 'INVALID_CURSOR', 'Invalid cursor.');
    const items = list.slice(offset, offset + limit).map(publicTransaction);

    return {
      items,
      total: list.length,
      page: Math.floor(offset / limit) + 1,
      pageSize: limit,
      hasMore: list.length > offset + limit,
      nextCursor: list.length > offset + limit ? String(offset + limit) : undefined,
    };
  }

  async listImportRuns(params?: { limit?: number; cursor?: string }): Promise<PaginatedResult<ImportRunSummary>> {
    await delay();
    // Bounded import discovery: Active Agent receives run IDs with counters/errors projected ONLY from current-owned clients.
    // Admin receives operational-only nonmonetary metadata.
    let runs = this.importRuns.map((run) => {
      if (this.currentUser.role === 'AGENT') {
        // Agent projection: only show errors/counters relevant to their clients
        const ownedErrors = run.rejectionDetails?.filter((r) => r.recordRef.includes(this.currentUser.id) || r.recordRef.includes('CL-2026-0042')) || [];
        return {
          ...run,
          // Agent sees permitted projection
          rejectionDetails: ownedErrors
        };
      } else {
        // Admin sees operational summary without monetary totals
        return {
          ...run,
          rejectionDetails: run.rejectionDetails?.map((r) => ({
            recordRef: r.recordRef.split(' ')[0], // Redacted client details
            reason: r.reason
          }))
        };
      }
    });

    const limit = params?.limit || 10;
    return {
      items: runs.slice(0, limit),
      total: runs.length,
      page: 1,
      pageSize: limit,
      hasMore: false
    };
  }

  async getImportRun(id: string): Promise<ImportRunSummary> {
    await delay();
    const run = this.importRuns.find((r) => r.id === id);
    if (!run) throw this.createError(404, 'NOT_FOUND', 'Import run not found.');
    return run;
  }

  // --- Interactions & AI Follow-ups (Feature 4) ---

  async listInteractionSources(clientId: string): Promise<InteractionSource[]> {
    await delay();
    await this.loadClient(clientId);
    return this.interactions.filter((i) => i.clientId === clientId);
  }

  async getInteractionSource(clientId: string, sourceId: string): Promise<InteractionSource> {
    await delay();
    await this.loadClient(clientId);
    const source = this.interactions.find((i) => i.id === sourceId && i.clientId === clientId);
    if (!source) throw this.createError(404, 'NOT_FOUND', 'Interaction source not found.');
    return source;
  }

  async createInteractionSource(
    clientId: string,
    data: { channel: InteractionChannel; title: string; rawContent: string; metadata?: any }
  ): Promise<InteractionSource> {
    await delay();
    await this.loadClient(clientId);

    if (!data.title || data.title.trim().length < 3) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Interaction title is required.');
    }
    if (!data.rawContent || data.rawContent.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Interaction content/notes are required.');
    }

    const newSource: InteractionSource = {
      id: `SRC-INT-${Date.now().toString().slice(-4)}`,
      clientId,
      channel: data.channel,
      title: data.title.trim(),
      rawContent: data.rawContent.trim(),
      sourceMetadata: {
        timestamp: new Date().toISOString(),
        ...data.metadata
      },
      aiStatus: 'NONE',
      version: 1,
      createdAt: new Date().toISOString()
    };

    this.interactions.unshift(newSource);
    return newSource;
  }

  async registerAudioUpload(clientId: string, fileName: string, fileSizeBytes: number): Promise<EvidenceUploadRegistration> {
    await delay();
    await this.loadClient(clientId);

    // Audio format check
    const validExtensions = ['.mp3', '.m4a', '.wav'];
    const hasValidExt = validExtensions.some((ext) => fileName.toLowerCase().endsWith(ext));
    if (!hasValidExt) {
      throw this.createError(422, 'UNSUPPORTED_MEDIA_TYPE', 'Audio upload must be an MP3, M4A, or WAV file.');
    }

    const newSourceId = `SRC-AUD-${Date.now().toString().slice(-4)}`;
    const jobId = `JOB-TR-${Date.now().toString().slice(-4)}`;
    const s3Key = `clients/${clientId}/interactions/audio/${Date.now()}_${fileName}`;

    const newSource: InteractionSource = {
      id: newSourceId,
      clientId,
      channel: 'PHONE_AUDIO',
      title: `Client Audio Recording: ${fileName}`,
      rawContent: 'Awaiting audio transcription completion...',
      sourceMetadata: {
        timestamp: new Date().toISOString(),
        audioFileName: fileName,
        audioDurationSeconds: Math.round(fileSizeBytes / 16000)
      },
      transcriptionJobId: jobId,
      transcriptionStatus: 'PENDING',
      aiStatus: 'NONE',
      version: 1,
      createdAt: new Date().toISOString()
    };

    this.interactions.unshift(newSource);

    // Start background simulation for transcription
    setTimeout(() => {
      newSource.transcriptionStatus = 'COMPLETED';
      newSource.rawContent = `[Transcribed Audio: ${fileName}]\nClient called regarding scheduled KYC review and updated their residential address. Expressed interest in fixed deposit options.`;
      newSource.transcribedText = newSource.rawContent;
    }, 2000);

    return {
      evidenceId: newSourceId,
      jobId,
      directUploadUrl: `https://s3.ap-southeast-1.amazonaws.com/cs301-audio-protected/${s3Key}?auth=mock-scoped-put`,
      requiredHeaders: {
        'Content-Type': 'audio/mpeg',
        'x-amz-server-side-encryption': 'aws:kms'
      },
      expiresInSeconds: 900
    };
  }

  async queueAiJob(clientId: string, sourceId: string): Promise<AsyncAcceptedJob> {
    await delay();
    const source = await this.getInteractionSource(clientId, sourceId);

    // Contract requirement: READY source and AI_REQUESTED are distinct states
    source.aiStatus = 'AI_REQUESTED';
    const jobId = `JOB-AI-${Date.now().toString().slice(-4)}`;
    const proposalId = `PROP-AI-${Date.now().toString().slice(-4)}`;

    this.activeJobs.set(jobId, { status: 'PENDING', progress: 10, proposalId });

    // Simulate async processing (PENDING -> RUNNING -> COMPLETED)
    setTimeout(() => {
      const job = this.activeJobs.get(jobId);
      if (job) {
        job.status = 'RUNNING';
        job.progress = 60;
      }
    }, 1200);

    setTimeout(() => {
      const job = this.activeJobs.get(jobId);
      if (job) {
        job.status = 'COMPLETED';
        job.progress = 100;
        source.aiStatus = 'PROPOSAL_READY';
        source.aiProposalId = proposalId;

        // Grounded proposal seeded from source text
        this.aiProposals[proposalId] = {
          id: proposalId,
          sourceId,
          clientId,
          version: 1,
          status: 'DRAFT',
          proposedSummary: `Grounded extraction from ${source.title}: Client discussed relationship updates. Requested advisory documentation.`,
          sourceEvidenceQuotes: [
            `"${source.rawContent.slice(0, 80).replace(/\n/g, ' ')}..."`
          ],
          proposedClientFields: {},
          proposedFollowUpTasks: [
            {
              title: `Follow up on items discussed in ${source.title}`,
              description: 'Review client requirements and prepare response.',
              dueDate: '2026-10-12',
              priority: 'MEDIUM'
            }
          ],
          createdAt: new Date().toISOString()
        };
      }
    }, 2500);

    return {
      jobId,
      statusUrl: `/api/v1/clients/${clientId}/interaction-jobs/${jobId}`,
      message: 'AI processing job queued. Background worker will generate grounded draft proposal.',
      acceptedAt: new Date().toISOString()
    };
  }

  async retryAiSummary(): Promise<AsyncAcceptedJob> {
    throw new Error('Summary processing needs the connected server. Write a summary in this offline demo.');
  }

  async getInteractionJob(clientId: string, jobId: string) {
    await delay(100);
    const job = this.activeJobs.get(jobId);
    if (!job) {
      return {
        jobId,
        status: 'COMPLETED' as const,
        progressPercent: 100,
        proposalId: 'PROP-AI-001'
      };
    }
    return {
      jobId,
      status: job.status,
      progressPercent: job.progress,
      proposalId: job.proposalId
    };
  }

  async getAiProposal(clientId: string, proposalId: string): Promise<AiProposal> {
    await delay();
    await this.loadClient(clientId);
    const proposal = this.aiProposals[proposalId];
    if (!proposal) throw this.createError(404, 'NOT_FOUND', 'AI Proposal not found.');
    return proposal;
  }

  async updateAiProposal(clientId: string, proposalId: string, updates: Partial<AiProposal>, expectedVersion: number): Promise<AiProposal> {
    await delay();
    const proposal = await this.getAiProposal(clientId, proposalId);
    if (proposal.version !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'AI proposal has been updated by another session.');
    }
    const updated: AiProposal = {
      ...proposal,
      ...updates,
      version: proposal.version + 1
    };
    this.aiProposals[proposalId] = updated;
    return updated;
  }

  async reviewAiProposal(
    clientId: string,
    proposalId: string,
    decision: 'APPROVE' | 'REJECT' | 'CLARIFY',
    feedback?: string
  ): Promise<{ approvedInteractionId?: string; status: string }> {
    await delay();
    const proposal = await this.getAiProposal(clientId, proposalId);
    const client = await this.loadClient(clientId);
    const source = this.interactions.find((i) => i.id === proposal.sourceId);

    if (decision === 'REJECT') {
      proposal.status = 'REJECTED';
      proposal.staffFeedback = feedback;
      if (source) source.aiStatus = 'REJECTED';
      return { status: 'REJECTED' };
    }

    if (decision === 'CLARIFY') {
      proposal.status = 'CLARIFICATION_REQUESTED';
      proposal.staffFeedback = feedback;
      return { status: 'CLARIFICATION_REQUESTED' };
    }

    // Explicit approval creates authoritative records:
    proposal.status = 'APPROVED';
    if (source) source.aiStatus = 'APPROVED';

    // 1. Create approved interaction
    const approvedId = `APPR-INT-${Date.now().toString().slice(-4)}`;
    const approved: ApprovedInteraction = {
      id: approvedId,
      clientId,
      sourceId: proposal.sourceId,
      title: source?.title || 'Approved Interaction',
      channel: source?.channel || 'INTERNAL_NOTE',
      summary: proposal.proposedSummary,
      keyPoints: proposal.sourceEvidenceQuotes,
      approvedByStaffId: this.currentUser.id,
      approvedByStaffName: this.currentUser.name,
      timestamp: new Date().toISOString()
    };
    this.approvedInteractions.unshift(approved);

    // 2. Apply proposed field updates if approved
    if (proposal.proposedClientFields && Object.keys(proposal.proposedClientFields).length > 0) {
      const clientIndex = this.clients.findIndex((c) => c.id === clientId);
      this.clients[clientIndex] = {
        ...client,
        ...proposal.proposedClientFields,
        version: client.version + 1,
        updatedAt: new Date().toISOString()
      };
    }

    // 3. Create follow up tasks
    if (proposal.proposedFollowUpTasks && proposal.proposedFollowUpTasks.length > 0) {
      proposal.proposedFollowUpTasks.forEach((t, idx) => {
        this.tasks.unshift({
          id: `TSK-AI-${Date.now().toString().slice(-4)}-${idx}`,
          clientId,
          title: t.title,
          description: t.description,
          status: 'PENDING',
          priority: t.priority,
          dueDate: t.dueDate,
          inAppReminderEnabled: true,
          reminderNotice: `In-app reminder scheduled for ${t.dueDate} (staff alert only)`,
          linkedInteractionId: approvedId,
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString()
        });
      });
    }

    this.appendAudit('AI_PROPOSAL_REVIEWED', 'AI_PROPOSAL', proposalId, `Approved AI proposal and created interaction ${approvedId}`, 'SUCCESS', clientId);
    return { approvedInteractionId: approvedId, status: 'APPROVED' };
  }

  async manualSourceDecision(
    clientId: string,
    sourceId: string,
    decision: 'APPROVE' | 'REJECT',
    manualSummary: string,
    tasks: Array<{ title: string; description: string; dueDate: string; priority: 'LOW' | 'MEDIUM' | 'HIGH' }>
  ): Promise<{ approvedInteractionId?: string }> {
    await delay();
    const source = await this.getInteractionSource(clientId, sourceId);

    if (decision === 'REJECT') {
      source.aiStatus = 'REJECTED';
      return {};
    }

    const approvedId = `APPR-INT-MAN-${Date.now().toString().slice(-4)}`;
    const approved: ApprovedInteraction = {
      id: approvedId,
      clientId,
      sourceId: source.id,
      title: source.title,
      channel: source.channel,
      summary: manualSummary,
      keyPoints: ['Manually reviewed and approved by Relationship Manager.'],
      approvedByStaffId: this.currentUser.id,
      approvedByStaffName: this.currentUser.name,
      timestamp: new Date().toISOString()
    };
    this.approvedInteractions.unshift(approved);

    tasks.forEach((t, i) => {
      this.tasks.unshift({
        id: `TSK-MAN-${Date.now().toString().slice(-4)}-${i}`,
        clientId,
        title: t.title,
        description: t.description,
        status: 'PENDING',
        priority: t.priority,
        dueDate: t.dueDate,
        inAppReminderEnabled: true,
        reminderNotice: 'Staff in-app reminder enabled',
        linkedInteractionId: approvedId,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString()
      });
    });

    source.aiStatus = 'APPROVED';
    return { approvedInteractionId: approvedId };
  }

  async listApprovedInteractions(clientId: string): Promise<ApprovedInteraction[]> {
    await delay();
    await this.loadClient(clientId);
    return this.approvedInteractions.filter((i) => i.clientId === clientId);
  }

  async listFollowUpTasks(clientId: string): Promise<FollowUpTask[]> {
    await delay();
    await this.loadClient(clientId);
    return this.tasks.filter((t) => t.clientId === clientId);
  }

  async listFollowUpTasksForClients(clientIds: string[]): Promise<FollowUpTask[]> {
    await delay();
    for (const clientId of clientIds) await this.loadClient(clientId);
    return clientIds.flatMap((clientId) => this.tasks.filter((t) => t.clientId === clientId));
  }

  async createFollowUpTask(clientId: string, task: Omit<FollowUpTask, 'id' | 'createdAt' | 'updatedAt' | 'clientId'>): Promise<FollowUpTask> {
    await delay();
    await this.loadClient(clientId);
    const newTask: FollowUpTask = {
      id: `TSK-2026-${Date.now().toString().slice(-4)}`,
      clientId,
      ...task,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    };
    this.tasks.unshift(newTask);
    return newTask;
  }

  async updateFollowUpTask(clientId: string, taskId: string, updates: Partial<FollowUpTask>): Promise<FollowUpTask> {
    await delay();
    const index = this.tasks.findIndex((t) => t.id === taskId && t.clientId === clientId);
    if (index === -1) throw this.createError(404, 'NOT_FOUND', 'Task not found.');

    const updated = {
      ...this.tasks[index],
      ...updates,
      updatedAt: new Date().toISOString()
    };
    this.tasks[index] = updated;
    return updated;
  }

  // --- Documents & Human Evidence Review (Feature 5) ---

  async registerEvidenceUpload(
    clientId: string,
    docType: EvidenceDocumentType,
    fileName: string,
    fileSizeBytes: number,
    mimeType: string
  ): Promise<EvidenceUploadRegistration> {
    await delay();
    await this.loadClient(clientId);

    // Rule: Allow PDF/TIFF/JPEG/PNG. Reject DOC/DOCX.
    const ext = fileName.toLowerCase().slice(fileName.lastIndexOf('.'));
    if (ext === '.doc' || ext === '.docx') {
      throw this.createError(
        422,
        'UNSUPPORTED_DOCUMENT_FORMAT',
        'Word documents (.doc, .docx) are rejected by security policy. Evidence must be uploaded as PDF, TIFF, JPEG, or PNG.'
      );
    }
    const allowed = ['.pdf', '.tiff', '.tif', '.jpg', '.jpeg', '.png'];
    if (!allowed.includes(ext)) {
      throw this.createError(422, 'INVALID_FILE_TYPE', `Unsupported file extension ${ext}. Allowed formats: PDF, TIFF, JPEG, PNG.`);
    }

    const evidenceId = `EVD-2026-${Date.now().toString().slice(-4)}`;
    const jobId = `JOB-OCR-${Date.now().toString().slice(-4)}`;
    const s3Key = `clients/${clientId}/evidence/${docType.toLowerCase()}/v1_${fileName}`;

    const newEvidence: EvidenceObject = {
      id: evidenceId,
      clientId,
      documentType: docType,
      fileName,
      fileSizeBytes,
      mimeType,
      uploadStatus: 'REGISTERED',
      s3Key,
      directUploadUrl: `https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/${s3Key}?auth=mock-scoped-put`,
      viewAccessUrl: `https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/${s3Key}?auth=mock-scoped-get`,
      registeredAt: new Date().toISOString()
    };
    this.evidence.unshift(newEvidence);

    this.appendAudit('EVIDENCE_UPLOAD_REGISTERED', 'EVIDENCE', evidenceId, `Registered evidence metadata for ${fileName} (${docType})`, 'SUCCESS', clientId);

    return {
      evidenceId,
      jobId,
      directUploadUrl: newEvidence.directUploadUrl!,
      requiredHeaders: {
        'Content-Type': mimeType,
        'x-amz-server-side-encryption': 'aws:kms'
      },
      expiresInSeconds: 900
    };
  }

  async simulateDirectUpload(evidenceId: string, progressCallback?: (percent: number) => void): Promise<EvidenceObject> {
    const ev = this.evidence.find((e) => e.id === evidenceId);
    if (!ev) throw this.createError(404, 'NOT_FOUND', 'Evidence registration not found.');

    ev.uploadStatus = 'UPLOAD_IN_PROGRESS';
    for (let p = 20; p <= 100; p += 20) {
      await delay(80);
      if (progressCallback) progressCallback(p);
    }
    ev.uploadStatus = 'UPLOADED';
    ev.uploadedAt = new Date().toISOString();

    // Trigger synthetic OCR job
    const jobId = `JOB-OCR-${Date.now().toString().slice(-4)}`;
    const ocrJob: DocumentOcrJob = {
      jobId,
      evidenceId,
      clientId: ev.clientId,
      status: 'COMPLETED',
      progressPercent: 100,
      createdAt: new Date().toISOString(),
      completedAt: new Date().toISOString(),
      extractions: [
        {
          fieldKey: 'firstName',
          fieldLabel: 'Extracted First Name',
          extractedValue: 'BOON KENG',
          currentApprovedValue: 'Boon Keng',
          confidencePercent: 99.1,
          pageNumber: 1,
          boundingBoxLabel: 'Zone 1 - Visual',
          isMismatch: false,
          isLowConfidence: false,
          disposition: 'PENDING_REVIEW'
        },
        {
          fieldKey: 'address',
          fieldLabel: 'Extracted Address',
          extractedValue: '18 Marina Gardens Dr, #32-04',
          currentApprovedValue: '18 Marina Gardens Drive, #32-04',
          confidencePercent: 92.4,
          pageNumber: 1,
          boundingBoxLabel: 'Zone 2 - Address Block',
          isMismatch: false,
          isLowConfidence: false,
          disposition: 'PENDING_REVIEW'
        },
        {
          fieldKey: 'taxId',
          fieldLabel: 'Document Identifier Ref',
          extractedValue: 'SG-TAX-991204',
          currentApprovedValue: 'None',
          confidencePercent: 74.0,
          pageNumber: 1,
          boundingBoxLabel: 'Zone 3 - Footer',
          isMismatch: true,
          isLowConfidence: true,
          disposition: 'PENDING_REVIEW'
        }
      ]
    };
    this.ocrJobs[jobId] = ocrJob;

    // Attach to onboarding review
    const review = this.onboardingReviews[ev.clientId];
    if (review) {
      review.activeOcrJobs.unshift(ocrJob);
      const checklistItem = review.evidenceChecklist.find((c) => c.type === ev.documentType);
      if (checklistItem) {
        checklistItem.isSatisfied = true;
        checklistItem.evidenceId = ev.id;
      }
    }

    return ev;
  }

  async getDocumentJob(clientId: string, jobId: string): Promise<DocumentOcrJob> {
    await delay();
    const job = this.ocrJobs[jobId];
    if (!job) throw this.createError(404, 'NOT_FOUND', 'Document OCR job not found.');
    return job;
  }

  async getOnboardingReview(clientId: string): Promise<OnboardingReview> {
    await delay();
    await this.loadClient(clientId);
    let review = this.onboardingReviews[clientId];
    if (!review) {
      review = {
        clientId,
        reviewVersion: 1,
        declarationStatus: 'MISSING',
        declarationNotes: 'No declarations submitted yet.',
        evidenceChecklist: [
          { type: 'PASSPORT', label: 'Government Photo ID (Passport)', isMandatory: true, isSatisfied: false },
          { type: 'PROOF_OF_ADDRESS', label: 'Proof of Residential Address', isMandatory: true, isSatisfied: false }
        ],
        activeOcrJobs: [],
        status: 'IN_PROGRESS'
      };
      this.onboardingReviews[clientId] = review;
    }
    return review;
  }

  async classifyEvidence(clientId: string, evidenceId: string, documentType: EvidenceDocumentType, expectedVersion: number): Promise<{ evidenceId: string; documentType: EvidenceDocumentType; version: number }> {
    await delay();
    await this.loadClient(clientId);
    // Unclassified documents arrive only through cloud email intake, which the mock does not simulate.
    throw this.createError(404, 'NOT_FOUND', `No emailed document ${evidenceId} awaits a category (${documentType}, version ${expectedVersion}).`);
  }

  async setDeclarations(clientId: string, notes: string, expectedVersion: number): Promise<OnboardingReview> {
    await delay();
    const review = await this.getOnboardingReview(clientId);
    if (review.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Onboarding review version conflict.');
    }
    review.declarationNotes = notes;
    review.declarationStatus = 'SUBMITTED';
    review.reviewVersion += 1;
    return review;
  }

  async decideOnboarding(
    clientId: string,
    decision: 'APPROVED' | 'REJECTED' | 'ADDITIONAL_EVIDENCE_REQUESTED',
    notes: string,
    candidateOverrides: Record<string, string>,
    expectedVersion: number
  ): Promise<OnboardingReview> {
    await delay();
    const review = await this.getOnboardingReview(clientId);
    if (review.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Onboarding review version mismatch.');
    }

    review.status = decision;
    review.agentDecisionNotes = notes;
    review.reviewVersion += 1;

    // Apply any candidate overrides approved by agent
    if (decision === 'APPROVED') {
      const client = await this.loadClient(clientId);
      const updates: Partial<ClientProfile> = {
        verificationStatus: 'VERIFIED'
      };
      if (candidateOverrides.address) updates.address = candidateOverrides.address;
      if (candidateOverrides.postalCode) updates.postalCode = candidateOverrides.postalCode;

      const idx = this.clients.findIndex((c) => c.id === clientId);
      this.clients[idx] = {
        ...client,
        ...updates,
        version: client.version + 1,
        updatedAt: new Date().toISOString()
      };
    }

    this.appendAudit('ONBOARDING_DECIDED', 'CLIENT', clientId, `Agent recorded onboarding decision: ${decision} with notes: ${notes}`, 'SUCCESS', clientId);
    return review;
  }

  async reopenOnboarding(): Promise<OnboardingReview> { throw new Error('Reopening onboarding requires the real HTTP backend.'); }
  async getOnboardingHistory(): Promise<never> { throw new Error('Document history requires the real HTTP backend.'); }
  async listOperationsJobs(): Promise<never> { throw new Error('Operations jobs require the real HTTP backend.'); }
  async listReminders(): Promise<never> { throw new Error('Delivered reminders require the real HTTP backend.'); }
  async receiveChannelDemo(): Promise<never> { throw new Error('Channel intake requires the real HTTP backend.'); }

  async getEvidenceAccessUrl(evidenceId: string): Promise<{ accessUrl: string; expiresInSeconds: number }> {
    await delay();
    const ev = this.evidence.find((e) => e.id === evidenceId);
    if (!ev) throw this.createError(404, 'NOT_FOUND', 'Evidence not found.');
    // Audits URL issuance without leaking signed URL into payload
    this.appendAudit('AUDIT_LOGS_ACCESSED', 'EVIDENCE', evidenceId, `Issued short-lived read capability for evidence ${ev.fileName}`, 'SUCCESS', ev.clientId);
    return {
      accessUrl: ev.viewAccessUrl || `https://s3.ap-southeast-1.amazonaws.com/cs301-evidence-protected/${ev.s3Key}?auth=mock-token`,
      expiresInSeconds: 900
    };
  }

  // --- Risk, KYC & Completion (Feature 6) ---

  async getKycReview(clientId: string): Promise<KycReviewWorkspace> {
    await delay();
    await this.loadClient(clientId);
    let kyc = this.kycReviews[clientId];
    if (!kyc) {
      kyc = {
        clientId,
        reviewVersion: 1,
        reviewStatus: 'IN_REVIEW',
        riskAssessment: {
          id: `RA-${clientId}-01`,
          clientId,
          policyVersion: 'KYC-POLICY-2026.Q3-DETERMINISTIC',
          calculatedScore: 35,
          suggestedBand: 'LOW',
          factors: [
            { factorCode: 'DOMICILE_SG', description: 'Singapore tax resident and citizen', impact: 'LOW', scoreContribution: 10 },
            { factorCode: 'STANDARD_TXN', description: 'Standard domestic retail transactions', impact: 'LOW', scoreContribution: 15 }
          ],
          missingOrStaleInputs: [],
          isConfirmedByStaff: false,
          nextReviewDate: '2027-10-01'
        },
        contactAttempts: [],
        isDeadlineAnchored: false,
        isOnHold: false,
        completionHistory: []
      };
      this.kycReviews[clientId] = kyc;
    }
    return kyc;
  }

  async saveRiskInputs() { throw new Error('Risk determination requires the real local HTTP API.'); }

  async proposeRiskAssessment(clientId: string): Promise<KycReviewWorkspace> {
    await delay();
    const kyc = await this.getKycReview(clientId);
    const client = await this.loadClient(clientId);

    // Deterministic rules calculation
    let score = 20;
    const factors: KycReviewWorkspace['riskAssessment']['factors'] = [
      { factorCode: 'BASE_RISK', description: 'Baseline individual onboarding risk weight', impact: 'LOW', scoreContribution: 20 }
    ];

    if (client.status === 'INACTIVE' || client.verificationStatus === 'UNVERIFIED') {
      score += 35;
      factors.push({
        factorCode: 'UNVERIFIED_STATUS',
        description: 'Client profile has unverified or inactive identity records',
        impact: 'HIGH',
        scoreContribution: 35
      });
    }

    const accounts = this.accounts.filter((a) => a.clientId === clientId);
    const totalBalance = accounts.reduce((acc, a) => acc + parseFloat(a.balanceDecimal), 0);
    if (totalBalance > 500000) {
      score += 25;
      factors.push({
        factorCode: 'HIGH_ASSETS',
        description: 'High aggregate portfolio balance exceeds SGD 500k',
        impact: 'MEDIUM',
        scoreContribution: 25
      });
    }

    let band: RiskBand = 'LOW';
    if (score >= 65) band = 'HIGH';
    else if (score >= 40) band = 'MEDIUM';

    kyc.riskAssessment = {
      ...kyc.riskAssessment,
      calculatedScore: score,
      suggestedBand: band,
      factors,
      policyVersion: 'KYC-POLICY-2026.Q3-DETERMINISTIC'
    };
    kyc.reviewVersion += 1;

    return kyc;
  }

  async confirmRiskAssessment(
    clientId: string,
    confirmedBand: RiskBand,
    reason: string,
    nextReviewDate: string,
    expectedVersion: number
  ): Promise<KycReviewWorkspace> {
    await delay();
    if (!reason || reason.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A mandatory reason is required to confirm or override risk classification.');
    }
    const kyc = await this.getKycReview(clientId);
    if (kyc.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'KYC review version conflict.');
    }

    kyc.riskAssessment = {
      ...kyc.riskAssessment,
      isConfirmedByStaff: true,
      confirmedBand,
      confirmedByStaffName: this.currentUser.name,
      confirmationReason: reason,
      confirmedAt: new Date().toISOString(),
      nextReviewDate
    };
    kyc.reviewVersion += 1;

    // Update client profile riskBand
    const clientIndex = this.clients.findIndex((c) => c.id === clientId);
    if (clientIndex !== -1) {
      this.clients[clientIndex].riskBand = confirmedBand;
    }

    this.appendAudit('KYC_RISK_CONFIRMED', 'KYC_REVIEW', clientId, `Confirmed risk band ${confirmedBand} with reason: ${reason}`, 'SUCCESS', clientId);
    return kyc;
  }

  async recordContactAttempt(clientId: string, channel: ContactChannel, target: string): Promise<KycReviewWorkspace> {
    await delay();
    const kyc = await this.getKycReview(clientId);

    const isFirstContact = !kyc.isDeadlineAnchored;
    const deadlineDate = isFirstContact
      ? new Date(Date.now() + 14 * 24 * 60 * 60 * 1000).toISOString().split('T')[0]
      : kyc.responseDeadlineDate;

    const newAttempt = {
      id: `CNT-2026-${Date.now().toString().slice(-4)}`,
      clientId,
      channel,
      attemptedAt: new Date().toISOString(),
      initiatedByStaffName: this.currentUser.name,
      targetAddressOrNumber: target,
      deliveryStatus: 'DELIVERED' as const,
      sesMessageId: `ses-msg-${Date.now().toString().slice(-6)}-sg`,
      deliveryFeedbackNote: 'SES Delivered (250 OK). Note: SES delivery is not an actual client response.',
      qualifiesDeadlineAnchor: isFirstContact,
      deadlineAnchorDate: deadlineDate,
      clientResponded: false
    };

    kyc.contactAttempts.unshift(newAttempt);
    if (isFirstContact) {
      kyc.isDeadlineAnchored = true;
      kyc.responseDeadlineDate = deadlineDate;
    }
    kyc.reviewVersion += 1;

    this.appendAudit('KYC_CONTACT_RECORDED', 'KYC_REVIEW', clientId, `Recorded client contact via ${channel} to ${target}`, 'SUCCESS', clientId);
    return kyc;
  }

  async recordClientResponse(clientId: string, evidenceNotes: string, expectedVersion: number): Promise<KycReviewWorkspace> {
    await delay();
    if (!evidenceNotes || evidenceNotes.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Evidence of actual client response is required.');
    }
    const kyc = await this.getKycReview(clientId);
    if (kyc.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Review version conflict.');
    }

    if (kyc.contactAttempts.length > 0) {
      kyc.contactAttempts[0].clientResponded = true;
      kyc.contactAttempts[0].clientResponseEvidence = evidenceNotes;
      kyc.contactAttempts[0].clientResponseRecordedAt = new Date().toISOString();
    }
    kyc.reviewVersion += 1;
    return kyc;
  }

  async setKycHold(clientId: string, reason: string, expectedVersion: number): Promise<KycReviewWorkspace> {
    await delay();
    if (!reason || reason.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A mandatory reason is required to place KYC review on HOLD.');
    }
    const kyc = await this.getKycReview(clientId);
    if (kyc.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Review version conflict.');
    }

    kyc.isOnHold = true;
    kyc.holdReason = reason;
    kyc.holdSetAt = new Date().toISOString();
    kyc.reviewStatus = 'ON_HOLD';
    kyc.reviewVersion += 1;

    this.appendAudit('KYC_HOLD_SET', 'KYC_REVIEW', clientId, `Placed review on HOLD with reason: ${reason}`, 'SUCCESS', clientId);
    return kyc;
  }

  async resolveKycHold(clientId: string, reason: string, expectedVersion: number): Promise<KycReviewWorkspace> {
    await delay();
    if (!reason || reason.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'A mandatory reasoned resolution is required to clear HOLD.');
    }
    const kyc = await this.getKycReview(clientId);
    if (kyc.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Review version conflict.');
    }

    kyc.isOnHold = false;
    kyc.holdResolutionReason = reason;
    kyc.reviewStatus = 'IN_REVIEW';
    kyc.reviewVersion += 1;

    this.appendAudit('KYC_HOLD_RESOLVED', 'KYC_REVIEW', clientId, `Resolved KYC HOLD with determination: ${reason}`, 'SUCCESS', clientId);
    return kyc;
  }

  async completeKycReview(
    clientId: string,
    confirmedBand: RiskBand,
    nextReviewDate: string,
    evidenceNotes: string,
    expectedVersion: number
  ): Promise<KycReviewWorkspace> {
    await delay();
    if (!evidenceNotes || evidenceNotes.trim().length < 5) {
      throw this.createError(422, 'VALIDATION_ERROR', 'Evidence documentation notes required to complete KYC cycle.');
    }
    const kyc = await this.getKycReview(clientId);
    if (kyc.reviewVersion !== expectedVersion) {
      throw this.createError(409, 'VERSION_CONFLICT', 'Review version conflict.');
    }

    if (kyc.isOnHold) {
      throw this.createError(422, 'CANNOT_COMPLETE_ON_HOLD', 'Cannot complete KYC review while status is ON HOLD. Resolve hold first.');
    }

    kyc.reviewStatus = 'COMPLETED';
    kyc.completionHistory.unshift({
      completedAt: new Date().toISOString(),
      completedByStaffName: this.currentUser.name,
      confirmedRiskBand: confirmedBand,
      nextReviewDate,
      evidenceNotes
    });
    kyc.reviewVersion += 1;

    this.appendAudit('KYC_REVIEW_COMPLETED', 'KYC_REVIEW', clientId, `Completed periodic review cycle. Confirmed band: ${confirmedBand}`, 'SUCCESS', clientId);
    return kyc;
  }

  // --- Protected Audit Viewer (Feature 7) ---

  async queryAuditEvents(params?: {
    startDate?: string;
    endDate?: string;
    actor?: string;
    action?: AuditAction;
    outcome?: string;
    entityType?: string;
    cursor?: string;
    limit?: number;
  }): Promise<PaginatedResult<AuditEvent>> {
    await delay();
    if (this.currentUser.role !== 'ADMIN' && this.currentUser.role !== 'ROOT') {
      throw this.createError(403, 'FORBIDDEN_AUDIT', 'Protected Audit Log Viewer is restricted to administrators.');
    }

    let list = [...this.auditEvents];
    if (this.currentUser.role === 'ADMIN') {
      // Root outranks Operations Admin: hide what root did and what was done to a root account.
      const rootIds = new Set(this.users.filter((u) => u.role === 'ROOT').map((u) => u.id));
      list = list.filter((a) => a.actorRole !== 'ROOT' && !rootIds.has(a.actorUserId) && !rootIds.has(a.entityId));
    }

    if (params?.actor) {
      const q = params.actor.toLowerCase();
      list = list.filter((a) => a.actorName.toLowerCase().includes(q) || a.actorUserId.toLowerCase().includes(q));
    }
    if (params?.action) {
      list = list.filter((a) => a.action === params.action);
    }
    if (params?.outcome) {
      list = list.filter((a) => a.outcome === params.outcome);
    }
    if (params?.entityType) {
      list = list.filter((a) => a.entityType === params.entityType);
    }
    if (params?.startDate) {
      list = list.filter((a) => a.timestamp >= params.startDate!);
    }
    if (params?.endDate) {
      list = list.filter((a) => a.timestamp <= params.endDate!);
    }

    const limit = params?.limit || 15;
    return {
      items: list.slice(0, limit),
      total: list.length,
      page: 1,
      pageSize: limit,
      hasMore: list.length > limit
    };
  }
}
