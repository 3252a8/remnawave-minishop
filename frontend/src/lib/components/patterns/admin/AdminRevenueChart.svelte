<script lang="ts">
  import { tick } from "svelte";
  import uPlot from "uplot";
  import "uplot/dist/uPlot.min.css";
  import Plate from "$components/ui/plate.svelte";
  import {
    CHART_MORPH_DURATION_MS,
    CHART_REVEAL_DURATION_MS,
    morphChartData,
    rescaleChartData,
    revealBarChartData,
    type ChartAlignedData,
  } from "$lib/admin/chartMotion.js";
  import { dataAlignedTimeSplits } from "$lib/admin/chartAxisSplits.js";
  import { drawForecastTail, endPathsAt } from "$lib/admin/chartForecast.js";
  import { revenueChartGradientFallbacks } from "$lib/admin/revenueChartColors.js";
  import type { RevenueGranularity, RevenuePoint } from "$lib/admin/revenueSeriesAgg.js";

  type TooltipGeometry = {
    left: number;
    arrowLeft: number;
    visible: boolean;
  };
  type ChartMotion = "idle" | "reveal" | "morph";
  type RevealCurtain = {
    left: number;
    top: number;
    width: number;
    height: number;
    progress: number;
    visible: boolean;
  };
  /**
   * uPlot keeps the `Path2D` it rendered on the series as `_paths`. It is an
   * internal field, but it is the only way to highlight *exactly* the drawn
   * curve: re-deriving the monotone spline by hand drifts away from it around
   * local minima, which is what a hand-built quadratic used to do here.
   */
  type SeriesPathBundle = { stroke?: Path2D | null; fill?: Path2D | null };
  /** Points with a range are a forecast and follow the recorded ones. */
  type ChartPoint = RevenuePoint & { low?: number; high?: number };
  type Props = {
    /** `{ date: ISO date string, amount: number }[]` */
    series?: ChartPoint[];
    forecastLabel?: string;
    rangeLabel?: string;
    /** Total plot height in CSS px (axes + canvas). */
    plotHeight?: number;
    fmtMoney?: (value: number, currency: string) => string;
    currency?: string;
    locale?: string;
    granularity?: RevenueGranularity;
    /** Readout: column header for the time (x) series */
    legendTimeLabel?: string;
    /** Readout: column header for the value (y) series */
    legendValueLabel?: string;
    /** When provided, amount is net and fees are added back for the gross readout. */
    legendGrossLabel?: string;
    legendFeeLabel?: string;
    /** Readout: column header for the change against the previous point */
    legendDeltaLabel?: string;
    /** Readout: an extra line under the value; hidden while `fmtDetail` returns nothing. */
    legendDetailLabel?: string;
    fmtDetail?: (point: RevenuePoint) => string;
    /** Whole units such as users: no fractional axis steps, and zeros still get an axis. */
    integer?: boolean;
    /** Line/area for revenue, bars for payout-like series. */
    variant?: "area" | "bar";
  };

  let {
    series = [],
    forecastLabel = "Forecast",
    rangeLabel = "Likely range",
    plotHeight = 204,
    fmtMoney = (v, _currency) => String(v),
    currency = "RUB",
    locale = "en",
    granularity = "day",
    legendTimeLabel = "Time",
    legendValueLabel = "Value",
    legendGrossLabel,
    legendFeeLabel,
    legendDeltaLabel = "Change",
    legendDetailLabel,
    fmtDetail,
    integer = false,
    variant = "area",
  }: Props = $props();

  let hostEl = $state<HTMLDivElement | undefined>();
  let tooltipEl = $state<HTMLDivElement | null>(null);
  let highlightCanvas = $state<HTMLCanvasElement | undefined>();
  let plot: uPlot | undefined;
  let resizeObserver: ResizeObserver | undefined;
  let syncTimer = 0;
  let motionRaf = 0;
  let motionToken = 0;
  let currentData: ChartAlignedData | null = null;
  let currentDataSignature = "";
  let initialMotionPlayed = false;
  let motion = $state<ChartMotion>("idle");
  let revealCurtain = $state<RevealCurtain>({
    left: 0,
    top: 0,
    width: 0,
    height: 0,
    progress: 1,
    visible: false,
  });
  /** Rebuild plot when legend copy changes (language), since series labels are init-only */
  let builtLegendSig = "";

  /** Hovered point, or the last point when the cursor is away from the plot. */
  let hoverIndex = $state(-1);
  /** Floating readout geometry, clamped to the chart's left and right edges. */
  let tooltip = $state<TooltipGeometry>({ left: 8, arrowLeft: 24, visible: false });
  /** Overlay canvas box in CSS px, matching uPlot's own canvas. */
  let overlaySize = $state({ width: 0, height: 0 });

  /**
   * The highlight travels in *index space*: a fractional index is eased toward
   * the hovered one and every frame re-clips uPlot's path around it, so the
   * bright chunk crawls along the curve instead of jumping between periods.
   */
  let renderedIndex = -1;
  let targetIndex = -1;
  let highlightRaf = 0;
  let highlightVisible = $state(false);

  const points = $derived(series.filter((point) => point && point.date));
  const activeIndex = $derived(
    hoverIndex >= 0 && hoverIndex < points.length ? hoverIndex : points.length - 1
  );
  const activePoint = $derived(points[activeIndex] || null);
  const firstForecast = $derived(points.findIndex((point) => point.low != null));
  const lastRecorded = $derived((firstForecast < 0 ? points.length : firstForecast) - 1);
  const hasForecast = $derived(lastRecorded >= 0 && lastRecorded < points.length - 1);
  const activeForecast = $derived(activePoint?.low != null);
  const activeDetail = $derived.by(() => {
    if (!activePoint) return "";
    if (activePoint.low == null) return fmtDetail?.(activePoint) || "";
    const high = activePoint.high ?? activePoint.amount;
    return `${fmtMoney(activePoint.low, currency)}–${fmtMoney(high, currency)}`;
  });
  // A forecast day shows its change from the last recorded one.
  const previousPoint = $derived(
    activeForecast ? points[lastRecorded] : activeIndex > 0 ? points[activeIndex - 1] || null : null
  );
  const activeDelta = $derived(
    activePoint && previousPoint ? Number(activePoint.amount) - Number(previousPoint.amount) : null
  );

  function readCssColor(name: string, fallback: string): string {
    if (typeof document === "undefined") return fallback;
    const scope = hostEl || document.documentElement;
    const raw = getComputedStyle(scope).getPropertyValue(name).trim();
    return raw || fallback;
  }

  function parseDayUnix(iso: string): number {
    const s = String(iso || "");
    const t = Date.parse(s.includes("T") ? s : `${s}T12:00:00Z`);
    if (!Number.isFinite(t)) return 0;
    return Math.floor(t / 1000);
  }

  function drawForecast(u: uPlot): void {
    if (!hasForecast) return;
    // Values come from the plot, so the range follows the line while it morphs.
    const tail = points.slice(lastRecorded).map((point, i) => ({
      x: parseDayUnix(point.date),
      amount: Number(u.data[1][lastRecorded + i]) || 0,
      low: point.amount > 0 ? (point.low ?? point.amount) / point.amount : 1,
      high: point.amount > 0 ? (point.high ?? point.amount) / point.amount : 1,
    }));
    const color = readCssColor("--admin-chart-stroke", readCssColor("--accent", "#00fe7a"));
    drawForecastTail(u, seriesPaths(u), tail, color, cssPixelRatio());
  }

  function recordedSpline(u: uPlot, si: number, from: number, to: number) {
    const built = uPlot.paths.spline?.()(u, si, from, to) ?? null;
    if (!hasForecast) return built;
    return endPathsAt(u, built, parseDayUnix(points[lastRecorded].date), cssPixelRatio());
  }

  function toAlignedData(rows: RevenuePoint[]): ChartAlignedData | null {
    if (!rows?.length) return null;
    const xs = rows.map((p) => parseDayUnix(p.date));
    const ys = rows.map((p) => Number(p.amount) || 0);
    return [xs, ys];
  }

  function chartDataSignature(rows: ChartPoint[]): string {
    return rows
      .map((point) => `${point.date}:${Number(point.amount) || 0}:${point.high ?? ""}`)
      .join("|");
  }

  function formatReadoutDate(iso: string): string {
    const parsed = new Date(iso.includes("T") ? iso : `${iso}T12:00:00Z`);
    if (Number.isNaN(parsed.getTime())) return iso;
    let options: Intl.DateTimeFormatOptions = {
      day: "2-digit",
      month: "short",
      year: "numeric",
    };
    if (granularity === "month") options = { month: "short", year: "numeric" };
    if (granularity === "year") options = { year: "numeric" };
    return new Intl.DateTimeFormat(locale.replaceAll("_", "-") || "en", options).format(parsed);
  }

  /** Format x-axis labels in the admin locale at the selected granularity. */
  function xAxisTickLabels(ticks: number[]): string[] {
    const language = locale.replaceAll("_", "-") || "en";
    let options: Intl.DateTimeFormatOptions = { day: "2-digit", month: "2-digit" };
    if (granularity === "month") options = { month: "short", year: "2-digit" };
    if (granularity === "year") options = { year: "numeric" };
    const formatter = new Intl.DateTimeFormat(language, options);
    let previous = "";
    return ticks.map((tick) => {
      const label = formatter.format(new Date(tick * 1000));
      // Sub-day ticks on a short range would repeat the same day; keep only the first.
      if (label === previous) return "";
      previous = label;
      return label;
    });
  }

  const INTEGER_STEPS = Array.from({ length: 9 }, (_, power) =>
    [1, 2, 5].map((step) => step * 10 ** power)
  ).flat();
  const X_AXIS_FONT = "11px system-ui,Segoe UI,sans-serif";
  const Y_AXIS_FONT = "10px system-ui,Segoe UI,sans-serif";
  const X_TICK_SIZE = 6;
  const X_LABEL_GAP = 6;
  const X_AXIS_SIZE = 28;
  const Y_TICK_SIZE = 10;
  const Y_LABEL_GAP = 8;
  const PLOT_RIGHT_PADDING = 12;
  let labelMeasure: CanvasRenderingContext2D | null | undefined;

  function labelWidth(text: string, font = X_AXIS_FONT): number {
    if (labelMeasure === undefined)
      labelMeasure = document.createElement("canvas").getContext("2d");
    if (!labelMeasure) return text.length * 6.1;
    labelMeasure.font = font;
    return labelMeasure.measureText(text).width;
  }

  /**
   * The last point sits on the plot's right edge and its x label is centred
   * under it, so keep room for half of that label or the canvas cuts it off.
   */
  function plotRightPadding(u: uPlot): number {
    const xs = u.data?.[0];
    const last = xs?.length ? Number(xs[xs.length - 1]) : Number.NaN;
    if (!Number.isFinite(last)) return PLOT_RIGHT_PADDING;
    const label = xAxisTickLabels([last])[0] || "";
    return Math.max(PLOT_RIGHT_PADDING, Math.ceil(labelWidth(label) / 2) + 2);
  }

  function formatDelta(value: number): string {
    const sign = value > 0 ? "+" : value < 0 ? "−" : "";
    return `${sign}${fmtMoney(Math.abs(value), currency)}`;
  }

  function clamp(value: number, min: number, max: number): number {
    return Math.min(Math.max(value, min), Math.max(min, max));
  }

  function cssPixelRatio(): number {
    return typeof devicePixelRatio === "number" && devicePixelRatio > 0 ? devicePixelRatio : 1;
  }

  function prefersReducedMotion(): boolean {
    return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  }

  function updateRevealGeometry(u: uPlot): void {
    if (!revealCurtain.visible) return;
    const ratio = cssPixelRatio();
    revealCurtain = {
      ...revealCurtain,
      left: u.bbox.left / ratio,
      top: u.bbox.top / ratio,
      width: u.bbox.width / ratio,
      height: u.bbox.height / ratio,
    };
  }

  function stopMotion(): void {
    motionToken += 1;
    cancelAnimationFrame(motionRaf);
    motionRaf = 0;
    motion = "idle";
    revealCurtain = { ...revealCurtain, progress: 1, visible: false };
  }

  function finishMotion(u: uPlot): void {
    motion = "idle";
    // uPlot records cursor movement even while the reveal/morph guard keeps
    // overlays hidden. Re-read that position when motion ends so a pointer
    // that has stayed still over the plot does not need to move again before
    // its tooltip and highlight appear.
    trackCursor(u);
  }

  function runMotion(
    duration: number,
    onFrame: (progress: number) => void,
    onComplete: () => void
  ): void {
    const token = ++motionToken;
    const startedAt = performance.now();

    const frame = (now: number): void => {
      if (token !== motionToken) return;
      const progress = clamp((now - startedAt) / duration, 0, 1);
      onFrame(progress);
      if (progress < 1) {
        motionRaf = requestAnimationFrame(frame);
        return;
      }
      motionRaf = 0;
      onComplete();
    };

    motionRaf = requestAnimationFrame(frame);
  }

  function startAreaReveal(u: uPlot): void {
    revealCurtain = { ...revealCurtain, progress: 0, visible: true };
    updateRevealGeometry(u);
    motion = "reveal";
    runMotion(
      CHART_REVEAL_DURATION_MS,
      (progress) => {
        revealCurtain = { ...revealCurtain, progress };
      },
      () => {
        revealCurtain = { ...revealCurtain, progress: 1, visible: false };
        finishMotion(u);
      }
    );
  }

  function startBarReveal(target: ChartAlignedData): void {
    const u = plot;
    if (!u) return;
    motion = "reveal";
    runMotion(
      CHART_REVEAL_DURATION_MS,
      (progress) => {
        const frame = revealBarChartData(target, progress);
        currentData = frame;
        u.setData(frame, false);
        u.redraw(false, false);
      },
      () => {
        currentData = target;
        u.setData(target, false);
        u.redraw(false, false);
        finishMotion(u);
      }
    );
  }

  function startMorph(from: ChartAlignedData, target: ChartAlignedData): void {
    const u = plot;
    if (!u) return;
    clearHighlight();
    hoverIndex = -1;
    tooltip = { ...tooltip, visible: false };
    motion = "morph";

    // Let uPlot finish one scale/axis calculation for the destination, then
    // replace only its y values before the browser paints. During subsequent
    // frames the target x buckets, scales, axis labels, bbox, and bar widths
    // stay fixed, so only the series shape moves.
    const preparationToken = ++motionToken;
    const { min, max } = u.scales.y;
    u.setData(target, true);
    queueMicrotask(() => {
      if (preparationToken !== motionToken || u !== plot) return;
      const start = rescaleChartData(from, { min, max }, u.scales.y);
      const initialFrame = morphChartData(start, target, 0, variant);
      u.setData(initialFrame, false);
      u.redraw(false, false);
      currentData = initialFrame;
      runMotion(
        CHART_MORPH_DURATION_MS,
        (progress) => {
          const frame = morphChartData(start, target, progress, variant);
          currentData = frame;
          u.setData(frame, false);
          u.redraw(false, false);
        },
        () => {
          currentData = target;
          u.setData(target, false);
          u.redraw(false, false);
          finishMotion(u);
        }
      );
    });
  }

  function seriesPaths(u: uPlot): SeriesPathBundle | null {
    const line = u.series[1] as unknown as { _paths?: SeriesPathBundle | null } | undefined;
    return line?._paths ?? null;
  }

  /** Canvas-space (device px) position of a fractional index along the data. */
  function canvasPositionAt(u: uPlot, index: number): { x: number; y: number } {
    const xs = u.data[0];
    const ys = u.data[1];
    const last = xs.length - 1;
    const lower = clamp(Math.floor(index), 0, last);
    const upper = clamp(lower + 1, 0, last);
    const frac = clamp(index - lower, 0, 1);
    const xValue = Number(xs[lower]) + (Number(xs[upper]) - Number(xs[lower])) * frac;
    const yLow = u.valToPos(Number(ys[lower]) || 0, "y", true);
    const yHigh = u.valToPos(Number(ys[upper]) || 0, "y", true);
    return { x: u.valToPos(xValue, "x", true), y: yLow + (yHigh - yLow) * frac };
  }

  /** Width of one x step in CSS px. */
  function stepWidth(u: uPlot): number {
    const xs = u.data[0];
    if (!xs || xs.length < 2) return Math.max(12, u.bbox.width / cssPixelRatio() / 2);
    const first = u.valToPos(Number(xs[0]), "x");
    const last = u.valToPos(Number(xs[xs.length - 1]), "x");
    return Math.abs(last - first) / (xs.length - 1);
  }

  /**
   * Re-draws the highlight on the overlay canvas. It clips uPlot's own stroke
   * and fill paths to a window around the active point, so the bright line and
   * the lit area under it sit on the curve by construction.
   */
  function renderHighlight(): void {
    const u = plot;
    const canvas = highlightCanvas;
    if (!u || !canvas) return;

    const ratio = cssPixelRatio();
    const deviceWidth = Math.round(u.width * ratio);
    const deviceHeight = Math.round(u.height * ratio);
    if (canvas.width !== deviceWidth || canvas.height !== deviceHeight) {
      canvas.width = deviceWidth;
      canvas.height = deviceHeight;
    }
    if (overlaySize.width !== u.width || overlaySize.height !== u.height) {
      overlaySize = { width: u.width, height: u.height };
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (renderedIndex < 0 || !u.data[0]?.length) return;

    const paths = seriesPaths(u);
    if (!paths?.stroke) return;

    const accent = readCssColor("--accent", "#00fe7a");
    const plotLeft = u.bbox.left;
    const plotRight = u.bbox.left + u.bbox.width;
    const plotTop = u.bbox.top;
    const plotHeightPx = u.bbox.height;
    const point = canvasPositionAt(u, renderedIndex);
    const stepPx = stepWidth(u) * ratio;
    const halfWindow =
      variant === "bar" ? Math.max(stepPx * 0.55, 9 * ratio) : Math.max(stepPx * 0.92, 15 * ratio);
    const windowLeft = clamp(point.x - halfWindow, plotLeft, plotRight);
    const windowRight = clamp(point.x + halfWindow, plotLeft, plotRight);
    const windowWidth = Math.max(1, windowRight - windowLeft);

    ctx.save();
    ctx.beginPath();
    ctx.rect(windowLeft, plotTop, windowWidth, plotHeightPx);
    ctx.clip();

    // A bar carries far less ink than an area curve, so the hovered column gets
    // a wash behind it; the area chart lights only the ink under its own curve.
    if (variant === "bar") {
      const columnGradient = ctx.createLinearGradient(0, plotTop, 0, plotTop + plotHeightPx);
      columnGradient.addColorStop(0, accent);
      columnGradient.addColorStop(1, "transparent");
      ctx.globalAlpha = 0.18;
      ctx.fillStyle = columnGradient;
      ctx.fillRect(windowLeft, plotTop, windowWidth, plotHeightPx);
    }

    // The area under the highlighted stretch, brighter than the base gradient.
    if (paths.fill) {
      const areaGradient = ctx.createLinearGradient(0, plotTop, 0, plotTop + plotHeightPx);
      areaGradient.addColorStop(0, accent);
      areaGradient.addColorStop(0.32, accent);
      areaGradient.addColorStop(1, "transparent");
      ctx.globalAlpha = variant === "bar" ? 0.72 : 0.46;
      ctx.fillStyle = areaGradient;
      ctx.fill(paths.fill);
    }

    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.strokeStyle = accent;
    ctx.globalAlpha = 0.24;
    ctx.lineWidth = (variant === "bar" ? 6 : 10) * ratio;
    ctx.stroke(paths.stroke);
    ctx.globalAlpha = 1;
    ctx.shadowColor = accent;
    ctx.shadowBlur = 10 * ratio;
    ctx.lineWidth = (variant === "bar" ? 2 : 3.4) * ratio;
    ctx.stroke(paths.stroke);
    ctx.shadowBlur = 0;
    ctx.restore();

    // Feather the window edges so the lit stretch fades into the base curve
    // instead of ending on two hard vertical cuts.
    ctx.save();
    ctx.globalCompositeOperation = "destination-out";
    const fade = ctx.createLinearGradient(windowLeft, 0, windowLeft + windowWidth, 0);
    fade.addColorStop(0, "rgba(0,0,0,1)");
    fade.addColorStop(0.24, "rgba(0,0,0,0)");
    fade.addColorStop(0.76, "rgba(0,0,0,0)");
    fade.addColorStop(1, "rgba(0,0,0,1)");
    ctx.fillStyle = fade;
    ctx.fillRect(windowLeft, plotTop, windowWidth, plotHeightPx);
    ctx.restore();

    // Thin dashed drop line from the point down past the axis, so the readout
    // card below reads as belonging to this period.
    ctx.save();
    ctx.globalAlpha = 0.6;
    ctx.strokeStyle = accent;
    ctx.lineWidth = Math.max(1, ratio);
    ctx.setLineDash([2 * ratio, 4 * ratio]);
    ctx.beginPath();
    ctx.moveTo(point.x, point.y + 7 * ratio);
    ctx.lineTo(point.x, canvas.height);
    ctx.stroke();
    ctx.restore();

    // The vertex marker is drawn only once the highlight has settled: between
    // periods the interpolated position is a chord, not the spline, so a
    // travelling dot would visibly cut the corner. The glow flows; the marker
    // — which stands for one discrete value — lands.
    if (variant !== "bar" && Math.abs(targetIndex - renderedIndex) < 0.02) {
      ctx.save();
      ctx.shadowColor = accent;
      ctx.shadowBlur = 9 * ratio;
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(point.x, point.y, 4.2 * ratio, 0, Math.PI * 2);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.fillStyle = readCssColor("--admin-bg", "#05100b");
      ctx.beginPath();
      ctx.arc(point.x, point.y, 1.7 * ratio, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  function stepHighlight(): void {
    highlightRaf = 0;
    if (targetIndex < 0) return;
    const distance = targetIndex - renderedIndex;
    if (Math.abs(distance) < 0.01) {
      renderedIndex = targetIndex;
      renderHighlight();
      return;
    }
    renderedIndex += distance * 0.28;
    renderHighlight();
    highlightRaf = requestAnimationFrame(stepHighlight);
  }

  function moveHighlight(index: number): void {
    targetIndex = index;
    if (renderedIndex < 0 || prefersReducedMotion()) {
      renderedIndex = index;
      renderHighlight();
      return;
    }
    if (!highlightRaf) highlightRaf = requestAnimationFrame(stepHighlight);
  }

  function clearHighlight(): void {
    cancelAnimationFrame(highlightRaf);
    highlightRaf = 0;
    targetIndex = -1;
    renderedIndex = -1;
    highlightVisible = false;
    renderHighlight();
  }

  function positionTooltip(u: uPlot, index: number): void {
    const ratio = cssPixelRatio();
    const pointX = canvasPositionAt(u, index).x / ratio;
    const tooltipWidth = tooltipEl?.offsetWidth || 190;
    const chartWidth = hostEl?.clientWidth || u.width;
    const edgeGap = 8;
    const left = clamp(pointX - tooltipWidth / 2, edgeGap, chartWidth - tooltipWidth - edgeGap);
    const arrowLeft = clamp(pointX - left, 16, tooltipWidth - 16);
    tooltip = { left, arrowLeft, visible: true };
  }

  /**
   * Without a pointer (always on phones) the lane under the plot shows the
   * latest period instead of staying empty; hover or tap picks another one.
   */
  function restTooltip(u: uPlot): void {
    if (motion !== "idle" || !points.length) {
      tooltip = { ...tooltip, visible: false };
      return;
    }
    positionTooltip(u, points.length - 1);
  }

  function yAxisTickLabels(values: number[]): string[] {
    return values.map((v) => fmtMoney(Number(v), currency));
  }

  /** Keep a two-digit minimum so selecting an empty tariff doesn't shift the plot. */
  function yAxisGutterWidth(u: uPlot, values: string[] | null): number {
    if (integer && u.width <= 720) {
      const widest = (values ?? []).reduce(
        (max, value) => Math.max(max, labelWidth(value ?? "", Y_AXIS_FONT)),
        labelWidth("00", Y_AXIS_FONT)
      );
      return Y_TICK_SIZE + Y_LABEL_GAP + Math.ceil(widest);
    }
    const pad = 14;
    const charPx = 6.1;
    const maxChars = (values || []).reduce((m, v) => Math.max(m, String(v ?? "").length), 0);
    return Math.min(104, Math.max(58, Math.ceil(pad + maxChars * charPx)));
  }

  function trackCursor(u: uPlot): void {
    if (motion !== "idle") {
      hoverIndex = -1;
      tooltip = { ...tooltip, visible: false };
      clearHighlight();
      return;
    }
    const idx = u.cursor.idx;
    if (idx == null || idx < 0) {
      hoverIndex = -1;
      clearHighlight();
      restTooltip(u);
      return;
    }
    hoverIndex = idx;
    highlightVisible = true;
    positionTooltip(u, idx);
    moveHighlight(idx);
  }

  function buildOpts(width: number): uPlot.Options {
    const w = Math.max(80, Math.floor(width));
    const muted = readCssColor("--admin-muted", "#9aa7a2");
    const border = readCssColor("--admin-border", "rgba(255,255,255,0.12)");
    const accent = readCssColor("--accent", "#00fe7a");
    const lineStroke = readCssColor("--admin-chart-stroke", accent);
    const configuredFill = readCssColor("--admin-chart-fill", "");
    const gradientFallbacks = revenueChartGradientFallbacks(lineStroke, configuredFill);
    const gradientStart = readCssColor("--admin-chart-gradient-start", gradientFallbacks.start);
    const gradientEnd = readCssColor("--admin-chart-gradient-end", gradientFallbacks.end);
    const chartFill = (plotInstance: uPlot): CanvasGradient => {
      const gradient = plotInstance.ctx.createLinearGradient(
        0,
        plotInstance.bbox.top,
        0,
        plotInstance.bbox.top + plotInstance.bbox.height
      );
      gradient.addColorStop(0, gradientStart);
      gradient.addColorStop(1, gradientEnd);
      return gradient;
    };

    return {
      width: w,
      height: plotHeight,
      class: "admin-uplot",
      pxAlign: true,
      padding: [10, plotRightPadding, 2, 10],
      // The floating card below the plot replaces uPlot's live legend, and the
      // overlay draws its own drop line, so uPlot's crosshair stays off.
      legend: { show: false },
      cursor: {
        drag: { x: false, y: false },
        points: { size: 8, width: 2, stroke: accent, fill: accent },
      },
      hooks: {
        setCursor: [trackCursor],
        setSize: [
          (u) => {
            updateRevealGeometry(u);
            renderHighlight();
          },
        ],
        // Series paths are rebuilt on every redraw; the overlay clips them, so
        // it has to be repainted from the fresh ones.
        draw: [
          (u) => {
            drawForecast(u);
            updateRevealGeometry(u);
            renderHighlight();
            if (hoverIndex < 0) restTooltip(u);
          },
        ],
      },
      scales: {
        x: { time: true },
        y:
          variant === "bar"
            ? { range: [0, null] }
            : {
                range: (_u: uPlot, min: number, max: number) => [
                  Math.min(0, Number.isFinite(min) ? min : 0),
                  Math.max(
                    integer ? 1 : 0,
                    Number.isFinite(max) ? max : 0,
                    ...points.map((point) => (point.high ?? 0) * 1.05)
                  ),
                ],
              },
      },
      series: [
        { label: legendTimeLabel },
        {
          label: legendValueLabel,
          paths:
            variant === "bar"
              ? uPlot.paths.bars?.({ size: [0.68, 48], radius: [0.22, 0] })
              : recordedSpline,
          stroke: lineStroke,
          width: variant === "bar" ? 1 : 2,
          cap: "round",
          fill: chartFill,
          points: {
            show: variant !== "bar",
            filter: (_u: uPlot, _si: number, show: boolean) =>
              hasForecast && show
                ? Array.from({ length: lastRecorded + 1 }, (_, index) => index)
                : null,
          },
        },
      ],
      axes: [
        {
          stroke: muted,
          // uPlot reserves 50px by default: a blank strip between the dates and the readout.
          size: X_AXIS_SIZE,
          gap: X_LABEL_GAP,
          grid: { show: true, stroke: border, width: 1 },
          ticks: { stroke: border, size: X_TICK_SIZE },
          font: X_AXIS_FONT,
          // Points sit at 12:00 UTC of their bucket while uPlot's own ticks land on
          // local midnight, which put every label ~0.4 period off its point. Take
          // the ticks from the data instead, at uPlot's chosen density.
          splits: (u: uPlot, _axisIdx: number, _min: number, _max: number, foundIncr: number) =>
            dataAlignedTimeSplits(u.data[0], foundIncr),
          values: (_u: uPlot, ticks: number[]) => xAxisTickLabels(ticks),
        },
        {
          stroke: muted,
          size: yAxisGutterWidth,
          ...(integer ? { incrs: INTEGER_STEPS } : {}),
          gap: Y_LABEL_GAP,
          grid: { show: true, stroke: border, width: 1 },
          ticks: { stroke: border, size: Y_TICK_SIZE },
          font: Y_AXIS_FONT,
          values: (_u: uPlot, ticks: number[]) => yAxisTickLabels(ticks),
        },
      ],
    };
  }

  function syncChart() {
    if (!hostEl) return;
    const d = toAlignedData(series);
    const dataSignature = chartDataSignature(series);
    // The value label lives in the readout only. Rebuilding the plot for it would make
    // the line jump to another series instead of morphing into it.
    const legendSig = `${legendTimeLabel}\0${variant}`;
    if (!d) {
      stopMotion();
      plot?.destroy();
      plot = undefined;
      builtLegendSig = "";
      currentData = null;
      currentDataSignature = "";
      return;
    }
    const w = Math.max(80, Math.floor(hostEl.clientWidth));
    if (plot && builtLegendSig !== legendSig) {
      stopMotion();
      plot.destroy();
      plot = undefined;
      currentData = null;
    }
    if (!plot) {
      const shouldReveal = !initialMotionPlayed && !prefersReducedMotion();
      const initialData = shouldReveal && variant === "bar" ? revealBarChartData(d, 0) : d;
      plot = new uPlot(buildOpts(w), d, hostEl);
      if (shouldReveal && variant === "bar") {
        const u = plot;
        // uPlot finishes its initial autoscale in a microtask. Keep the full series
        // until then so the zero-height reveal frame cannot define the y axis.
        queueMicrotask(() => {
          if (u !== plot || motion !== "reveal") return;
          u.setData(initialData, false);
          u.redraw(false, false);
        });
      }
      builtLegendSig = legendSig;
      currentData = initialData;
      currentDataSignature = dataSignature;
      renderHighlight();
      if (shouldReveal) {
        initialMotionPlayed = true;
        if (variant === "bar") startBarReveal(d);
        else startAreaReveal(plot);
      } else {
        initialMotionPlayed = true;
      }
      return;
    }
    if (currentDataSignature !== dataSignature) {
      const from = currentData ?? d;
      stopMotion();
      currentDataSignature = dataSignature;
      if (prefersReducedMotion()) {
        currentData = d;
        plot.setData(d, true);
      } else {
        startMorph(from, d);
      }
    }
    plot.setSize({ width: w, height: plotHeight });
  }

  function scheduleSync() {
    if (typeof window === "undefined") return;
    clearTimeout(syncTimer);
    syncTimer = window.setTimeout(() => {
      syncTimer = 0;
      syncChart();
    }, 0);
  }

  let rafId = 0;

  function attachChartHost(node: HTMLDivElement): () => void {
    hostEl = node;
    rafId = requestAnimationFrame(() => {
      void tick().then(() => {
        scheduleSync();
        if (hostEl !== node || typeof ResizeObserver === "undefined") return;
        resizeObserver = new ResizeObserver(() => scheduleSync());
        resizeObserver.observe(node);
      });
    });
    return () => {
      cancelAnimationFrame(rafId);
      cancelAnimationFrame(highlightRaf);
      highlightRaf = 0;
      stopMotion();
      clearTimeout(syncTimer);
      resizeObserver?.disconnect();
      resizeObserver = undefined;
      plot?.destroy();
      plot = undefined;
      builtLegendSig = "";
      currentData = null;
      currentDataSignature = "";
      hoverIndex = -1;
      renderedIndex = -1;
      targetIndex = -1;
      highlightVisible = false;
      overlaySize = { width: 0, height: 0 };
      tooltip = { ...tooltip, visible: false };
      if (hostEl === node) hostEl = undefined;
    };
  }

  $effect(() => {
    if (!hostEl) return;
    series;
    plotHeight;
    fmtMoney;
    currency;
    legendTimeLabel;
    legendValueLabel;
    variant;
    scheduleSync();
  });
</script>

<div class="admin-revenue-chart-body" data-chart-motion={motion}>
  <div class="admin-revenue-uplot-wrap">
    <div class="admin-revenue-uplot-host" {@attach attachChartHost}></div>
    <div
      class={["admin-chart-reveal-curtain", { "is-visible": revealCurtain.visible }]}
      style={`left:${revealCurtain.left + revealCurtain.width * revealCurtain.progress}px; top:${revealCurtain.top}px; width:${revealCurtain.width * (1 - revealCurtain.progress)}px; height:${revealCurtain.height}px;`}
      aria-hidden="true"
    ></div>
    <canvas
      bind:this={highlightCanvas}
      class={["admin-chart-highlight", { "is-visible": highlightVisible }]}
      style={`width:${overlaySize.width}px; height:${overlaySize.height}px;`}
      aria-hidden="true"
    ></canvas>
  </div>

  <!-- A fixed-height lane keeps the layout stable. The card follows the active
       period only horizontally; its arrow remains aligned when clamped. -->
  <div
    class={[
      "admin-chart-tooltip-lane",
      {
        "admin-chart-tooltip-lane--with-fees": legendFeeLabel,
        "admin-chart-tooltip-lane--with-detail": legendDetailLabel,
      },
    ]}
  >
    <Plate
      bind:ref={tooltipEl}
      class="admin-chart-tooltip"
      arrow="top"
      arrowX={`${tooltip.arrowLeft}px`}
      visible={tooltip.visible && motion === "idle"}
      style={`transform: translate3d(${tooltip.left}px, 0, 0);`}
      role="status"
      aria-live="off"
    >
      <div class="admin-chart-tooltip-meta">
        <span>{activePoint ? formatReadoutDate(activePoint.date) : "—"}</span>
        <span
          class={{
            "is-up": activeDelta !== null && activeDelta > 0,
            "is-down": activeDelta !== null && activeDelta < 0,
          }}
          title={legendDeltaLabel}
        >
          {activeDelta === null ? "—" : formatDelta(activeDelta)}
        </span>
      </div>
      <div class="admin-chart-tooltip-value">
        <small>{activeForecast ? forecastLabel : legendValueLabel}</small>
        <strong
          >{activePoint
            ? (activeForecast ? "≈ " : "") + fmtMoney(Number(activePoint.amount), currency)
            : "—"}</strong
        >
      </div>
      {#if legendGrossLabel && legendFeeLabel && activePoint}
        <div class="admin-chart-tooltip-value admin-chart-tooltip-breakdown">
          <small>{legendGrossLabel}</small>
          <span>{fmtMoney(activePoint.amount + (activePoint.fees ?? 0), currency)}</span>
        </div>
        <div class="admin-chart-tooltip-value admin-chart-tooltip-breakdown">
          <small>{legendFeeLabel}</small>
          <span>{fmtMoney(activePoint.fees ?? 0, currency)}</span>
        </div>
      {/if}
      {#if activeDetail}
        <div class="admin-chart-tooltip-value admin-chart-tooltip-breakdown">
          <small>{activeForecast ? rangeLabel : legendDetailLabel}</small>
          <span>{activeDetail}</span>
        </div>
      {/if}
      <span class="sr-only">{legendTimeLabel}</span>
    </Plate>
  </div>
</div>
