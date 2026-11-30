import { expect, type Locator } from "@playwright/test";

export async function expectSubscriptionAlignment(banner: Locator) {
  const icon = banner.locator(".announcement-icon");
  await expect(icon).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await expect
    .poll(() =>
      banner.evaluate((el) => {
        const home = el.closest(".home-bottom");
        const status = home?.querySelector(".sub-status-icon, .compact-status-icon");
        const statusCopy = home?.querySelector(".sub-status-main, .compact-status-copy");
        const mark =
          el.querySelector(".announcement-icon img") ?? el.querySelector(".announcement-icon > *");
        const copy = el.querySelector(".copy > strong");
        if (!status || !statusCopy || !mark || !copy) return Infinity;
        const reference = status.getBoundingClientRect();
        const glyph = mark.getBoundingClientRect();
        const text = copy.getBoundingClientRect();
        return Math.max(
          Math.abs(glyph.x + glyph.width / 2 - reference.x - reference.width / 2),
          Math.abs(glyph.width - reference.width),
          Math.abs(glyph.y - text.y),
          Math.abs(text.x - statusCopy.getBoundingClientRect().x - 8)
        );
      })
    )
    .toBeLessThan(1);
}
