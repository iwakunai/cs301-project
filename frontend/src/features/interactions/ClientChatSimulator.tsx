import React from 'react';
import { ChannelIntake } from './ChannelIntake';
import { SelectedFile } from '../../components/files/fileRules';
export function ClientChatSimulator(props: {
  clientId: string; clientName: string; open: boolean; onClose: () => void;
  onAccepted: (sourceId: string) => void; onMoveAudio: (item: SelectedFile) => boolean;
}) { return <ChannelIntake {...props} chat />; }
