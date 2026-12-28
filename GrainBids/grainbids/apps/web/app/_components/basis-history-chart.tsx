"use client";

import { useMemo, useState } from "react";
import type { ChartSeries } from "./basis-history";

type ActivePoint = {
  seriesName: string;
  color: string;
  label: string;
  x: number;
  y: number;
};

function formatAxisValue(value: number, kind: "money" | "basis"): string {
  const sign = value < 0 ? "−" : kind === "basis" && value > 0 ? "+" : "";
  return `${sign}$${Math.abs(value).toFixed(2)}`;
}

function formatX(value: number, kind: "date" | "week"): string {
  if (kind === "week") return `Wk ${Math.round(value)}`;
  return new Date(value).toLocaleDateString("en-CA", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

/**
 * Interactive SVG line chart for basis/history. Series can be toggled
 * in the legend; hovering or touching finds the nearest real point.
 * Missing observations stay missing: the line breaks across gaps
 * longer than `gapThreshold` instead of interpolating through them.
 */
export default function BasisHistoryChart({
  series,
  ariaLabel,
  yLabel,
  valueKind,
  xKind = "date",
  zeroLine = false,
  gapThreshold,
}: {
  series: ChartSeries[];
  ariaLabel: string;
  yLabel: string;
  valueKind: "money" | "basis";
  xKind?: "date" | "week";
  zeroLine?: boolean;
  gapThreshold?: number;
}) {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [active, setActive] = useState<ActivePoint | null>(null);

  const visible = useMemo(
    () => series.filter((item) => !hidden.has(item.name) && item.points.length > 0),
    [series, hidden],
  );

  const width = 760;
  const height = 320;
  const padLeft = 58;
  const padRight = 18;
  const padTop = 18;
  const padBottom = 38;
  const plotWidth = width - padLeft - padRight;
  const plotHeight = height - padTop - padBottom;

  const allPoints = visible.flatMap((item) => item.points);
  if (series.length === 0 || series.every((item) => item.points.length === 0)) {
    return null;
  }

  const xValues = allPoints.map((point) => point.x);
  const yValues = allPoints.map((point) => point.y);
  let xMin = xValues.length ? Math.min(...xValues) : 0;
  let xMax = xValues.length ? Math.max(...xValues) : 1;
  if (xMin === xMax) {
    const pad = xKind === "week" ? 1 : 24 * 60 * 60 * 1000;
    xMin -= pad;
    xMax += pad;
  }
  let yMin = yValues.length ? Math.min(...yValues) : 0;
  let yMax = yValues.length ? Math.max(...yValues) : 1;
  if (zeroLine) {
    yMin = Math.min(yMin, 0);
    yMax = Math.max(yMax, 0);
  }
  if (yMin === yMax) {
    yMin -= 0.5;
    yMax += 0.5;
  } else {
    const pad = (yMax - yMin) * 0.12;
    yMin -= pad;
    yMax += pad;
  }

  const xScale = (x: number) => padLeft + ((x - xMin) / (xMax - xMin)) * plotWidth;
  const yScale = (y: number) => padTop + (1 - (y - yMin) / (yMax - yMin)) * plotHeight;
  const yTicks = [0, 1, 2, 3].map((index) => yMin + ((yMax - yMin) * index) / 3);
  const xTicks = [0, 1, 2, 3, 4].map((index) => xMin + ((xMax - xMin) * index) / 4);
  const threshold = gapThreshold ?? (xKind === "week" ? 1.5 : 8 * 24 * 60 * 60 * 1000);

  function segments(item: ChartSeries): { x: number; y: number; label: string }[][] {
    const groups: { x: number; y: number; label: string }[][] = [];
    for (const point of item.points) {
      const current = groups[groups.length - 1];
      if (!current || point.x - current[current.length - 1].x > threshold) {
        groups.push([point]);
      } else {
        current.push(point);
      }
    }
    return groups;
  }

  function nearest(event: React.PointerEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const px = ((event.clientX - rect.left) / rect.width) * width;
    const py = ((event.clientY - rect.top) / rect.height) * height;
    let best: ActivePoint | null = null;
    let bestDistance = Number.POSITIVE_INFINITY;
    for (const item of visible) {
      for (const point of item.points) {
        const dx = xScale(point.x) - px;
        const dy = yScale(point.y) - py;
        const distance = dx * dx + dy * dy;
        if (distance < bestDistance) {
          bestDistance = distance;
          best = {
            seriesName: item.name,
            color: item.color,
            label: point.label,
            x: point.x,
            y: point.y,
          };
        }
      }
    }
    setActive(best);
  }

  function toggle(name: string) {
    setHidden((previous) => {
      const next = new Set(previous);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
    setActive(null);
  }

  return (
    <div>
      <div className="flex min-h-[2.75rem] flex-wrap items-center gap-x-3 gap-y-1 text-sm" aria-live="polite">
        {active ? (
          <>
            <span
              aria-hidden
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: active.color }}
            />
            <strong className="text-field-900">{active.seriesName}</strong>
            <span className="text-field-900/65">{active.label}</span>
          </>
        ) : (
          <span className="text-field-900/50">Hover or touch the chart for the nearest real quote.</span>
        )}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full touch-pan-y"
        role="img"
        aria-label={ariaLabel}
        onPointerMove={nearest}
        onPointerDown={nearest}
        onPointerLeave={() => setActive(null)}
      >
        <text x={padLeft} y={12} fontSize="11" fill="#1235248c">
          {yLabel}
        </text>
        {yTicks.map((value) => (
          <g key={value}>
            <line
              x1={padLeft}
              x2={width - padRight}
              y1={yScale(value)}
              y2={yScale(value)}
              stroke="#12352414"
              strokeWidth="1"
            />
            <text
              x={padLeft - 7}
              y={yScale(value) + 4}
              textAnchor="end"
              fontSize="11"
              fill="#1235248c"
            >
              {formatAxisValue(value, valueKind)}
            </text>
          </g>
        ))}
        {zeroLine && yMin < 0 && yMax > 0 ? (
          <line
            x1={padLeft}
            x2={width - padRight}
            y1={yScale(0)}
            y2={yScale(0)}
            stroke="#12352466"
            strokeWidth="1.5"
            strokeDasharray="5 4"
          />
        ) : null}
        {xTicks.map((value, index) => (
          <text
            key={`${value}-${index}`}
            x={xScale(value)}
            y={height - 10}
            textAnchor={index === 0 ? "start" : index === 4 ? "end" : "middle"}
            fontSize="11"
            fill="#1235248c"
          >
            {formatX(value, xKind)}
          </text>
        ))}
        {visible.map((item) => (
          <g key={item.name}>
            {segments(item).map((segment, index) =>
              segment.length > 1 ? (
                <polyline
                  key={`${item.name}-${index}`}
                  points={segment
                    .map((point) => `${xScale(point.x).toFixed(1)},${yScale(point.y).toFixed(1)}`)
                    .join(" ")}
                  fill="none"
                  stroke={item.color}
                  strokeWidth="2.5"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              ) : null,
            )}
            {item.points.map((point) => (
              <circle
                key={`${item.name}-${point.x}-${point.y}`}
                cx={xScale(point.x)}
                cy={yScale(point.y)}
                r="3.2"
                fill={item.color}
                stroke="white"
                strokeWidth="1"
              >
                <title>{`${item.name}: ${point.label}`}</title>
              </circle>
            ))}
          </g>
        ))}
        {active ? (
          <g pointerEvents="none">
            <line
              x1={xScale(active.x)}
              x2={xScale(active.x)}
              y1={padTop}
              y2={height - padBottom}
              stroke="#12352455"
              strokeDasharray="4 4"
            />
            <circle
              cx={xScale(active.x)}
              cy={yScale(active.y)}
              r="6"
              fill="none"
              stroke={active.color}
              strokeWidth="2.5"
            />
          </g>
        ) : null}
        {visible.length === 0 ? (
          <text x={width / 2} y={height / 2} textAnchor="middle" fontSize="14" fill="#1235248c">
            All series are hidden — tap a legend item to show one.
          </text>
        ) : null}
      </svg>

      <ul className="mt-2 flex flex-wrap gap-2" aria-label="Chart series">
        {series.map((item) => {
          const off = hidden.has(item.name);
          return (
            <li key={item.name}>
              <button
                type="button"
                onClick={() => toggle(item.name)}
                aria-pressed={!off}
                className={`inline-flex min-h-[2.25rem] items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  off
                    ? "border-field-900/10 bg-cream text-field-900/35"
                    : "border-field-900/15 bg-cream text-field-900 hover:border-field-700"
                }`}
              >
                <span
                  aria-hidden
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: off ? "#12352426" : item.color }}
                />
                {item.name}
                <span className="font-normal text-field-900/45">{item.points.length} pts</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
