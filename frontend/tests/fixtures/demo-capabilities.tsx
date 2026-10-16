import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { DemoToolsGate } from '../../src/features/interactions/DemoToolsGate';
import '../../src/index.css';
import '../../src/design-system.css';

// Page-memory fixture controls emulate a refreshed trusted session. These are
// deliberately outside the product and do not turn on any server endpoint.
function Fixture() {
  const [allowed, setAllowed] = useState<boolean | undefined>();
  return <main className="workspace-main"><h1>Demo capability fixture</h1><button onClick={() => setAllowed(true)}>Fixture allow</button><button onClick={() => setAllowed(false)}>Fixture revoke</button><DemoToolsGate clientId="synthetic" clientName="Synthetic Client" allowed={allowed === true} onAccepted={() => { throw new Error('No uploads permitted in this fixture'); }} onMoveAudio={() => false}/></main>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
