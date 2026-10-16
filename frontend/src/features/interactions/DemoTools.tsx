import { useState } from 'react';
import { ChevronRight, Mail, MessageSquare } from 'lucide-react';
import { ChannelIntake } from './ChannelIntake';
import { ClientChatSimulator } from './ClientChatSimulator';
import type { DemoToolsProps } from './DemoToolsGate';

export default function DemoTools({ clientId, clientName, onAccepted, onMoveAudio }: DemoToolsProps) {
  const [chatOpen, setChatOpen] = useState(false);
  const [channelOpen, setChannelOpen] = useState(false);
  return <>
    <details className="interaction-capture-panel"><summary><span><strong>Demo tools</strong><small>Simulate synthetic messages and attachments</small></span><ChevronRight size={18} aria-hidden="true"/></summary><div className="interaction-capture-grid"><button aria-label="Open client chat simulator" onClick={() => setChatOpen(true)}><MessageSquare size={21}/><span><strong>Client chat simulator</strong><small>Synthetic messages and voice notes</small></span></button><button aria-label="Simulate inbound message" onClick={() => setChannelOpen(true)}><Mail size={21}/><span><strong>Inbound message</strong><small>Synthetic email or message</small></span></button></div></details>
    <ClientChatSimulator clientId={clientId} clientName={clientName} open={chatOpen} onClose={() => setChatOpen(false)} onAccepted={onAccepted} onMoveAudio={onMoveAudio}/>
    <ChannelIntake clientId={clientId} clientName={clientName} open={channelOpen} onClose={() => setChannelOpen(false)} onAccepted={onAccepted} onMoveAudio={onMoveAudio}/>
  </>;
}
