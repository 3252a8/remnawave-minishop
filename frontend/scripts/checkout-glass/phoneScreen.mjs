/* global OffscreenCanvas */
/**
 * What the phone of an add-on screen shows: a connected VPN in no particular
 * app. Runs in the page that traces the objects.
 */
export function phoneScreen(light, words = {}) {
  const [width, height] = [560, 1182];
  const middle = width / 2;
  const canvas = new OffscreenCanvas(width, height);
  const ctx = canvas.getContext("2d");
  const ink = light ? "#10151c" : "#f3f6ff";
  const quiet = light ? "#5d6b7c" : "#8d99b8";

  function box(x, y, w, h, radius, color) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, radius);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function disc(x, y, radius, color) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 7);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function text(value, x, y, weight, size, color, align = "left") {
    ctx.font = `${weight} ${size}px Manrope`;
    ctx.fillStyle = color;
    ctx.textAlign = align;
    ctx.fillText(value || "", x, y);
    return ctx.measureText(value || "").width;
  }
  function shade([x0, y0, x1, y1], stops) {
    const gradient = ctx.createLinearGradient(x0, y0, x1, y1);
    stops.forEach(([at, color]) => gradient.addColorStop(at, color));
    return gradient;
  }
  function stroke(color, lineWidth) {
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }

  ctx.fillStyle = "#020308";
  ctx.fillRect(0, 0, width, height);
  ctx.beginPath();
  ctx.roundRect(13, 13, width - 26, height - 26, 76);
  ctx.clip();
  ctx.fillStyle = shade(
    [0, 0, 0, height],
    light
      ? [
          [0, "#e9f0f7"],
          [1, "#cfdbe8"],
        ]
      : [
          [0, "#0b1230"],
          [0.55, "#0a0f24"],
          [1, "#070a18"],
        ]
  );
  ctx.fillRect(0, 0, width, height);
  const glow = ctx.createRadialGradient(middle, 430, 30, middle, 430, 360);
  glow.addColorStop(0, light ? "#4d8dff66" : "#2f6bff99");
  glow.addColorStop(1, "#0000");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, width, height);

  // The camera, the time, the signal and the battery.
  box(middle - 76, 38, 152, 42, 21, "#000");
  disc(middle + 52, 59, 12, "#0c1030");
  disc(middle + 52, 59, 4.5, "#26307a");
  text("9:41", 94, 71, 700, 27, ink, "center");
  for (let i = 0; i < 4; i += 1) box(width - 134 + i * 9, 66 - i * 5, 6, 6 + i * 5, 2, ink);
  ctx.beginPath();
  ctx.roundRect(width - 88, 50, 38, 20, 6);
  stroke(quiet, 2);
  box(width - 85, 53, 27, 14, 4, ink);

  text(words.title, middle, 172, 700, 42, ink, "center");
  text("02:14:36", middle, 214, 500, 27, quiet, "center");
  ctx.beginPath();
  ctx.arc(middle, 430, 136, 0, 7);
  stroke(light ? "#ffffffb0" : "#ffffff14", 16);
  const blue = shade(
    [middle - 136, 300, middle + 136, 560],
    [
      [0, "#6fb6ff"],
      [1, "#2f5dff"],
    ]
  );
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.arc(middle, 430, 136, -1.57, 3.3);
  stroke(blue, 16);
  disc(middle, 430, 104, blue);
  ctx.beginPath();
  ctx.arc(middle, 434, 36, -0.95, 4.09);
  ctx.moveTo(middle, 382);
  ctx.lineTo(middle, 424);
  stroke("#fff", 11);

  const card = light ? "#ffffffc8" : "#ffffff12";
  box(44, 632, width - 88, 112, 30, card);
  ctx.save();
  ctx.beginPath();
  ctx.arc(104, 688, 30, 0, 7);
  ctx.clip();
  ["#c8102e", "#ffffff", "#1e4fa3"].forEach((color, i) => {
    ctx.fillStyle = color;
    ctx.fillRect(70, 658 + i * 20, 70, 20);
  });
  ctx.restore();
  text(words.country, 156, 682, 700, 31, ink);
  text(words.place, 156, 716, 500, 23, quiet);
  ctx.beginPath();
  ctx.moveTo(472, 674);
  ctx.lineTo(486, 688);
  ctx.lineTo(472, 702);
  stroke(quiet, 4);

  box(44, 764, width - 88, 206, 30, card);
  const down = text("↓ 148", 74, 820, 700, 34, ink);
  text(words.speed, 74 + down + 10, 820, 500, 22, quiet);
  const speed = text(words.speed, 486, 820, 500, 22, quiet, "right");
  text("↑ 62", 486 - speed - 10, 820, 700, 34, ink, "right");
  ctx.beginPath();
  for (let x = 0; x <= 412; x += 4) {
    const y = 908 - 26 * Math.sin(x / 31) - 18 * Math.sin(x / 13 + 1) - x * 0.05;
    ctx.lineTo(74 + x, y);
  }
  stroke("#4c8dff", 5);
  ctx.lineTo(486, 956);
  ctx.lineTo(74, 956);
  ctx.fillStyle = shade(
    [0, 850, 0, 956],
    [
      [0, "#4c8dff66"],
      [1, "#4c8dff00"],
    ]
  );
  ctx.fill();

  box(44, 996, width - 88, 92, 46, light ? "#10151c" : "#f3f6ff");
  text(words.button, middle, 1053, 700, 31, light ? "#fff" : "#0a0f24", "center");
  box(middle - 86, 1140, 172, 7, 4, ink);
  return canvas;
}
