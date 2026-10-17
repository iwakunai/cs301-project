import { forwardRef, useState } from 'react';

/** One native input preserves paste, autofill, leading zeroes and normal keyboard editing. */
export const CodeInput = forwardRef<HTMLInputElement, { id: string; value: string; onChange: (value: string) => void; disabled?: boolean; invalid?: boolean; describedBy?: string }>(function CodeInput({ id, value, onChange, disabled, invalid, describedBy }, ref) {
  const [caret, setCaret] = useState(0);
  return <div className="auth-code-control">
    <div className="auth-code-slots" aria-hidden="true">{Array.from({ length: 6 }, (_, index) => <span key={index} className={caret === index ? 'auth-code-slot-active' : ''}>{value[index] || ''}</span>)}</div>
    <input ref={ref} id={id} type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required maxLength={12} value={value} disabled={disabled} aria-invalid={invalid || undefined} aria-describedby={describedBy}
      onSelect={event => setCaret(Math.min(event.currentTarget.selectionStart || 0, 5))}
      onChange={event => { onChange(event.target.value.replace(/\s/g, '').replace(/[^0-9]/g, '').slice(0, 6)); }} />
  </div>;
});
