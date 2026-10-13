import React from 'react';
import { createRoot } from 'react-dom/client';
import { MotionProvider, MotionToggle, Mascot, AssetAttribution } from '../../src/brand/Brand';
import '../../src/design-system.css';

// Development-only component fixture; absent from Vite's production entry graph.
createRoot(document.getElementById('root')!).render(<MotionProvider><main>
  <MotionToggle /><AssetAttribution />
  <div id="animated"><Mascot name="money" animate /></div>
  <div className="brand-icon" id="fallback"><Mascot name="icon" className="brand-icon" /></div>
  <div style={{height:2000}} /><div id="offscreen"><Mascot name="money" animate /></div>
</main></MotionProvider>);
