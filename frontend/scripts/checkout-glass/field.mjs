/* global OffscreenCanvas, Path2D */
/**
 * The distance from every point of a 100 x 100 drawing to its edge, positive
 * outside. Runs in the page that traces the objects.
 */
export function drawingField({ fill, line, width = 15, letter }) {
  const size = 2048;
  const ctx = new OffscreenCanvas(size, size).getContext("2d", { willReadFrequently: true });
  ctx.fillRect(0, 0, size, size);
  ctx.fillStyle = ctx.strokeStyle = "#fff";
  if (letter) {
    const font = (px) => (ctx.font = `800 ${px}px Manrope`);
    const measure = () => {
      const m = ctx.measureText(letter);
      const [left, right] = [m.actualBoundingBoxLeft, m.actualBoundingBoxRight];
      const [up, down] = [m.actualBoundingBoxAscent, m.actualBoundingBoxDescent];
      return { side: Math.max(left + right, up + down), x: (left - right) / 2, y: (up - down) / 2 };
    };
    font(100);
    font((100 * size * 0.72) / measure().side);
    const { x, y } = measure();
    ctx.fillText(letter, size / 2 + x, size / 2 + y);
  } else {
    const scale = (size * 0.74) / 100;
    const start = size / 2 - 50 * scale;
    ctx.setTransform(scale, 0, 0, scale, start, start);
    if (fill) ctx.fill(new Path2D(fill), "evenodd");
    if (line) {
      ctx.lineWidth = width;
      ctx.lineCap = ctx.lineJoin = "round";
      ctx.stroke(new Path2D(line));
    }
  }
  const pixels = ctx.getImageData(0, 0, size, size).data;

  // Squared distances along one line, then along the other (Felzenszwalb, Huttenlocher).
  const FAR = 1e12;
  const spots = new Int32Array(size);
  const bounds = new Float64Array(size + 1);
  const costs = new Float64Array(size);
  function sweep(read, write) {
    for (let i = 0; i < size; i += 1) costs[i] = read(i);
    let k = 0;
    spots[0] = 0;
    bounds[0] = -FAR;
    bounds[1] = FAR;
    for (let i = 1; i < size; i += 1) {
      const meeting = () => {
        const r = spots[k];
        return (costs[i] + i * i - (costs[r] + r * r)) / (2 * i - 2 * r);
      };
      let s = meeting();
      while (s <= bounds[k] && k > 0) {
        k -= 1;
        s = meeting();
      }
      k += 1;
      spots[k] = i;
      bounds[k] = s;
      bounds[k + 1] = FAR;
    }
    k = 0;
    for (let i = 0; i < size; i += 1) {
      while (bounds[k + 1] < i) k += 1;
      write(i, (i - spots[k]) ** 2 + costs[spots[k]]);
    }
  }
  function distances(cost) {
    const half = new Float64Array(size * size);
    const whole = new Float64Array(size * size);
    for (let x = 0; x < size; x += 1)
      sweep(
        (y) => cost(pixels[(y * size + x) * 4] / 255),
        (y, value) => (half[y * size + x] = value)
      );
    for (let y = 0; y < size; y += 1)
      sweep(
        (x) => half[y * size + x],
        (x, value) => (whole[y * size + x] = value)
      );
    return whole;
  }
  const outside = distances((a) => (a >= 1 ? 0 : a <= 0 ? FAR : Math.max(0, 0.5 - a) ** 2));
  const inside = distances((a) => (a <= 0 ? 0 : a >= 1 ? FAR : Math.max(0, a - 0.5) ** 2));

  let data = new Float32Array(size * size);
  for (let y = 0; y < size; y += 1)
    for (let x = 0; x < size; x += 1) {
      const i = y * size + x;
      const distance = Math.sqrt(Math.min(outside[i], 1e8)) - Math.sqrt(Math.min(inside[i], 1e8));
      data[(size - 1 - y) * size + x] = (distance * 2) / size;
    }
  // Steps of single pixels would show as ribs on the bevel.
  const REACH = 4;
  const within = (value) => Math.min(size - 1, Math.max(0, value));
  for (let pass = 0; pass < 10; pass += 1) {
    const along = pass % 2 ? size : 1;
    const next = new Float32Array(data.length);
    for (let y = 0; y < size; y += 1)
      for (let x = 0; x < size; x += 1) {
        let sum = 0;
        for (let step = -REACH; step <= REACH; step += 1)
          sum +=
            along === 1 ? data[y * size + within(x + step)] : data[within(y + step) * size + x];
        next[y * size + x] = sum / (2 * REACH + 1);
      }
    data = next;
  }
  return { size, data };
}
