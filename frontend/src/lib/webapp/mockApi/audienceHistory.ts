export function mockAudienceHistory(total: number) {
  const now = new Date();
  return Array.from({ length: 45 }, (_, i) => {
    const day = new Date(now);
    day.setUTCDate(now.getUTCDate() - (44 - i));
    const count = Math.max(0, total - Math.round((44 - i) * 0.7 + Math.sin(i) * 2));
    const paid = Math.floor(count * 0.72);
    const trial = Math.floor(count * 0.12);
    return {
      date: day.toISOString().slice(0, 10),
      total: count,
      paid,
      trial,
      free: count - paid - trial,
    };
  });
}
