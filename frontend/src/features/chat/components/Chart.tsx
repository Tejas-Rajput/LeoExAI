import { type KeyboardEvent, type PointerEvent, useState } from 'react';
import {
  type ChartData,
  exactNumber,
  parseChart,
  shortNumber,
  slicesOf,
  ticksFor,
  valuesOf,
} from '../chart';

const COLORS = Array.from({ length: 8 }, (_, i) => `var(--series-${i + 1})`);

function Bars({ chart }: { chart: ChartData }) {
  const values = valuesOf(chart);
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const range = high - low || 1;
  const zero = (-low / range) * 100;
  return (
    <div className="grid grid-cols-[minmax(3rem,max-content)_1fr] items-center gap-x-2 gap-y-2">
      {chart.labels.map((label, row) => (
        <div key={row} className="col-span-2 grid grid-cols-subgrid items-center">
          <span className="max-w-28 text-xs leading-tight">{label}</span>
          <div className="flex flex-col gap-0.5">
            {chart.series.map((series, i) => {
              const value = series.values[row] ?? null;
              const size = (Math.abs(value ?? 0) / range) * 100;
              return (
                <div
                  key={i}
                  className="group flex items-center gap-1.5"
                  title={`${label}, ${series.name}: ${exactNumber(value)}`}
                >
                  <div className="relative h-3.5 flex-1">
                    <div
                      className={`absolute inset-y-0 min-w-px group-hover:brightness-110 ${
                        (value ?? 0) < 0 ? 'rounded-l' : 'rounded-r'
                      }`}
                      style={{
                        left: `${(value ?? 0) < 0 ? zero - size : zero}%`,
                        width: `${size}%`,
                        background: COLORS[i],
                      }}
                    />
                    <div
                      className="absolute -inset-y-1 w-px bg-line"
                      style={{ left: `${zero}%` }}
                    />
                  </div>
                  <span className="w-12 text-xs text-faint tabular-nums">
                    {value === null ? '–' : shortNumber(value)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 1 });

function Pie({ chart }: { chart: ChartData }) {
  const slices = slicesOf(chart);
  const edge = (share: number) => {
    const angle = share * 2 * Math.PI;
    return `${50 + 48 * Math.sin(angle)} ${50 - 48 * Math.cos(angle)}`;
  };
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
      <svg
        viewBox="0 0 100 100"
        className="mx-auto w-36 shrink-0"
        role="img"
        aria-label={`Pie chart: ${chart.title}. The numbers are listed beside it.`}
      >
        {slices.map(({ label, value, share }, i) => {
          const start = slices.slice(0, i).reduce((sum, slice) => sum + slice.share, 0);
          const arc = `A48 48 0 ${share > 0.5 ? 1 : 0} 1 ${edge(start + share)}`;
          return (
            <g
              key={i}
              fill={COLORS[i]}
              stroke="var(--paper)"
              strokeLinejoin="round"
              className="hover:brightness-110"
            >
              <title>{`${label}: ${exactNumber(value)} (${percent.format(share)})`}</title>
              {slices.length === 1 ? (
                <circle cx={50} cy={50} r={48} />
              ) : (
                <path d={`M50 50L${edge(start)}${arc}Z`} />
              )}
            </g>
          );
        })}
      </svg>
      <div className="min-w-40 flex-1 space-y-1.5 text-xs">
        {slices.map(({ label, value, share }, i) => (
          <div key={i} className="flex items-baseline gap-1.5">
            <span className="size-2.5 shrink-0 rounded-xs" style={{ background: COLORS[i] }} />
            <span className="min-w-0 flex-1 leading-tight">{label}</span>
            <strong className="tabular-nums">{percent.format(share)}</strong>
            <span className="w-10 text-right text-faint tabular-nums">{shortNumber(value)}</span>
          </div>
        ))}
        <p className="pt-1 text-faint">Percentages are of the total shown here.</p>
      </div>
    </div>
  );
}

const WIDTH = 340;
const HEIGHT = 170;
const TOP = 10;
const BOTTOM = 146;
const LEFT = 42;
const RIGHT = 326;

function Lines({ chart }: { chart: ChartData }) {
  const [at, setAt] = useState<number | null>(null);
  const last = chart.labels.length - 1;
  const ticks = ticksFor(valuesOf(chart));
  const [floor, ceiling] = [ticks[0]!, ticks.at(-1)!];
  const x = (index: number) => LEFT + (index / Math.max(last, 1)) * (RIGHT - LEFT);
  const y = (value: number) => BOTTOM - ((value - floor) / (ceiling - floor)) * (BOTTOM - TOP);

  const point = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const place = ((event.clientX - box.left) / box.width) * WIDTH;
    const index = Math.round(((place - LEFT) / (RIGHT - LEFT)) * last);
    setAt(Math.min(last, Math.max(0, index)));
  };
  const step = (event: KeyboardEvent) => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    setAt((now) => Math.min(last, Math.max(0, (now ?? last) + move)));
  };

  const longest = Math.max(...chart.labels.map((label) => label.length));
  const every = Math.ceil(chart.labels.length / Math.max(2, Math.floor(280 / (longest * 6 + 10))));
  const shown = chart.labels
    .map((label, index) => ({ label, index }))
    .filter(({ index }) => index % every === 0 && (index === last || last - index >= every / 2));

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        className="w-full touch-pan-y outline-accent"
        role="img"
        aria-label={`Line chart: ${chart.title}. The numbers are in the table below.`}
        tabIndex={0}
        onPointerMove={point}
        onPointerLeave={() => setAt(null)}
        onFocus={() => setAt((now) => now ?? last)}
        onBlur={() => setAt(null)}
        onKeyDown={step}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line x1={LEFT} x2={RIGHT} y1={y(tick)} y2={y(tick)} stroke="var(--line)" />
            <text
              x={LEFT - 6}
              y={y(tick) + 3.5}
              textAnchor="end"
              className="fill-faint text-[10px]"
            >
              {shortNumber(tick)}
            </text>
          </g>
        ))}
        {shown.map(({ label, index }) => (
          <text
            key={index}
            x={x(index)}
            y={HEIGHT - 8}
            textAnchor={index === 0 ? 'start' : index === last ? 'end' : 'middle'}
            className="fill-faint text-[10px]"
          >
            {label.length > 20 ? `${label.slice(0, 19)}…` : label}
          </text>
        ))}
        {at !== null && <line x1={x(at)} x2={x(at)} y1={TOP} y2={BOTTOM} stroke="var(--faint)" />}
        {chart.series.map((series, i) => {
          let drawing = false;
          const path = series.values
            .map((value, index) => {
              if (value === null) {
                drawing = false;
                return '';
              }
              const command = `${drawing ? 'L' : 'M'}${x(index)} ${y(value)}`;
              drawing = true;
              return command;
            })
            .join('');
          return (
            <g key={i}>
              <path
                d={path}
                fill="none"
                stroke={COLORS[i]}
                strokeWidth={2}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              {series.values.map((value, index) => {
                const alone = [index - 1, index + 1].every((next) => series.values[next] == null);
                return value !== null && (last < 13 || index === at || alone) ? (
                  <circle
                    key={index}
                    cx={x(index)}
                    cy={y(value)}
                    r={index === at ? 5 : 4}
                    fill={COLORS[i]}
                    stroke="var(--paper)"
                    strokeWidth={2}
                  />
                ) : null;
              })}
            </g>
          );
        })}
      </svg>
      {at !== null && (
        <div
          className="pointer-events-none absolute top-0 rounded-md border border-line bg-paper px-2 py-1
            text-xs shadow-md"
          style={
            at > last / 2
              ? { right: `${100 - (x(at) / WIDTH) * 100 + 3}%` }
              : { left: `${(x(at) / WIDTH) * 100 + 3}%` }
          }
        >
          <p className="text-faint">{chart.labels[at]}</p>
          {chart.series.map((series, i) => (
            <p key={i} className="flex items-center gap-1.5">
              <span className="h-0.5 w-3" style={{ background: COLORS[i] }} />
              <strong className="tabular-nums">{exactNumber(series.values[at] ?? null)}</strong>
              {chart.series.length > 1 && <span className="text-faint">{series.name}</span>}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

export function Chart({ text }: { text: string }) {
  const chart = parseChart(text);
  if (!chart) return null;
  return (
    <figure className="max-w-xl rounded-md border border-line p-3">
      <figcaption className="mb-3 font-semibold">
        {chart.title}
        {chart.unit && <span className="font-normal text-faint"> ({chart.unit})</span>}
      </figcaption>
      {chart.series.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
          {chart.series.map((series, i) => (
            <span key={i} className="flex items-center gap-1.5">
              <span
                className={chart.type === 'bar' ? 'size-2.5 rounded-xs' : 'h-0.5 w-3.5'}
                style={{ background: COLORS[i] }}
              />
              {series.name}
            </span>
          ))}
        </div>
      )}
      {chart.type === 'bar' && <Bars chart={chart} />}
      {chart.type === 'line' && <Lines chart={chart} />}
      {chart.type === 'pie' && <Pie chart={chart} />}
      <details className="mt-3 text-xs">
        <summary className="cursor-pointer text-faint">Show the numbers</summary>
        <table className="mt-2">
          <thead>
            <tr>
              <td />
              {chart.series.map((series, i) => (
                <th key={i} scope="col">
                  {series.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {chart.labels.map((label, row) => (
              <tr key={row}>
                <th scope="row" className="font-normal">
                  {label}
                </th>
                {chart.series.map((series, i) => (
                  <td key={i} className="tabular-nums">
                    {exactNumber(series.values[row] ?? null)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
