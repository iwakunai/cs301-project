import React from 'react';
import { WealthSourceDeclaration } from '../../types';
import { BriefcaseBusiness, Building2, House, Gift, Landmark, Shapes } from 'lucide-react';

const sources: Array<{ category: WealthSourceDeclaration['category']; label: string; hint: string; icon: typeof BriefcaseBusiness }> = [
  { category: 'EMPLOYMENT_INCOME', label: 'Employment income', hint: 'Annual gross income · payslip or employer letter', icon: BriefcaseBusiness },
  { category: 'INVESTMENT_PORTFOLIO', label: 'Investment portfolio', hint: 'Portfolio value · brokerage statement', icon: Landmark },
  { category: 'PROPERTY_SALE', label: 'Property sale', hint: 'Gross sale price · sale document', icon: House },
  { category: 'BUSINESS_OWNERSHIP', label: 'Business ownership', hint: 'Ownership and company financial evidence', icon: Building2 },
  { category: 'INHERITANCE_GIFT', label: 'Inheritance or gift', hint: 'Declared amount · inheritance or gift document', icon: Gift },
  { category: 'OTHER', label: 'Other source', hint: 'Explain the source and supporting evidence', icon: Shapes },
];

export function WealthSourceEditor({ value, onChange }: { value: WealthSourceDeclaration[]; onChange: (rows: WealthSourceDeclaration[]) => void }) {
  const update = (category: WealthSourceDeclaration['category'], patch: Partial<WealthSourceDeclaration>) => onChange(value.map(row => row.category === category ? { ...row, ...patch } : row));
  return <fieldset className="review-wealth-sources">
    <legend className="text-sm font-semibold">Declared wealth categories</legend>
    <p className="review-help mb-3">Select the client's actual declared sources. Each adds supporting evidence to the prototype checklist; these are not statutory requirements.</p>
    <div className="space-y-2">{sources.map(({ category, label, hint, icon: Icon }) => {
      const row = value.find(item => item.category === category);
      return <div key={category} className={`review-wealth-option ${row ? 'is-selected' : ''}`}>
        <label className="review-wealth-choice"><input type="checkbox" checked={!!row} onChange={event => onChange(event.target.checked ? [...value, { category, currency: 'SGD' }] : value.filter(item => item.category !== category))} /><Icon className="w-4 h-4 shrink-0" /><span><strong>{label}</strong><small>{hint}</small></span></label>
        {row && <div className="grid sm:grid-cols-2 gap-3 mt-4 pt-4 border-t border-neutral-200">
          {category !== 'BUSINESS_OWNERSHIP' && category !== 'OTHER' && <><label className="review-label">{category === 'EMPLOYMENT_INCOME' ? 'Annual gross income' : category === 'PROPERTY_SALE' ? 'Gross sale price' : 'Declared amount'}<input aria-label={`Declared amount for ${label.toLowerCase()}`} inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?" value={row.declaredAmount || ''} onChange={event => update(category, { declaredAmount: event.target.value || undefined })} placeholder="0.00" /></label><label className="review-label">Currency<select value={row.currency || 'SGD'} onChange={event => update(category, { currency: event.target.value as WealthSourceDeclaration['currency'] })}>{['SGD', 'USD', 'EUR', 'GBP', 'AUD'].map(unit => <option key={unit}>{unit}</option>)}</select></label></>}
          {(category === 'BUSINESS_OWNERSHIP' || category === 'PROPERTY_SALE') && <label className="review-label">Declared owner / seller<input maxLength={100} value={row.ownerName || ''} onChange={event => update(category, { ownerName: event.target.value || undefined })} /></label>}
          {category === 'BUSINESS_OWNERSHIP' && <label className="review-label">Ownership percentage<input type="number" min="0" max="100" step="0.01" value={row.ownershipPercent || ''} onChange={event => update(category, { ownershipPercent: event.target.value || undefined })} /></label>}
          <label className="review-label sm:col-span-2">Source explanation<input maxLength={1000} value={row.description || ''} onChange={event => update(category, { description: event.target.value })} /></label>
          {category === 'PROPERTY_SALE' && <p className="review-help sm:col-span-2">Compare gross sale price with gross price. Net proceeds are a separate fact.</p>}
        </div>}
      </div>;
    })}</div>
  </fieldset>;
}
