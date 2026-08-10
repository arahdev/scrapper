export function formatNumber(value: number | string) {
  return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(Number(value) || 0);
}

export function formatPercent(value: number | string) {
  return `${formatNumber(value)}%`;
}

export function formatShortDate(value: string) {
  return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short" }).format(new Date(value));
}

export function formatLabel(value: string) {
  const cleaned = (value || "").trim();
  if (!cleaned) {
    return "Tidak diketahui";
  }
  if (cleaned.toLowerCase() === "tidak diketahui") {
    return "Tidak diketahui";
  }
  return cleaned
    .replace(/[_-]+/g, " ")
    .toLowerCase()
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function toSelectOption(value: string) {
  return { value, label: formatLabel(value) };
}
