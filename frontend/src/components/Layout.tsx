import React, { useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { Users, Shield, FileSpreadsheet, LogOut, FolderOpen, Layers, Landmark, ChevronRight, Menu, X } from 'lucide-react';

interface LayoutProps {
  currentRoute: string;
  onRouteChange: (route: string) => void;
  breadcrumbs?: Array<{ label: string; route?: string }>;
  children: React.ReactNode;
}

export const workspaceRoutes = (role: string | null) => role === 'AGENT'
  ? [{ route: 'dashboard', label: 'My dashboard', icon: Layers }, { route: 'clients', label: 'My clients', icon: FolderOpen }, { route: 'import-runs', label: 'Data imports', icon: FileSpreadsheet }]
  : role === 'ADMIN'
  ? [{ route: 'staff', label: 'Agent management', icon: Users }, { route: 'clients', label: 'Client directory', icon: FolderOpen }, { route: 'audit', label: 'Audit log', icon: Shield }, { route: 'import-runs', label: 'Data imports', icon: FileSpreadsheet }]
  : role === 'ROOT' ? [{ route: 'staff', label: 'Admin management', icon: Users }] : [];

export const Layout: React.FC<LayoutProps> = ({ currentRoute, onRouteChange, breadcrumbs = [], children }) => {
  const [menuOpen, setMenuOpen] = useState(false);
  const { currentUser, role, signOut } = useAuth();
  const routes = workspaceRoutes(role);
  const roleLabel = role === 'AGENT' ? 'Relationship manager' : role === 'ADMIN' ? 'Operations admin' : 'Root administrator';
  const initials = currentUser?.name.split(' ').map(part => part[0]).slice(0, 2).join('');

  return <div className="workspace-shell">
    <a className="skip-link" href="#workspace-main">Skip to main content</a>
    <aside className="workspace-sidebar">
      <div className="workspace-brand"><span className="brand-mark"><Landmark size={22} /></span><div><strong>Scrooge</strong><span>Global Bank · CRM</span></div><button className="mobile-menu-button" aria-label={menuOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={menuOpen} aria-controls="workspace-navigation" onClick={() => setMenuOpen(open => !open)}>{menuOpen ? <X size={22} /> : <Menu size={22} />}</button></div>
      <nav id="workspace-navigation" aria-label="Workspace navigation" className={menuOpen ? 'mobile-navigation-open' : ''}>
        <p className="nav-heading">WORKSPACE</p>
        {routes.map(({ route, label, icon: Icon }) => {
          const active = route === 'clients' ? currentRoute.startsWith('client') : currentRoute === route;
          return <button key={route} aria-current={active ? 'page' : undefined} onClick={() => { onRouteChange(route); setMenuOpen(false); }} className={`nav-item ${active ? 'nav-item-active' : ''}`}><Icon size={19} /><span>{label}</span>{active && <ChevronRight size={15} className="ml-auto" />}</button>;
        })}
        {role === 'ROOT' && <p className="root-boundary">Root manages administrator accounts. Client and monetary workflows are restricted.</p>}
      </nav>
      <div className="sidebar-environment"><span className="environment-dot" /><strong>Local workspace</strong><span>Synthetic data only</span></div>
    </aside>
    <div className="workspace-content">
      <header className="workspace-header">
        <nav aria-label="Breadcrumb" className="workspace-breadcrumbs"><span className="breadcrumb-home">Workspace</span>{breadcrumbs.map((crumb, index) => <React.Fragment key={index}><ChevronRight size={14} />{crumb.route ? <button onClick={() => onRouteChange(crumb.route!)}>{crumb.label}</button> : <span>{crumb.label}</span>}</React.Fragment>)}</nav>
        <div className="workspace-user"><span className="user-avatar" aria-hidden="true">{initials}</span><div className="user-detail"><strong>{currentUser?.name}</strong><span>{roleLabel}</span></div><button onClick={() => signOut().catch(() => window.alert('Sign out failed. Please retry while the server is available.'))} className="sign-out-button" aria-label="Sign out" title="Sign out"><LogOut size={17} /><span>Sign Out</span></button></div>
      </header>
      <main id="workspace-main" className="workspace-main space-y-6">{children}</main>
    </div>
  </div>;
};
