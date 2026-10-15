import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import './feedback.css';
import { verifiedQuote } from './messages';

const MotionContext = createContext({ enabled: true, toggle: () => {} });

export function MotionProvider({ children }: { children: ReactNode }) {
  const [enabled, setEnabled] = useState(true);
  return <MotionContext.Provider value={{ enabled, toggle: () => setEnabled(value => !value) }}><div data-motion={enabled ? 'enabled' : 'paused'}>{children}</div></MotionContext.Provider>;
}

export function MotionToggle() {
  const { enabled, toggle } = useContext(MotionContext);
  return <button type="button" className="motion-toggle" aria-pressed={!enabled} onClick={toggle}>{enabled ? 'Pause decorative motion' : 'Enable decorative motion'}</button>;
}

/** Original geometric bank monogram used when character art cannot load. */
export function BrandMark({ className = '' }: { className?: string }) {
  return <span className={`bank-monogram ${className}`} aria-hidden="true"><svg viewBox="0 0 48 48" fill="none"><path d="M24 3 43 14v20L24 45 5 34V14L24 3Z" stroke="currentColor" strokeWidth="1.5" /><path d="M32 15H20a5 5 0 0 0 0 10h8a5 5 0 0 1 0 10H16M24 10v29" stroke="currentColor" strokeWidth="2.5" /></svg></span>;
}

export function BrandSignature({ compact = false }: { compact?: boolean }) {
  return <span className={`brand-signature ${compact ? 'brand-signature-compact' : ''}`}><Mascot name="icon" className="brand-icon" /><span><strong>Scrooge</strong><small>GLOBAL BANK</small></span></span>;
}

export function AssetAttribution() {
  return <div className="brand-credits"><p className="asset-attribution"><a target="_blank" rel="noopener noreferrer" href="https://icons8.com/icon/g9WlUmKRlfva/scrooge-mcduck">Scrooge Mcduck</a> icon by <a target="_blank" rel="noopener noreferrer" href="https://icons8.com">Icons8</a></p><details><summary>About &amp; credits</summary><div><strong>Scrooge Global Bank</strong><p>A staff CRM with a little Money Bin character.</p><p>Scrooge McDuck character artwork: Disney. Supplied GIF artwork is recorded in the project's asset notices; the Level Up sticker is credited to Percolate Galactic.</p><p>Interface tips are original project copy. The short login quotation is sourced from <a href={verifiedQuote.source} target="_blank" rel="noopener noreferrer">Disney D23</a>.</p></div></details></div>;
}

type MascotName = 'money' | 'vault' | 'portfolio' | 'celebration' | 'icon';
/** Reviewed runtime derivatives ship in normal builds; originals stay local. */
export function Mascot({ name = 'money', animate = false, className = '' }: { name?: MascotName; animate?: boolean; className?: string }) {
  const [frame, setFrame] = useState(0);
  const [available, setAvailable] = useState(true);
  const [visible, setVisible] = useState(false);
  const [reduced, setReduced] = useState(true);
  const [documentVisible, setDocumentVisible] = useState(true);
  const { enabled } = useContext(MotionContext);
  const root = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduced(query.matches);
    update(); query.addEventListener('change', update);
    const updateVisibility = () => setDocumentVisible(document.visibilityState === 'visible');
    updateVisibility(); document.addEventListener('visibilitychange', updateVisibility);
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting));
    if (root.current) observer.observe(root.current);
    return () => { query.removeEventListener('change', update); document.removeEventListener('visibilitychange', updateVisibility); observer.disconnect(); };
  }, []);
  useEffect(() => {
    setFrame(0);
    if (!animate || reduced || !enabled || !visible || !documentVisible || name !== 'money') return;
    // One finite cycle, using the source's actual timing; no endless GIF timeline.
    const timings = [480, 100, 100, 100, 100];
    let index = 0;
    let timer = window.setTimeout(function advance() {
      index += 1; setFrame(index);
      if (index < 5) timer = window.setTimeout(advance, timings[index]);
    }, timings[0]);
    return () => window.clearTimeout(timer);
  }, [animate, reduced, enabled, visible, documentVisible, name]);
  return <span ref={root} className={`mascot ${className}`} aria-hidden="true">
    {available ? <img src={`/scrooge/${name}${name === 'money' ? `-${frame}` : ''}.${name === 'icon' ? 'svg' : 'webp'}`} onError={() => setAvailable(false)} alt="" width={name === 'icon' ? 48 : name === 'vault' ? 300 : name === 'portfolio' ? 250 : name === 'celebration' ? 393 : 178} height={name === 'icon' ? 48 : name === 'vault' ? 200 : name === 'portfolio' ? 188 : name === 'celebration' ? 480 : 157} decoding="async" /> : <BrandMark />}
  </span>;
}
