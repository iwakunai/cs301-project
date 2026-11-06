import React, { useState, useEffect, useRef, lazy, Suspense } from 'react';
import { confirmWorkspaceLeave, hashChangeMessage } from './components/draftGuard';
import { clearDocumentHandoff, isDocumentHandoffTarget } from './components/files/fileHandoff';
import { AuthProvider, useAuth } from './auth/AuthContext';
import { MotionProvider, BrandSignature, AssetAttribution, MotionToggle } from './brand/Brand';
import { LoadingState, AccessState, RequestError } from './components/Feedback';
import { WorkspaceErrorBoundary } from './components/ErrorBoundary';
import { Layout, workspaceRoutes } from './components/Layout';
const RmDashboard = lazy(() => import('./features/dashboard/RmDashboard').then(module => ({ default: module.RmDashboard })));
const ClientList = lazy(() => import('./features/clients/ClientList').then(module => ({ default: module.ClientList })));
const ClientDetailShell = lazy(() => import('./features/clients/ClientDetailShell').then(module => ({ default: module.ClientDetailShell })));
const StaffManagement = lazy(() => import('./features/users/StaffManagement').then(module => ({ default: module.StaffManagement })));
const ImportRunsView = lazy(() => import('./features/transactions/ImportRunsView').then(module => ({ default: module.ImportRunsView })));
const AuditViewer = lazy(() => import('./features/audit/AuditViewer').then(module => ({ default: module.AuditViewer })));
import { LoginPage as LocalLoginPage, PasswordResetPage } from './auth/LoginPage';
import { SecurityPage as LocalSecurityPage } from './auth/SecurityPage';
import { cognitoMode, isCallback } from './auth/cognito';
import { CognitoCallback, CognitoLoginPage, CognitoSecurityPage } from './auth/CognitoPages';

// Build-time switch (VITE_AUTH_MODE): the unused auth UI is tree-shaken from the bundle.
const LoginPage = cognitoMode ? CognitoLoginPage : LocalLoginPage;
const SecurityPage = cognitoMode ? CognitoSecurityPage : LocalSecurityPage;
import { Lock, LogIn, Shield, Users, ArrowRight, Download } from 'lucide-react';

