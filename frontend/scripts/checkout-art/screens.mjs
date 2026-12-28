/**
 * The same twelve pictures drawn for a whole screen: the background of a theme
 * (`style.background`, fit «cover»). The purchase ones (`pictures.mjs`) are transparent
 * and trail off where a window's text starts, so on a screen they left its lower half
 * bare. These are opaque, their ground is of the picture's own colours, and the shapes
 * run on to every edge.
 *
 * One square canvas serves both crops: a phone sees the full height of the middle
 * 460 units (x 270-730), a computer the full width of the middle 560-620 (y 190-810).
 * What makes the picture lies where they cross; what fills a computer's sides or a phone's
 * top and bottom lies outside it.
 *
 * Text lies right on it between the cards: the dark tone stays deep and the light one
 * pale, most of all at the top, under the logo. `veil` is how much of the ground's colour
 * lies over the shapes at the top, in the middle and at the bottom. On a computer the logo
 * stands at y 300-400 of the canvas: the brightest shapes keep away from there too. `encode` is for the two
 * with hard edges: more pixels, and less quality to keep them light.
 */

export const SCREEN_SIZE = 1000;

/** Every `draw` runs in the page as source: it knows only its brush (`brush.mjs`). */
export const SCREENS = [
  {
    name: "sphere",
    ground: { dark: ["#05211d", "#0b3a35", "#041613"], light: ["#eefaf4", "#dcf3ea", "#e9f6ee"] },
    veil: { dark: [0.55, 0.22, 0.3], light: [0.6, 0.4, 0.4] },
    draw(b) {
      const planet = (x, y, size) =>
        b.place(x, y, size, 0, () => {
          b.ball(-20, 14, 135, "#f4d75a", 26 * size);
          b.ball(-32, -12, 118, "#b9d27a", 30 * size);
          b.ball(2, -4, 113, "#1f9aa6", 26 * size);
          b.ball(60, -4, 74, b.dark ? "#063038" : "#0f6a78", 34 * size);
        });
      b.ball(500, 480, 420, b.dark ? "#1f9aa644" : "#a9e2d8", 110);
      planet(492, 470, 1.66);
      planet(845, 270, 0.62);
      planet(120, 720, 0.95);
      planet(640, 930, 0.8);
    },
  },
  {
    name: "wave",
    ground: { dark: ["#061433", "#0a1f52", "#040c22"], light: ["#f0f6ff", "#dfebfd", "#ecf3fe"] },
    veil: { dark: [0.5, 0.15, 0.25], light: [0.62, 0.42, 0.42] },
    draw(b) {
      const crest = (dx, dy, size, warm) =>
        b.place(dx, dy, size, 0, () => {
          const main = "M-160 130C80 60 260 170 400 350S640 480 760 540S940 720 1160 960";
          b.line(main, 270, b.dark ? "#3f7dff55" : "#8fb8ee", 60);
          b.line(main, 170, "#1c5be0", 40);
          b.line("M-160 150C80 80 250 180 385 355S560 480 650 510", 92, "#0a1a96", 34);
          if (!warm) return;
          b.line("M560 455C690 500 790 600 1010 850", 104, "#ff9c2e", 38);
          b.line("M590 505C700 550 780 650 940 830", 42, "#e8412c", 24);
          b.line("M660 455C760 500 840 590 960 720", 40, "#ffd34d", 28);
        });
      crest(340, -330, 1, false);
      crest(-60, 60, 1, true);
      crest(-330, 470, 1, true);
    },
  },
  {
    name: "ribbon",
    ground: { dark: ["#200707", "#3a0d10", "#170509"], light: ["#fff3f0", "#fde5e2", "#fdf0f2"] },
    veil: { dark: [0.45, 0.12, 0.22], light: [0.6, 0.4, 0.4] },
    draw(b) {
      const band = (x, y, size, turn) =>
        b.place(x, y, size, turn, () => {
          b.line(
            "M80 -640C-90 -400 250 -300 150 -90S-190 40 -120 240S140 420 90 640",
            210,
            b.dark ? "#ff5a3c44" : "#f3a7c4",
            60
          );
          b.line("M80 -640C-90 -400 250 -300 150 -90S-60 60 -110 130", 120, "#5a37d8", 34);
          b.line("M160 -140C100 10 -180 40 -120 240S140 420 90 640", 112, "#e8412c", 32);
          b.line("M130 -80C50 30 -110 60 -92 190", 34, "#ffb07a", 18);
          b.line("M-90 280C-40 380 110 420 88 560", 30, "#ff8a5c", 18);
        });
      band(905, 560, 0.95, 14);
      band(110, 420, 0.95, 188);
      band(500, 480, 1, 0);
    },
  },
  {
    name: "horizon",
    ground: { dark: ["#06231a", "#1c5a40", "#04140f"], light: ["#f1fbf1", "#e2f5e6", "#d8efe2"] },
    veil: { dark: [0.4, 0.1, 0.12], light: [0.5, 0.38, 0.34] },
    draw(b) {
      b.ball(690, 290, 190, b.dark ? "#b8e88a33" : "#fdeec2", 70);
      b.ball(694, 292, 62, b.dark ? "#cfdca0" : "#f7d98a", 16);
      const hills = [
        [395, b.dark ? "#418a68" : "#b9e6c4", 26],
        [500, b.dark ? "#2f8463" : "#8fd6b0", 22],
        [600, b.dark ? "#1c6f52" : "#66c69c", 20],
        [705, b.dark ? "#0e5f4c" : "#4fb392", 18],
        [810, b.dark ? "#08463b" : "#6cc4a6", 16],
        [910, b.dark ? "#052e27" : "#95d8bf", 16],
      ];
      hills.forEach(([y, color, blur], index) => {
        const lift = index % 2 ? -1 : 1;
        const swell = 46 * lift;
        b.area(
          `M-100 ${y + swell}C60 ${y - swell} 190 ${y - swell} 330 ${y}S600 ${y + swell} 740 ${y - swell / 3}S960 ${y - swell} 1100 ${y}V1100H-100Z`,
          color,
          blur
        );
      });
    },
  },
  {
    name: "eclipse",
    ground: { dark: ["#120824", "#2a1257", "#0c0519"], light: ["#f7f1ff", "#eadfff", "#f6ecfb"] },
    veil: { dark: [0.45, 0.14, 0.25], light: [0.55, 0.36, 0.38] },
    draw(b) {
      b.ball(500, 480, 400, b.dark ? "#7a3ce655" : "#cfb4f7", 110);
      b.ball(180, 860, 170, b.dark ? "#ff6fb533" : "#ffd0e6", 90);
      b.ball(850, 130, 190, b.dark ? "#5a37d855" : "#cdbcf8", 90);
      b.ball(560, 960, 190, b.dark ? "#ff6fb544" : "#ffc9e2", 90);
      // Rings of light that spread to the edges.
      for (const [radius, alpha] of [
        [310, "44"],
        [395, "2e"],
        [500, "20"],
      ])
        b.line(
          `M${510 - radius} 474a${radius} ${radius} 0 1 0 ${2 * radius} 0a${radius} ${radius} 0 1 0 ${-2 * radius} 0`,
          14,
          `${b.dark ? "#b79aff" : "#9a6ff0"}${alpha}`,
          10
        );
      b.ball(480, 496, 236, "#ff6fb5", 36);
      b.ball(520, 468, 232, "#7a3ce6", 34);
      b.ball(420, 610, 80, "#ffc27a", 40);
      b.ball(510, 474, 184, b.dark ? "#06040c" : "#efe4ff", 20);
    },
  },
  {
    name: "sun",
    ground: { dark: ["#1f1402", "#5c3f0c", "#150d02"], light: ["#fffaea", "#fdf0cb", "#fdf3da"] },
    veil: { dark: [0.45, 0.14, 0.2], light: [0.55, 0.36, 0.38] },
    draw(b) {
      b.ball(500, 610, 380, b.dark ? "#ffd05c3a" : "#f9dd90", 100);
      b.area("M255 640A245 245 0 0 1 745 640Z", "#f3b62a", 18);
      b.area("M320 640A180 180 0 0 1 680 640Z", "#e8761c", 34);
      // The light on the water: strips that part, grow thinner and wider down to the edge.
      const strips = [
        [660, 28, 250],
        [698, 25, 232],
        [735, 22, 206],
        [772, 20, 232],
        [810, 17, 190],
        [850, 15, 246],
        [890, 13, 206],
        [930, 11, 276],
        [970, 9, 234],
      ];
      // Glints rather than bars: an ellipse tapers to its ends.
      for (const [y, thickness, half] of strips) {
        b.petal(500, y, 0, half * 1.12, thickness * 0.62, 0, "#f3b62a", 6);
        b.petal(500, y, 0, half * 0.66, thickness * 0.5, 0, "#e8761c", 9);
      }
      for (const [y, x, half] of [
        [690, 90, 80],
        [722, 910, 100],
        [768, 130, 110],
        [800, 880, 90],
      ])
        b.petal(x, y, 0, half, 7, 0, "#f3b62a99", 5);
    },
  },
  {
    name: "swirl",
    ground: { dark: ["#0a1330", "#1a2c66", "#070d22"], light: ["#f2f6ff", "#e1e9fd", "#eef3fd"] },
    veil: { dark: [0.45, 0.14, 0.22], light: [0.58, 0.4, 0.4] },
    draw(b) {
      b.line(
        "M-120 1000C-60 420 240 130 610 240S800 790 490 780S300 480 520 470",
        260,
        b.dark ? "#8fb0ff33" : "#c4d0f2",
        66
      );
      b.line("M1120 -40C940 -60 800 20 760 120", 170, "#4a6be0", 50);
      b.line("M-120 1000C-60 430 160 160 480 190", 150, "#4a6be0", 44);
      b.line("M480 190C740 210 780 540 640 700", 130, "#1f9aa6", 38);
      b.line("M430 190C590 180 700 290 704 440", 58, b.dark ? "#93a552" : "#d8e06a", 28);
      b.line("M650 690C520 800 350 730 400 560", 116, "#d8d86a", 38);
      b.line("M398 590C400 490 470 450 540 490", 74, "#4a6be0", 30);
      b.line("M300 1120C520 1000 860 1020 1120 640", 150, "#1f9aa6", 50);
      b.line("M420 1100C600 1000 860 980 1060 760", 44, "#d8e06a", 28);
    },
  },
  {
    name: "petals",
    ground: { dark: ["#250818", "#4d1233", "#1c0613"], light: ["#fff4f8", "#fde3ed", "#fdeef2"] },
    veil: { dark: [0.5, 0.16, 0.2], light: [0.6, 0.42, 0.4] },
    draw(b) {
      const fan = [
        [-192, "#ff9d9f"],
        [-176, "#ff8fa8"],
        [-160, "#ff8fa8"],
        [-142, "#f0628f"],
        [-124, "#e0437f"],
        [-106, "#b8327c"],
        [-88, "#8f2d84"],
        [-70, "#7d2a86"],
        [-52, "#b8327c"],
        [-34, "#e0437f"],
        [-17, "#f0628f"],
        [0, "#ff8fa8"],
      ];
      b.ball(600, 760, 440, b.dark ? "#ff8fc033" : "#ffd3e2", 100);
      for (const [degrees, color] of fan) b.petal(600, 1010, 430, 400, 86, degrees, color, 20);
      for (const [degrees] of fan) b.petal(600, 1010, 560, 150, 16, degrees, "#fff0e288", 16);
    },
  },
  {
    name: "smoke",
    ground: { dark: ["#0c1418", "#1f2f37", "#090f12"], light: ["#f5f9fb", "#e4edf1", "#eef4f6"] },
    veil: { dark: [0.5, 0.25, 0.3], light: [0.6, 0.42, 0.42] },
    draw(b) {
      const ink = b.dark ? "#d5e6ee" : "#4f7080";
      const plume = (x, y, size, turn) =>
        b.place(x, y, size, turn, () => {
          const main = "M150 700C-60 560 210 420 60 220S-170 20 -40 -170S60 -420 -30 -700";
          b.line(main, 210, b.dark ? "#9db6c066" : "#a9c6d2", 62);
          b.line(main, 88, b.dark ? "#54727fcc" : "#6d95a6", 34);
          b.line("M140 700C-20 540 190 380 70 200S-110 40 10 -150S90 -440 0 -700", 58, ink, 26);
          b.line(
            "M210 640C40 480 240 330 130 150S20 -20 90 -170S150 -330 100 -480",
            20,
            "#54727f",
            13
          );
          b.line("M180 520C100 400 200 300 150 190", 20, "#ff8a5c", 14);
          b.line("M-60 180C-170 100 -210 0 -170 -120", 18, ink, 13);
        });
      plume(870, 700, 1.1, 12);
      plume(150, 250, 1.1, 8);
      plume(500, 500, 1, 0);
    },
  },
  {
    name: "fold",
    encode: { scale: 1.3, quality: 84 },
    ground: { dark: ["#26080f", "#3d0a24", "#1c050d"], light: ["#fff1ec", "#fbdcd6", "#fbe8e4"] },
    veil: { dark: [0.66, 0.38, 0.46], light: [0.6, 0.42, 0.45] },
    draw(b) {
      // The deep end of a fold turns to grey mud under the light veil: there it stays red.
      const colors = [
        ["#f7b29c", "#c23a56", b.dark ? "#3d0a24" : "#a02a4c"],
        ["#ffd2b8", "#d04a5c", b.dark ? "#4a0c2a" : "#ac3050"],
        ["#f58f80", "#a82c50", b.dark ? "#2c0619" : "#8e2446"],
        ["#ffc6a8", "#cf4a5e", b.dark ? "#4a0c2a" : "#ac3050"],
        ["#f08a7c", b.dark ? "#9a2648" : "#b23552", b.dark ? "#2c0619" : "#8e2446"],
      ];
      const widths = [96, 88, 104, 90, 78, 96, 82, 104, 88, 112, 92, 78, 106, 86, 98];
      let x = -430;
      widths.forEach((width, index) => {
        // Far beyond both edges: the strip fades out at its ends (`pleat`).
        b.pleat(x, width + 4, -720, 2000, 560, colors[index % colors.length]);
        x += width;
      });
    },
  },
  {
    name: "orbits",
    ground: { dark: ["#1e0d03", "#4a2208", "#150902"], light: ["#fff7ec", "#fcebd4", "#fdf2e4"] },
    veil: { dark: [0.4, 0.12, 0.2], light: [0.55, 0.36, 0.36] },
    draw(b) {
      const stone = (x, y, size) => {
        b.ball(x, y, 56 * size, b.dark ? "#6d5642" : "#cfc3b0", 16 * size);
        b.ball(x + 8 * size, y + 6 * size, 42 * size, b.dark ? "#0c0a08" : "#7a6c5e", 16 * size);
      };
      const ember = (x, y, size) => {
        b.ball(x, y, 92 * size, "#ffb45c", 26 * size);
        b.ball(x, y, 70 * size, "#e8501c", 20 * size);
        b.ball(x - 18 * size, y - 20 * size, 28 * size, "#ffd9a0", 14 * size);
      };
      b.ball(560, 560, 380, b.dark ? "#e8501c2a" : "#ffd9ac", 110);
      for (const [radius, alpha] of [
        [225, "66"],
        [330, "44"],
        [455, "33"],
      ])
        b.line(
          `M${575 - radius} 560a${radius} ${radius} 0 1 0 ${2 * radius} 0a${radius} ${radius} 0 1 0 ${-2 * radius} 0`,
          3,
          `${b.dark ? "#ffb45c" : "#c8641c"}${alpha}`,
          1.5
        );
      stone(385, 330, 1.35);
      stone(625, 285, 1.35);
      stone(375, 640, 1.2);
      stone(140, 500, 1.6);
      stone(880, 400, 1.7);
      stone(860, 760, 1.1);
      stone(650, 900, 1.35);
      stone(470, 60, 1);
      ember(575, 560, 1.55);
      ember(170, 780, 0.8);
      ember(370, 880, 0.55);
      ember(130, 240, 0.5);
    },
  },
  {
    name: "blocks",
    encode: { scale: 1.7, quality: 87 },
    ground: { dark: ["#050a12", "#0a1626", "#04080e"], light: ["#faf7f2", "#f1ebe1", "#f6f1e9"] },
    veil: { dark: [0.4, 0.15, 0.2], light: [0.5, 0.3, 0.3] },
    draw(b) {
      const top =
        "M210 106L252 64Q258 58 266 58H350Q366 58 366 74V176Q366 192 350 192H226Q204 192 204 170V120Q204 112 210 106Z";
      const middle =
        "M120 286L186 216Q196 206 206 216L372 384Q384 398 366 398H234Q224 398 216 390L120 298Q114 292 120 286Z";
      const bottom =
        "M24 372Q24 364 30 358L96 292Q106 284 116 292L206 384Q216 398 200 398H44Q24 398 24 380Z";
      const lamp = () =>
        b.shape(
          top,
          [204, 190, 366, 70],
          b.dark ? ["#0a1420", "#2f6fd0", "#bfe0ff"] : ["#e4ddd0", "#b3a593", "#c98a66", "#e8501c"],
          () => b.ball(318, 118, 26, b.dark ? "#cfe8ff" : "#ff5a1f", 18)
        );
      const slab = () =>
        b.shape(
          middle,
          [120, 240, 350, 400],
          b.dark
            ? ["#bfe0ff", "#3a7fe0", "#0a1420", "#7fb2e6"]
            : ["#efe9de", "#a89a89", "#94867a", "#e8501c"]
        );
      const wedge = () =>
        b.shape(
          bottom,
          [60, 290, 90, 400],
          b.dark ? ["#0d1c30", "#a9cdee"] : ["#efe9de", "#e8501c"]
        );
      /** A piece laid by its own centre. */
      const lay = (piece, [centerX, centerY], x, y, size, turn = 0) =>
        b.place(x, y, size, turn, () => b.place(-centerX, -centerY, 1, 0, piece));
      const [LAMP, SLAB, WEDGE] = [
        [285, 125],
        [250, 305],
        [115, 345],
      ];
      // The far row, in the haze of the ground.
      lay(slab, SLAB, 250, 800, 2.3);
      lay(slab, SLAB, 800, 820, 2.5);
      lay(lamp, LAMP, 150, 330, 1.5);
      lay(slab, SLAB, 540, 250, 1.7);
      lay(lamp, LAMP, 420, 90, 1.2);
      const haze = b.dark ? "#081322" : "#f5f0e7";
      b.wash([
        [0, `${haze}c0`],
        [1, `${haze}a0`],
      ]);
      lay(lamp, LAMP, 805, 345, 1.45);
      lay(slab, SLAB, 535, 590, 1.45);
      lay(wedge, WEDGE, 335, 655, 1.45);
      lay(lamp, LAMP, 900, 620, 1.15, 180);
      lay(wedge, WEDGE, 120, 610, 1.1);
      lay(slab, SLAB, 340, 930, 1.3);
      lay(lamp, LAMP, 640, 900, 1.3, 180);
    },
  },
];
