import { useEffect, useRef, useState } from 'react';
import QRCode from 'qrcode';

/** Render in the browser only: enrollment material is never sent to a QR service. */
export function AuthenticatorSetup({ secret, otpauthUri, id }: { secret: string; otpauthUri: string; id: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    if (canvas.current) QRCode.toCanvas(canvas.current, otpauthUri, { width: 216, margin: 4, errorCorrectionLevel: 'M' }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [otpauthUri]);
  const details = new URL(otpauthUri);
  return <div className="auth-setup-key"><p>Scan this QR code with your authenticator app, or add a time-based account using the setup key below.</p>
    {failed ? <p role="status">The QR code could not be drawn. Use the manual setup key.</p> : <canvas ref={canvas} className="auth-setup-qr" role="img" aria-label="Authenticator setup QR code" />}
    <label htmlFor={id}>Manual setup key</label><input id={id} readOnly value={secret} autoComplete="off" spellCheck={false} />
    <p>Issuer: {details.searchParams.get('issuer') || 'Scrooge Bank'}. Account: {decodeURIComponent(details.pathname.slice(1))}. Keep this key and QR code private.</p>
  </div>;
}
