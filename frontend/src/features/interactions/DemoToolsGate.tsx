import { lazy, Suspense } from 'react';
import type { SelectedFile } from '../../components/files/fileRules';

// Vite replaces these constants before bundling. Normal release builds contain
// neither the import nor the simulator module; a server flag cannot add it back.
const DemoTools = import.meta.env.DEV || import.meta.env.MODE === 'demo'
  ? lazy(() => import('./DemoTools'))
  : null;

export type DemoToolsProps = {
  clientId: string;
  clientName: string;
  allowed: boolean;
  onAccepted: (sourceId: string) => void;
  onMoveAudio: (item: SelectedFile) => boolean;
};

export function DemoToolsGate(props: DemoToolsProps) {
  if (!DemoTools || props.allowed !== true) return null;
  return <Suspense fallback={<p role="status">Loading demo tools…</p>}><DemoTools {...props}/></Suspense>;
}
