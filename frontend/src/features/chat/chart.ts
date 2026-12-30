export interface ChartData {
  type: 'bar' | 'line' | 'pie';
  title: string;
  unit: string;
  labels: string[];
  series: { name: string; values: (number | null)[] }[];
}

/** The backend has checked the chart already. This only guards against an older or cut answer. */
export function parseChart(text: string): ChartData | null {
  try {
    const chart = JSON.parse(text) as ChartData;
    const usable =
      ['bar', 'line', 'pie'].includes(chart.type) &&
      chart.labels.length > 0 &&
      chart.series.length > 0 &&
      chart.series.every((series) => series.values.length === chart.labels.length);
    return usable ? chart : null;
  } catch {
    return null;
  }
}

const short = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });
const full = new Intl.NumberFormat('en', { maximumFractionDigits: 20 });

export const exactNumber = (value: number | null) => (value === null ? '–' : full.format(value));
export const shortNumber = (value: number) =>
  Math.abs(value) < 10_000 ? full.format(value) : short.format(value);

export function valuesOf(chart: ChartData): number[] {
  return chart.series.flatMap((series) => series.values).filter((value) => value !== null);
}

/** Round values for the lines behind a chart, about four of them, that enclose every value. */
export function ticksFor(values: number[]): number[] {
  const low = Math.min(...values);
  const high = Math.max(...values);
  const range = high - low || Math.abs(high) || 1;
  const power = 10 ** Math.floor(Math.log10(range / 3));
  const step = power * ([1, 2, 5, 10].find((size) => size * power >= range / 3) ?? 10);
  // A line chart starts at zero unless that would flatten the changes.
  const from = low >= 0 && low < range ? 0 : Math.floor(low / step) * step;
  const count = Math.ceil((high - from) / step - 1e-9);
  return Array.from({ length: Math.max(count, 1) + 1 }, (_, i) =>
    Number((from + i * step).toPrecision(12)),
  );
}

const MAX_SLICES = 8;

/** The parts of a pie, largest first. The smallest ones are joined when there are too many. */
export function slicesOf(chart: ChartData): { label: string; value: number; share: number }[] {
  const parts = chart.labels
    .map((label, index) => ({ label, value: chart.series[0]!.values[index] ?? 0 }))
    .filter((part) => part.value > 0)
    .sort((a, b) => b.value - a.value);
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  if (parts.length > MAX_SLICES) {
    const rest = parts.splice(MAX_SLICES - 1);
    const value = rest.reduce((sum, part) => sum + part.value, 0);
    parts.push({ label: `Other (${rest.length})`, value });
  }
  return parts.map((part) => ({ ...part, share: part.value / total }));
}
