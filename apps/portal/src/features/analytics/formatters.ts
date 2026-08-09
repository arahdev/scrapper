export function formatNumber(value: number | string) {
  return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(Number(value) || 0);
}

export function formatShortDate(value: string) {
  return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short" }).format(new Date(value));
}

export function toSelectOption(value: string) {
  return { value, label: value };
}

