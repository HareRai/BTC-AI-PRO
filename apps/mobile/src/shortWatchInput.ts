export const shortWatchDurations = [30, 60, 120] as const;

export function normalizeWatchPrice(value: string): string | null {
  const raw = value.trim();
  if (!/^\d{1,12}(\.\d{1,12})?$/.test(raw) || Number(raw) <= 0)
    return null;
  return raw;
}
