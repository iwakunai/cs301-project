import { Component, type ReactNode } from 'react';
import { AlertTriangle } from 'lucide-react';

export class WorkspaceErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return <main className="application-error" role="alert"><AlertTriangle size={32} /><h1>This view could not be displayed</h1><p>Reload the workspace to recover. If a save was in progress, check the record before submitting it again.</p><button className="task-button task-button-primary" onClick={() => window.location.reload()}>Reload workspace</button></main>;
  }
}
