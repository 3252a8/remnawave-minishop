/**
 * The contact sheet of the set: every picture in both tones as a window shows
 * it, with the shared grain and a tariff name over it.
 */
import { HEIGHT, WIDTH } from "./pictures.mjs";

const GROUND = { light: "#ece8de", dark: "#040606" };
const INK = { light: "#15130f", dark: "#eaf6ff" };

const dataUrl = (body) => `data:image/webp;base64,${body.toString("base64")}`;

export async function contactSheet(browser, { drawn, grain, sheetPath }) {
  const cell = ({ picture, tone, lines, body }) => `
    <figure style="background:${GROUND[tone]};color:${INK[tone]};--ac:${picture.accent[tone]}" class="${tone}">
      <img src="${dataUrl(body)}" alt="">
      <i></i>
      <svg viewBox="0 0 ${WIDTH} ${HEIGHT}">${lines.map(({ d, alpha = 1 }) => `<path d="${d}" opacity="${alpha}"/>`).join("")}</svg>
      <figcaption><b>${picture.name}</b><span>${picture.accent[tone]}</span></figcaption>
    </figure>`;
  const html = `<!doctype html><meta charset="utf-8"><style>
    body{margin:0;padding:24px;background:#8a8780;display:grid;grid-template-columns:repeat(6,${WIDTH * 0.72}px);gap:18px;width:max-content;font:13px Arial}
    figure{margin:0;position:relative;height:${HEIGHT * 0.72}px;border-radius:18px;overflow:hidden;isolation:isolate}
    img{position:absolute;inset:0;width:100%;height:100%}
    svg{position:absolute;inset:0;fill:none;stroke:${INK.light};stroke-width:1}
    .dark svg{stroke:#dff1ff;filter:drop-shadow(0 0 5px #6fb4ff)}
    i{position:absolute;inset:0;background:url(${dataUrl(grain)}) 0 0/96px;mix-blend-mode:overlay;opacity:.7}
    figcaption{position:absolute;left:18px;right:18px;bottom:96px}
    b{font:400 34px/1 "Palatino Linotype",Georgia,serif;display:block}
    .dark b{text-shadow:0 0 14px color-mix(in srgb,var(--ac) 85%,transparent)}
    span{color:var(--ac);font-weight:700}
  </style>${drawn.map(cell).join("")}`;
  const page = await browser.newPage({ viewport: { width: 1860, height: 900 } });
  await page.setContent(html);
  await page.evaluate("Promise.all([...document.images].map((image) => image.decode()))");
  await page.screenshot({ path: sheetPath, fullPage: true });
  await page.close();
}

/** The screen pictures as a phone (390x844) and a computer (1440x900) crop them. */
export async function screenSheet(browser, { drawn, sheetPath }) {
  const page = await browser.newPage({ viewport: { width: 1816, height: 900 } });
  const cell = (width, height) => (picture) =>
    `<figure style="width:${width}px;height:${height}px;background-image:url(${dataUrl(picture.body)})" class="${picture.tone}"><b>${picture.name}</b></figure>`;
  const rows = ["dark", "light"].flatMap((tone) => {
    const tones = drawn.filter((picture) => picture.tone === tone);
    return [tones.map(cell(144, 312)), tones.map(cell(294, 184))];
  });
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    body{margin:0;padding:8px;background:#777;font:12px Arial}
    div{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
    figure{margin:0;position:relative;background:center/cover no-repeat}
    b{position:absolute;left:6px;top:6px;color:#111;font-weight:400}
    .dark b{color:#fff}
  </style>${rows.map((row) => `<div>${row.join("")}</div>`).join("")}`);
  await page.waitForLoadState("load");
  await page.screenshot({ path: sheetPath, fullPage: true });
  await page.close();
}