const AppContent: React.FC = () => {
  const { session, currentUser, role, isLoading, sessionError, retrySession } = useAuth();

  // Router state parsed from window.location.hash
  // Supported patterns:
  // #dashboard
  // #clients
  // #client/:clientId
  // #client/:clientId/:tab
  // #staff
  // #audit
  // #import-runs
  // #login
  const [route, setRoute] = useState<string>('dashboard');
  const [activeClientId, setActiveClientId] = useState<string | null>(null);
  const [activeClientTab, setActiveClientTab] = useState<string>('overview');
  const acceptedHash = useRef(window.location.hash);
  const forcedLeave = useRef(false);
  useEffect(() => { if (!session) clearDocumentHandoff(); }, [session]);
  useEffect(() => { const leave = () => { forcedLeave.current = true; clearDocumentHandoff(); }; window.addEventListener('crm-ownership-lost', leave); return () => window.removeEventListener('crm-ownership-lost', leave); }, []);

  const parseHash = () => {
    const hash = window.location.hash.replace(/^#\/?/, '');
    if (!hash) {
      if (role === 'AGENT') return { page: 'dashboard' };
      return { page: 'staff' };
    }

    const parts = hash.split('/');
    if (parts[0] === 'client' && parts[1]) {
      return {
        page: 'client-detail',
        clientId: parts[1],
        tab: parts[2] || 'overview'
      };
    }

    return { page: parts[0] };
  };

  useEffect(() => {
    const handleHashChange = () => {
      if (session && !forcedLeave.current && window.location.hash !== acceptedHash.current && !confirmWorkspaceLeave(isDocumentHandoffTarget(window.location.hash) ? 'Move the selected document to Documents? Other unsaved drafts in this workspace will be discarded.' : hashChangeMessage(acceptedHash.current, window.location.hash))) {
        clearDocumentHandoff();
        window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}${acceptedHash.current}`);
        return;
      }
      acceptedHash.current = window.location.hash;
      forcedLeave.current = false;
      const parsed = parseHash();
      if (parsed.page === 'client-detail' && parsed.clientId) {
        setRoute('client-detail');
        setActiveClientId(parsed.clientId);
        setActiveClientTab(parsed.tab || 'overview');
      } else {
        setRoute(parsed.page);
        setActiveClientId(null);
      }
    };

    window.addEventListener('hashchange', handleHashChange);
    handleHashChange();

    return () => window.removeEventListener('hashchange', handleHashChange);
  }, [role, session]);

  const navigateTo = (newRoute: string) => {
    window.location.hash = `#${newRoute}`;
  };

  const handleSelectClient = (clientId: string, tab: string = 'overview') => {
    window.location.hash = `#client/${clientId}/${tab}`;
  };

  if (isCallback()) return <CognitoCallback />;
  if (isLoading) return <div className="app-loading"><BrandSignature /><LoadingState fullPage label="Opening your secure workspace…" /><MotionToggle /><AssetAttribution /></div>;
  if (route === 'reset-password' && !cognitoMode) return <PasswordResetPage />;
  if (sessionError && !session) return <main className="app-loading"><BrandSignature /><RequestError error={sessionError} onRetry={retrySession} /><AssetAttribution /></main>;
  if (!session) return <LoginPage />;

  const homeRoute = role === 'AGENT' ? 'dashboard' : 'staff';
  const allowedPage = workspaceRoutes(role).some(item => item.route === route) ||
    (route === 'client-detail' && (role === 'AGENT' || role === 'ADMIN'));
  const knownClientTabs = ['overview','accounts','transactions','interactions','evidence','kyc','tasks'];
  const forbiddenClientTab = route === 'client-detail' && role === 'ADMIN' && activeClientTab !== 'overview';
  const unknownClientTab = route === 'client-detail' && !knownClientTabs.includes(activeClientTab);
  if (!allowedPage || forbiddenClientTab || unknownClientTab) {
    const knownPage = ['dashboard','staff','clients','client-detail','audit','import-runs','security'].includes(route);
    return <Layout currentRoute={route} onRouteChange={navigateTo} breadcrumbs={[{label:'Staff CRM',route:homeRoute}]}>
      <AccessState notFound={!knownPage || unknownClientTab} description={forbiddenClientTab ? 'Administrators can view client profiles and assignments. Accounts, transactions, conversations, evidence and KYC decisions belong to the assigned Agent.' : 'Use your workspace navigation to open a page available to your account.'} action={<button className="task-button task-button-primary" onClick={() => navigateTo(forbiddenClientTab ? `client/${activeClientId}/overview` : homeRoute)}>{forbiddenClientTab ? 'View client overview' : 'Return to my workspace'}</button>} />
    </Layout>;
  }

  // Construct breadcrumbs
  const breadcrumbs: Array<{ label: string; route?: string }> = [{ label: 'Staff CRM', route: role === 'AGENT' ? 'dashboard' : 'staff' }];

  if (route === 'dashboard') {
    breadcrumbs.push({ label: 'RM Dashboard' });
  } else if (route === 'clients') {
    breadcrumbs.push({ label: 'Client Directory' });
  } else if (route === 'client-detail' && activeClientId) {
    breadcrumbs.push({ label: role === 'ADMIN' ? 'Client directory' : 'My clients', route: 'clients' });
    breadcrumbs.push({ label: activeClientId.length > 18 ? `Client ${activeClientId.slice(0,8)}` : activeClientId, route: `client/${activeClientId}` });
    if (activeClientTab) {
      breadcrumbs.push({ label: ({overview:'Overview',accounts:'Accounts',transactions:'Transactions',interactions:'Interactions & AI',evidence:'Documents & onboarding',kyc:'KYC & risk',tasks:'Follow-up tasks'} as Record<string,string>)[activeClientTab] || activeClientTab });
    }
  } else if (route === 'staff') {
    breadcrumbs.push({ label: role === 'ROOT' ? 'Admin management' : 'Agent management' });
  } else if (route === 'audit') {
    breadcrumbs.push({ label: 'Protected Audit Log' });
  } else if (route === 'import-runs') {
    breadcrumbs.push({ label: 'Ingestion Runs' });
  } else if (route === 'security') {
    breadcrumbs.push({ label: 'Sign-in & security' });
  }

  return (
    <Layout
      currentRoute={route}
      onRouteChange={navigateTo}
      breadcrumbs={breadcrumbs}
    >
      {/* Route Views */}
      {route === 'dashboard' && role === 'AGENT' && (
        <RmDashboard
          onNavigateToClients={() => navigateTo('clients')}
          onSelectClient={handleSelectClient}
        />
      )}

      {route === 'clients' && (
        <ClientList onSelectClient={(id) => handleSelectClient(id, 'overview')} />
      )}

      {route === 'client-detail' && activeClientId && (
        <ClientDetailShell
          clientId={activeClientId}
          activeTab={activeClientTab}
          onTabChange={(tab) => {
            window.location.hash = `#client/${activeClientId}/${tab}`;
          }}
          onBackToList={() => navigateTo('clients')}
        />
      )}

      {route === 'staff' && <StaffManagement />}
      {route === 'security' && <SecurityPage />}

      {route === 'audit' && <AuditViewer />}

      {route === 'import-runs' && <ImportRunsView />}
    </Layout>
  );
};

export default function App() {
  return (
    <MotionProvider><WorkspaceErrorBoundary><AuthProvider>
      <Suspense fallback={<div className="app-loading"><BrandSignature /><LoadingState fullPage label="Loading workspace view…" /><MotionToggle /><AssetAttribution /></div>}><AppContent /></Suspense>
    </AuthProvider></WorkspaceErrorBoundary></MotionProvider>
  );
}
