import type uPlot from "uplot";

/** A point of the curve with its likely range as multiples of its value. */
export type ForecastTailPoint = { x: number; amount: number; low: number; high: number };
type CurvePaths = { stroke?: unknown; fill?: unknown };

const RANGE_FILL = 0.1;
const RANGE_EDGE = 0.4;

/** Ends the solid curve and its fill at the last recorded point. */
export function endPathsAt(
  u: uPlot,
  paths: uPlot.Series.Paths | null,
  lastRecorded: number,
  ratio: number
): uPlot.Series.Paths | null {
  if (!paths) return null;
  const pad = 8 * ratio;
  const end = u.valToPos(lastRecorded, "x", true);
  const clip = new Path2D();
  clip.rect(0, u.bbox.top - pad, end, u.bbox.height + pad * 2);
  paths.clip = clip;
  return paths;
}

/** The area dissolves towards the end of the forecast, so today leaves no hard edge. */
function fadingArea(u: uPlot, area: Path2D, from: number): HTMLCanvasElement | null {
  const { left, width } = u.bbox;
  const layer = document.createElement("canvas");
  layer.width = u.ctx.canvas.width;
  layer.height = u.ctx.canvas.height;
  const ctx = layer.getContext("2d");
  const source = u.series[1].fill;
  const fill = typeof source === "function" ? source(u, 1) : source;
  if (!ctx || !fill) return null;
  ctx.fillStyle = fill;
  ctx.fill(area);
  const fade = ctx.createLinearGradient(from, 0, left + width, 0);
  fade.addColorStop(0, "rgba(0,0,0,1)");
  fade.addColorStop(1, "rgba(0,0,0,0)");
  ctx.globalCompositeOperation = "destination-in";
  ctx.fillStyle = fade;
  ctx.fillRect(0, 0, layer.width, layer.height);
  return layer;
}

/** The forecast over the curve that uPlot has built: likely range, dashed line, last point. */
export function drawForecastTail(
  u: uPlot,
  paths: CurvePaths | null,
  tail: ForecastTailPoint[],
  color: string,
  ratio: number
): void {
  if (!(paths?.stroke instanceof Path2D)) return;
  const { ctx, bbox } = u;
  const x = (point: ForecastTailPoint) => u.valToPos(point.x, "x", true);
  const y = (value: number) => u.valToPos(value, "y", true);
  const from = x(tail[0]);
  const edge = 4 * ratio;
  const low = new Path2D();
  const high = new Path2D();
  const range = new Path2D();
  tail.forEach((point, i) => {
    low[i ? "lineTo" : "moveTo"](x(point), y(point.amount * point.low));
    high[i ? "lineTo" : "moveTo"](x(point), y(point.amount * point.high));
    range[i ? "lineTo" : "moveTo"](x(point), y(point.amount * point.high));
  });
  for (const point of [...tail].reverse()) range.lineTo(x(point), y(point.amount * point.low));
  range.closePath();

  ctx.save();
  ctx.beginPath();
  ctx.rect(from, bbox.top - edge, bbox.left + bbox.width - from + edge, bbox.height + edge);
  ctx.clip();
  const area = paths.fill instanceof Path2D ? fadingArea(u, paths.fill, from) : null;
  if (area) ctx.drawImage(area, 0, 0);
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  ctx.lineJoin = "round";
  ctx.globalAlpha = RANGE_FILL;
  ctx.fill(range);
  ctx.globalAlpha = RANGE_EDGE;
  ctx.lineWidth = ratio;
  ctx.stroke(high);
  ctx.stroke(low);
  ctx.globalAlpha = 1;
  ctx.lineWidth = 2 * ratio;
  ctx.setLineDash([5 * ratio, 5 * ratio]);
  ctx.stroke(paths.stroke);
  ctx.restore();

  const last = tail[tail.length - 1];
  ctx.save();
  ctx.fillStyle = "#fff";
  ctx.strokeStyle = color;
  ctx.lineWidth = 2 * ratio;
  ctx.beginPath();
  ctx.arc(x(last), y(last.amount), 3 * ratio, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}
