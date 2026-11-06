// Business days are Singapore days, whatever the browser's or server's clock zone.
export function singaporeDay(value: string | Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Singapore', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(value));
}

export function singaporeDayPlus(days: number): string {
  const [year, month, day] = singaporeDay().split('-').map(Number);
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10);
}
