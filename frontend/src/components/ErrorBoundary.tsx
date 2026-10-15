import { Component, type ReactNode } from 'react';
import { AlertTriangle } from 'lucide-react';
import { AssetAttribution, BrandSignature, Mascot } from '../brand/Brand';

export class WorkspaceErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return <main className="application-error"><BrandSignature /><Mascot /><div role="alert"><h1>This view could not be displayed</h1><p className="brand-tip">A muddle in the Money Bin.</p><p>Reload the workspace to recover. If a save was in progress, check the record before submitting it again.</p></div><button className="task-button task-button-primary" onClick={() => window.location.reload()}>Reload workspace</button><AssetAttribution /></main>;
  }
}
