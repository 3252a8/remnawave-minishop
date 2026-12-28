/* global document, Path2D */
/**
 * Draws one picture in the page. Passed to the browser as source, so it only
 * uses its arguments and browser globals.
 */
export function createBrush({ width, height, scale, dark, light }) {
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  // Thin lines stay vector: they are sharp on any screen and cost a few bytes.
  const lines = [];
  const thin = (d, alpha) => lines.push(alpha === 1 ? { d } : { d, alpha });

  /** `filter` blur is in device pixels, whatever the transform. */
  function soft(blur, paint) {
    ctx.save();
    ctx.filter = `blur(${blur * scale}px)`;
    paint();
    ctx.restore();
  }

  function ramp([x, y, x2, y2], colors) {
    const gradient = ctx.createLinearGradient(x, y, x2, y2);
    colors.forEach((color, index) => gradient.addColorStop(index / (colors.length - 1), color));
    return gradient;
  }

  if (dark && light) {
    const [edge, middle, deep] = light;
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, edge);
    gradient.addColorStop(0.32, middle);
    gradient.addColorStop(0.75, deep);
    gradient.addColorStop(1, `${deep}00`);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, 400);
  }

  return {
    canvas,
    lines,
    dark,
    /** A colour of the background haze: lighter and thinner on a dark screen. */
    mist: (color) => (dark ? `${color}aa` : color),
    line(path, thickness, color, blur) {
      soft(blur, () => {
        ctx.strokeStyle = color;
        ctx.lineWidth = thickness;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.stroke(new Path2D(path));
      });
    },
    area(path, color, blur) {
      soft(blur, () => {
        ctx.fillStyle = color;
        ctx.fill(new Path2D(path));
      });
    },
    ball(x, y, radius, color, blur) {
      soft(blur, () => {
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.fill();
      });
    },
    /** Paints in the units of a drawing laid elsewhere: moved, scaled and turned about its origin. */
    place(x, y, size, degrees, paint) {
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(size, size);
      ctx.rotate((degrees * Math.PI) / 180);
      paint();
      ctx.restore();
    },
    /**
     * The whole canvas from top to bottom: the ground of a picture or, with clear colours, a
     * veil over it. A stop is `[place, colour]`.
     */
    wash(stops) {
      const gradient = ctx.createLinearGradient(0, 0, 0, height);
      for (const [place, color] of stops) gradient.addColorStop(place, color);
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, width, height);
    },
    /** An ellipse that points away from the centre. */
    petal(x, y, distance, length, thickness, degrees, color, blur) {
      soft(blur, () => {
        ctx.translate(x, y);
        ctx.rotate((degrees * Math.PI) / 180);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.ellipse(distance, 0, length, thickness, 0, 0, Math.PI * 2);
        ctx.fill();
      });
    },
    /** A slanted strip: dark at its left fold, light at the right one, fading out at the ends. */
    pleat(x, thickness, top, bottom, slant, colors) {
      const strip = document.createElement("canvas");
      strip.width = canvas.width;
      strip.height = canvas.height;
      const layer = strip.getContext("2d");
      layer.scale(scale, scale);
      layer.filter = `blur(${1.2 * scale}px)`;
      // Across the strip, at a right angle to its slanted edges.
      const rise = bottom - top + 120;
      const across = (thickness * rise) / (rise * rise + slant * slant);
      const [startX, startY] = [x + slant / 2, (top + bottom) / 2];
      const gradient = layer.createLinearGradient(
        startX,
        startY,
        startX + across * rise,
        startY + across * slant
      );
      colors.forEach((color, index) => gradient.addColorStop(index / (colors.length - 1), color));
      layer.fillStyle = gradient;
      const path = new Path2D(
        `M${x + slant} ${top - 60}H${x + slant + thickness}L${x + thickness} ${bottom + 60}H${x}Z`
      );
      layer.fill(path);
      layer.filter = "none";
      layer.globalCompositeOperation = "destination-in";
      const fade = layer.createLinearGradient(0, top - 50, 0, bottom + 50);
      fade.addColorStop(0, "#0000");
      fade.addColorStop(0.26, "#000");
      fade.addColorStop(0.7, "#000");
      fade.addColorStop(1, "#0000");
      layer.fillStyle = fade;
      layer.fillRect(-50, top - 60, width + 100, bottom - top + 120);
      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(strip, 0, 0);
      ctx.restore();
    },
    /** A hard-edged shape with a gradient inside; it glows on a dark screen. */
    shape(path, line, colors, inside) {
      const outline = new Path2D(path);
      if (dark) {
        soft(16, () => {
          ctx.strokeStyle = "#6fb4ff88";
          ctx.lineWidth = 10;
          ctx.stroke(outline);
        });
      }
      ctx.save();
      ctx.clip(outline);
      ctx.fillStyle = ramp(line, colors);
      ctx.fillRect(0, 0, width, height);
      inside?.();
      ctx.restore();
    },
    erase(x, y, w, h, blur) {
      soft(blur, () => {
        ctx.globalCompositeOperation = "destination-out";
        ctx.fillStyle = "#000";
        ctx.fillRect(x, y, w, h);
      });
    },
    /** Everything drawn so far fades out between two heights. */
    fade(from, to) {
      ctx.save();
      ctx.globalCompositeOperation = "destination-out";
      const gradient = ctx.createLinearGradient(0, from, 0, to);
      gradient.addColorStop(0, "#0000");
      gradient.addColorStop(1, "#000");
      ctx.fillStyle = gradient;
      ctx.fillRect(0, from, width, height - from);
      ctx.restore();
    },
    thin: (path, alpha = 1) => thin(path, alpha),
    ring: (x, y, radius, alpha = 1) =>
      thin(
        `M${x - radius} ${y}a${radius} ${radius} 0 1 0 ${2 * radius} 0a${radius} ${radius} 0 1 0 ${-2 * radius} 0`,
        alpha
      ),
    dot(x, y, radius, color) {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, Math.PI * 2);
      ctx.fill();
    },
  };
}
