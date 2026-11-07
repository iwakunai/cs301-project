import { useEffect, useState } from 'react';

export type EmailIntakeAvailability = { enabled: boolean; address?: string };

export function EmailIntakeInfo({ availability }: { availability?: EmailIntakeAvailability }) {
  const [notice, setNotice] = useState('');
  const address = availability?.enabled === true ? availability.address : undefined;
  useEffect(() => { setNotice(''); }, [address]);
  async function copyAddress() {
    if (!address) return;
    try { await navigator.clipboard.writeText(address); setNotice('Email address copied.'); }
    catch { setNotice('Copy is unavailable. Select and copy the email address shown above.'); }
  }
  return <section className="capture-context" aria-label="Receive client email">
    <h3 className="font-semibold">Receive client email</h3>
    {address ? <>
      <div className="flex flex-wrap items-center gap-3 mt-2"><span className="select-text break-all">{address}</span><button type="button" className="task-button task-button-secondary" onClick={copyAddress}>Copy email address</button></div>
      <p className="capture-helper mt-2">Ask the client to send from the email address registered on their profile. Received messages appear after processing. Refresh interactions to check.</p>
      <p className="capture-helper mt-1">Emails remain unapproved. Prepare an AI draft or write a summary, then review and approve it.</p>
      <p role="status" className="capture-helper mt-1">{notice}</p>
    </> : <p className="capture-helper mt-1">Email receiving is not enabled. You can record a staff-entered email note.</p>}
  </section>;
}
