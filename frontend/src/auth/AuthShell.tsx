import type { ReactNode } from 'react';
import { LockKeyhole, ShieldCheck } from 'lucide-react';
import { AssetAttribution, BrandSignature, Mascot } from '../brand/Brand';

/** Same staff sign-in design as the local app; no authentication logic in this shell. */
export function AuthShell({ children }: { children: ReactNode }) {
  return <div className="login-shell">
    <section className="login-story">
      <a className="login-brand" href="/" aria-label="Scrooge Global Bank"><BrandSignature /></a>
      <div className="login-story-content"><p className="eyebrow">THE RELATIONSHIP WORKSPACE</p><h1>Relationships,<br />well looked after.</h1>
        <p>A clear view of your clients. A considered next step. One connected workspace for the people behind every relationship.</p>
        <div className="login-mascot-panel"><Mascot name="money" /></div>
        <div className="login-value"><ShieldCheck size={18} /><span>Staff access protected by multi-factor authentication</span></div>
      </div><div><p className="login-footer"><span className="environment-dot" />SYNTHETIC DATA ONLY</p><AssetAttribution /></div>
    </section>
    <main className="login-form-wrap"><div className="login-form-card">
      <div className="login-lock"><LockKeyhole size={24} /></div>{children}
    </div></main>
  </div>;
}
