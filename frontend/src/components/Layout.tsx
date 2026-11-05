import React, { useState } from 'react';
import { AssetAttribution, BrandSignature, MotionToggle } from '../brand/Brand';
import { ClientFinder } from './ClientFinder';
import { useAuth } from '../auth/AuthContext';
import { SessionWarning } from '../auth/SecurityPage';
import { confirmWorkspaceLeave } from './draftGuard';
import { Users, Shield, FileSpreadsheet, LogOut, FolderOpen, Layers, Landmark, ChevronRight, Menu, X } from 'lucide-react';

interface LayoutProps {
  currentRoute: string;
  onRouteChange: (route: string) => void;
  breadcrumbs?: Array<{ label: string; route?: string }>;
  children: React.ReactNode;
}

export const workspaceRoutes = (role: string | null) => [...(role === 'AGENT'
  ? [{ route: 'dashboard', label: 'My dashboard', icon: Layers }, { route: 'clients', label: 'My clients', icon: FolderOpen }, { route: 'import-runs', label: 'Data imports', icon: FileSpreadsheet }]
  : role === 'ADMIN'
  ? [{ route: 'staff', label: 'Agent management', icon: Users }, { route: 'clients', label: 'Client directory', icon: FolderOpen }, { route: 'audit', label: 'Audit log', icon: Shield }, { route: 'import-runs', label: 'Data imports', icon: FileSpreadsheet }]
  : role === 'ROOT' ? [{ route: 'staff', label: 'Admin management', icon: Users }, { route: 'audit', label: 'Audit log', icon: Shield }] : []), ...(role ? [{ route: 'security', label: 'Sign-in & security', icon: Shield }] : [])];

export const Layout: React.FC<LayoutProps> = ({ currentRoute, onRouteChange, breadcrumbs = [], children }) => {
  const [menuOpen, setMenuOpen] = useState(false);
  const [signOutError, setSignOutError] = useState('');
  const [signingOut, setSigningOut] = useState(false);
  const { currentUser, role, signOut } = useAuth();
  const routes = workspaceRoutes(role);
  const roleLabel = role === 'AGENT' ? 'Relationship manager' : role === 'ADMIN' ? 'Operations admin' : 'Root administrator';
  const initials = currentUser?.name.split(' ').map(part => part[0]).slice(0, 2).join('');
  const leave = async () => { if (!confirmWorkspaceLeave()) return; setSigningOut(true); setSignOutError(''); try { await signOut(); } catch { setSignOutError('Sign out did not complete. Check your connection and try again.'); } finally { setSigningOut(false); } };

  return <div className="workspace-shell">
    <a className="skip-link" href="#workspace-main" onClick={event => { event.preventDefault(); const main = document.getElementById('workspace-main'); main?.focus(); main?.scrollIntoView({ block: 'start' }); }}>Skip to main content</a>
    <aside className="workspace-sidebar">
      <div className="workspace-brand"><a href={role === 'AGENT' ? '#dashboard' : '#staff'} aria-label="Scrooge Global Bank workspace"><BrandSignature compact /></a><button className="mobile-menu-button" aria-label={menuOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={menuOpen} aria-controls="workspace-navigation" onClick={() => setMenuOpen(open => !open)}>{menuOpen ? <X size={22} /> : <Menu size={22} />}</button></div>
      <nav id="workspace-navigation" aria-label="Workspace navigation" className={menuOpen ? 'mobile-navigation-open' : ''}>
        <p className="nav-heading">{role === 'AGENT' ? 'RELATIONSHIPS' : 'ADMINISTRATION'}</p>
        {routes.map(({ route, label, icon: Icon }) => {
          const active = route === 'clients' ? currentRoute.startsWith('client') : currentRoute === route;
          return <button key={route} aria-current={active ? 'page' : undefined} onClick={() => { onRouteChange(route); setMenuOpen(false); }} className={`nav-item ${active ? 'nav-item-active' : ''}`}><Icon size={19} /><span>{label}</span>{active && <ChevronRight size={15} className="ml-auto" />}</button>;
        })}
        {role === 'ROOT' && <p className="root-boundary">Root manages administrator accounts. Client and monetary workflows are restricted.</p>}
      </nav>
      <div className="sidebar-footer" />
    </aside>
    <div className="workspace-content">
      <SessionWarning />
      <div role="note" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-950">Demo environment · Use synthetic data only</div>
      <header className="workspace-header">
        <nav aria-label="Breadcrumb" className="workspace-breadcrumbs"><span className="breadcrumb-home">Workspace</span>{breadcrumbs.map((crumb, index) => <React.Fragment key={index}><ChevronRight size={14} />{crumb.route ? <button onClick={() => onRouteChange(crumb.route!)}>{crumb.label}</button> : <span>{crumb.label}</span>}</React.Fragment>)}</nav>
        {role !== 'ROOT' && <ClientFinder onNavigate={onRouteChange} />}
        <div className="workspace-user"><span className="user-avatar" aria-hidden="true">{initials}</span><div className="user-detail"><strong>{currentUser?.name}</strong><span>{roleLabel}</span></div><button disabled={signingOut} onClick={leave} className="sign-out-button" aria-label="Sign out" title="Sign out"><LogOut size={17} /><span>{signingOut ? 'Signing out…' : 'Sign Out'}</span></button></div>
      </header>
      <main id="workspace-main" tabIndex={-1} className="workspace-main space-y-6">{signOutError && <p className="login-error" role="alert">{signOutError}</p>}{children}</main>
      <footer className="workspace-footer"><span>Scrooge Global Bank · Staff workspace</span><MotionToggle /><AssetAttribution /></footer>
    </div>
  </div>;
};
