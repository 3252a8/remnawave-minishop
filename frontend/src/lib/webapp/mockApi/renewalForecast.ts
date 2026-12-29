export function mockRenewalForecast() {
  const now = new Date();
  const month = (offset: number) =>
    new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + offset, 1))
      .toISOString()
      .slice(0, 10);
  return {
    as_of: now.toISOString(),
    currency: "RUB",
    unknown: 2,
    other_currency: 3,
    rolling: [
      { days: 30, external: "30400" },
      { days: 90, external: "91700" },
    ],
    history: [
      { month: month(-1), expected: "24600", received: "29150" },
      { month: month(-2), expected: "22900", received: "21480" },
      { month: month(-3), expected: "19300", received: "22710" },
    ],
    months: [
      {
        month: month(0),
        automatic: "5400",
        manual: "3200",
        balance: "500",
        external: "8600",
        received: "19700",
        total: "28300",
        fees: "2120",
      },
      {
        month: month(1),
        automatic: "21500",
        manual: "9800",
        balance: "1500",
        external: "31300",
        received: "0",
        total: "31300",
        fees: "2350",
      },
    ],
  };
}
