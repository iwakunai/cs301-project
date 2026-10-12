import React from 'react';
import { WealthSourceDeclaration } from '../../types';

const categories: WealthSourceDeclaration['category'][] = ['EMPLOYMENT_INCOME', 'INVESTMENT_PORTFOLIO', 'PROPERTY_SALE', 'BUSINESS_OWNERSHIP', 'INHERITANCE_GIFT', 'OTHER'];

export function WealthSourceEditor({ value, onChange }: { value: WealthSourceDeclaration[]; onChange: (rows: WealthSourceDeclaration[]) => void }) {
  const update = (category: WealthSourceDeclaration['category'], patch: Partial<WealthSourceDeclaration>) => onChange(value.map(row => row.category === category ? { ...row, ...patch } : row));
  return <fieldset className="space-y-4 border-t border-neutral-200 pt-4"><legend className="font-semibold">Declared wealth categories and evidence</legend>
    <p className="text-sm text-neutral-600">Select the client's actual declared sources. Each adds a supporting-document requirement. These are prototype rules, not statutory requirements. Compare gross sale price with gross price, not net proceeds. Employment amounts are annual gross income.</p>
    {categories.map(category => { const row = value.find(item => item.category === category); const label = category.replaceAll('_', ' ').toLowerCase(); return <div key={category} className="rounded-lg border border-neutral-200 p-3 space-y-3">
      <label className="flex items-center gap-2 capitalize"><input type="checkbox" checked={!!row} onChange={event => onChange(event.target.checked ? [...value, { category, currency: 'SGD' }] : value.filter(item => item.category !== category))} />{label}</label>
      {row && <div className="grid sm:grid-cols-2 gap-3">
        {category !== 'BUSINESS_OWNERSHIP' && category !== 'OTHER' && <><label className="text-sm">Declared amount<input aria-label={`Declared amount for ${label}`} inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?" value={row.declaredAmount || ''} onChange={event => update(category, { declaredAmount: event.target.value || undefined })} className="block w-full border border-neutral-300 rounded-lg p-2 mt-1" placeholder="e.g. 4000000.00" /></label><label className="text-sm">Currency<select value={row.currency || 'SGD'} onChange={event => update(category, { currency: event.target.value as WealthSourceDeclaration['currency'] })} className="block w-full border border-neutral-300 rounded-lg p-2 mt-1">{['SGD', 'USD', 'EUR', 'GBP', 'AUD'].map(unit => <option key={unit}>{unit}</option>)}</select></label></>}
        {(category === 'BUSINESS_OWNERSHIP' || category === 'PROPERTY_SALE') && <label className="text-sm">Declared owner / seller<input maxLength={100} value={row.ownerName || ''} onChange={event => update(category, { ownerName: event.target.value || undefined })} className="block w-full border border-neutral-300 rounded-lg p-2 mt-1" /></label>}
        {category === 'BUSINESS_OWNERSHIP' && <label className="text-sm">Ownership percent<input type="number" min="0" max="100" step="0.01" value={row.ownershipPercent || ''} onChange={event => update(category, { ownershipPercent: event.target.value || undefined })} className="block w-full border border-neutral-300 rounded-lg p-2 mt-1" /></label>}
        <label className="text-sm sm:col-span-2">Source explanation<input maxLength={1000} value={row.description || ''} onChange={event => update(category, { description: event.target.value })} className="block w-full border border-neutral-300 rounded-lg p-2 mt-1" /></label>
      </div>}
    </div>; })}
  </fieldset>;
}
