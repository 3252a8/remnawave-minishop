/**
 * The set of built-in checkout pictures, drawn here from scratch: soft airbrush
 * shapes on a transparent background, so a picture lies on any theme. The same
 * coordinates serve both tones; a dark one adds a light that falls from the top
 * edge and fades out before the text starts.
 *
 * Every function gets a brush (`brush.mjs`) with a canvas of WIDTH x HEIGHT
 * units. The text of a window starts at about 420 units: below it a picture
 * only trails off towards the right edge.
 */

export const WIDTH = 390;
export const HEIGHT = 620;

/** The order tariffs without a picture take them in: neighbours differ in shape and colour. */
export const PICTURES = [
  {
    name: "sphere",
    accent: { light: "#0c6b77", dark: "#5fe0c0" },
    dot: "#1f9aa6",
    light: ["#d9fff0", "#3f8f78", "#08201a"],
    draw(b) {
      b.ball(205, 235, 135, "#f4d75a", 26);
      b.ball(190, 205, 118, "#b9d27a", 30);
      b.ball(225, 215, 112, "#1f9aa6", 26);
      b.ball(285, 215, 70, "#063038", 30);
    },
  },
  {
    name: "wave",
    accent: { light: "#1746c8", dark: "#7fb2ff" },
    dot: "#1746c8",
    light: ["#dcebff", "#3565c8", "#081a3e"],
    draw(b) {
      const main = "M-60 170C70 120 130 190 170 260S270 290 330 340S380 420 400 470";
      b.line(main, 150, b.dark ? "#3f7dff66" : "#8fb8ee", 34);
      b.line(main, 100, "#1c5be0", 22);
      b.line(
        "M-60 180C70 130 120 190 165 262S230 300 262 312",
        54,
        b.dark ? "#0a1a96" : "#0a1a86",
        20
      );
      b.line("M255 300C320 310 345 370 380 450", 66, "#ff9c2e", 22);
      b.line("M262 330C310 340 330 380 352 430", 26, "#e8412c", 14);
      b.line("M310 285C345 300 370 330 400 340", 30, "#ffd34d", 18);
    },
  },
  {
    name: "ribbon",
    accent: { light: "#be2a18", dark: "#ff7a5c" },
    dot: "#e8412c",
    light: ["#ffd9d2", "#c23a2a", "#2a0808"],
    draw(b) {
      b.line(
        "M215 -30C150 60 330 120 300 215S130 260 160 360S260 420 250 470",
        130,
        b.dark ? "#ff5a3c55" : "#f3a7c4",
        34
      );
      b.line("M215 -30C150 60 330 120 300 215S190 280 165 320", 78, "#5a37d8", 22);
      b.line("M300 190C270 260 130 260 160 360S250 400 255 440", 72, "#e8412c", 20);
      b.line("M285 225C240 270 170 270 178 340", 22, "#ffb07a", 12);
    },
  },
  {
    name: "horizon",
    accent: { light: "#0b6b4a", dark: "#6fe8a8" },
    dot: "#12a06a",
    light: ["#e4ffe9", "#3f9a68", "#06231a"],
    draw(b) {
      b.ball(262, 150, 56, b.dark ? "#f4ffd2" : "#f7d98a", 18);
      b.area("M-60 232C60 187 170 207 250 234S380 244 460 204V330H-60Z", "#9fdcb0", 18);
      b.area("M-60 287C40 244 130 244 220 282S360 312 460 262V390H-60Z", "#2fa878", 14);
      b.area("M-60 334C80 304 190 312 270 336S390 358 460 326V440H-60Z", "#0a5f52", 12);
      b.fade(312, 408);
      b.thin("M0 234H390M262 78V52M262 222V248M188 150H162M362 150H336");
      b.ring(262, 150, 60);
    },
  },
  {
    name: "eclipse",
    accent: { light: "#6b2fc4", dark: "#c3a0ff" },
    dot: "#8a4be0",
    light: ["#efe2ff", "#7446c8", "#160a30"],
    draw(b) {
      b.ball(195, 236, 158, b.dark ? "#8a4be066" : "#d9c2f7", 34);
      b.ball(182, 246, 134, "#ff6fb5", 22);
      b.ball(208, 228, 132, "#7a3ce6", 20);
      b.ball(150, 300, 46, "#ffc27a", 22);
      b.ball(204, 232, 104, b.dark ? "#06040c" : "#150b26", 12);
      b.ring(204, 232, 168, 0.4);
    },
  },
  {
    name: "sun",
    accent: { light: "#8a5600", dark: "#ffd05c" },
    dot: "#f3b62a",
    light: ["#fff0c4", "#b38a22", "#261a02"],
    draw(b) {
      b.ball(195, 330, 170, b.dark ? "#ffd05c55" : "#f6dd92", 34);
      b.ball(195, 330, 138, "#f3b62a", 20);
      b.ball(195, 345, 104, "#e8761c", 24);
      for (const [y, height] of [
        [300, 5],
        [326, 9],
        [352, 13],
        [380, 18],
      ])
        b.erase(-20, y, 430, height, 5);
      b.erase(-40, 404, 480, 260, 12);
    },
  },
  {
    name: "swirl",
    accent: { light: "#2f55c4", dark: "#a9c4ff" },
    dot: "#4a6be0",
    light: ["#e2ebff", "#5a78c8", "#0c1636"],
    draw(b) {
      b.line(
        "M-40 330C20 180 170 110 270 190S300 360 200 345S150 250 210 250",
        120,
        b.dark ? "#8fb0ff44" : "#c4d0f2",
        32
      );
      b.line("M-40 330C20 190 130 130 220 160", 78, "#4a6be0", 22);
      b.line("M220 150C310 190 310 290 262 330", 64, "#1f9aa6", 20);
      b.line("M180 132C250 140 280 180 284 230", 34, "#d8e06a", 16);
      b.line("M262 330C210 370 150 330 166 280", 56, "#d8d86a", 20);
      b.line("M166 290C170 250 200 240 222 256", 34, "#4a6be0", 16);
      b.thin("M195 96V396M24 246H366", 0.75);
    },
  },
  {
    name: "petals",
    accent: { light: "#b02468", dark: "#ff9cc8" },
    dot: "#e85a9c",
    light: ["#ffe4ef", "#c8558a", "#2c0a1c"],
    draw(b) {
      const fan = [
        [-172, 250, 44, "#ffc9a8"],
        [-154, 285, 50, "#ff8fa8"],
        [-135, 305, 54, "#e0437f"],
        [-116, 300, 50, "#b8327c"],
        [-97, 270, 44, "#7d2a86"],
      ];
      b.ball(230, 215, 150, b.dark ? "#ff8fc044" : "#ffdbe6", 40);
      for (const [degrees, length, thickness, color] of fan)
        b.petal(362, 366, length / 2 + 14, length / 2, thickness, degrees, color, 14);
      for (const [degrees, length, thickness] of fan)
        b.petal(362, 366, length * 0.66, length * 0.16, thickness * 0.22, degrees, "#fff0e2aa", 11);
    },
  },
  {
    name: "smoke",
    accent: { light: "#2e5563", dark: "#b5dcea" },
    dot: "#6f95a3",
    light: ["#eef6fa", "#7c98a4", "#10191e"],
    draw(b) {
      const ink = b.dark ? "#e6f3f9" : "#141a1d";
      b.line(
        "M420 430C250 420 330 310 220 280S70 190 130 90S150 -10 130 -40",
        96,
        b.mist("#9db6c0"),
        34
      );
      b.line(
        "M400 418C270 400 320 300 214 268S90 190 150 96S176 10 160 -30",
        40,
        b.mist("#54727f"),
        18
      );
      b.line("M390 396C300 370 300 280 236 244S150 176 206 112S250 40 236 -20", 34, ink, 15);
      b.line(
        "M372 372C330 330 330 270 270 226S214 168 258 122S310 70 300 20",
        12,
        b.mist("#54727f"),
        8
      );
      b.line("M352 350C330 310 320 270 286 236", 12, "#ff8a5c", 9);
      b.line("M196 268C130 236 84 196 92 140", 10, ink, 8);
    },
  },
  {
    name: "fold",
    sharp: true,
    accent: { light: "#8a2346", dark: "#ff9d9d" },
    dot: "#a83258",
    light: ["#ffe2dc", "#a84458", "#26080f"],
    draw(b) {
      const pleats = [
        [-96, 104, ["#f7b29c", "#c23a56", "#3d0a24"]],
        [8, 88, ["#ffd2b8", "#d04a5c", "#4a0c2a"]],
        [96, 96, ["#f58f80", "#a82c50", "#2c0619"]],
        [192, 84, ["#ffc6a8", "#cf4a5e", "#4a0c2a"]],
        [276, 100, ["#f08a7c", "#9a2648", "#2c0619"]],
      ];
      for (const [x, width, colors] of pleats) b.pleat(x, width, 132, 346, 68, colors);
      b.thin("M24 398H366", 0.5);
    },
  },
  {
    name: "orbits",
    accent: { light: "#b8390b", dark: "#ffb45c" },
    dot: "#e8501c",
    light: ["#ffe9cc", "#b8641c", "#2a1204"],
    draw(b) {
      for (const [x, y] of [
        [104, 150],
        [232, 130],
        [128, 282],
      ]) {
        b.ball(x, y, 56, b.dark ? "#5b4a3a" : "#b7b1a4", 16);
        b.ball(x + 8, y + 6, 42, b.dark ? "#0c0a08" : "#1a1613", 16);
      }
      b.ball(270, 290, 92, "#ffb45c", 26);
      b.ball(270, 290, 70, "#e8501c", 20);
      b.ball(252, 270, 28, "#ffd9a0", 14);
      b.ring(270, 290, 88);
      b.ring(270, 290, 104, 0.35);
      b.thin("M270 176v-16M270 420v-16M156 290h-10M384 290h-10");
    },
  },
  {
    name: "blocks",
    sharp: true,
    accent: { light: "#b8390b", dark: "#9fd0ff" },
    dot: "#15110e",
    // The shapes glow themselves: no light from the top.
    light: null,
    draw(b) {
      const top =
        "M210 106L252 64Q258 58 266 58H350Q366 58 366 74V176Q366 192 350 192H226Q204 192 204 170V120Q204 112 210 106Z";
      const middle =
        "M120 286L186 216Q196 206 206 216L372 384Q384 398 366 398H234Q224 398 216 390L120 298Q114 292 120 286Z";
      const bottom =
        "M24 372Q24 364 30 358L96 292Q106 284 116 292L206 384Q216 398 200 398H44Q24 398 24 380Z";
      b.shape(
        top,
        [204, 190, 366, 70],
        b.dark ? ["#0a1420", "#2f6fd0", "#e9f7ff"] : ["#d8d2c6", "#15110e", "#2a130a", "#e8501c"],
        () => b.ball(318, 118, 26, b.dark ? "#ffffff" : "#ff5a1f", 12)
      );
      b.shape(
        middle,
        [120, 240, 350, 400],
        b.dark
          ? ["#e9f7ff", "#3a7fe0", "#0a1420", "#a9d4ff"]
          : ["#e6e0d4", "#17120f", "#140e0b", "#e8501c"]
      );
      b.shape(bottom, [60, 290, 90, 400], b.dark ? ["#0d1c30", "#d4ecff"] : ["#e9e3d8", "#e8501c"]);
      b.thin("M24 398V360L204 180V106L262 50M204 192H366M302 192V360M240 278H374");
      for (const radius of [10, 34, 56]) b.ring(302, 278, radius);
      b.dot(302, 278, 3, b.dark ? "#ffffff" : "#e8501c");
    },
  },
];
