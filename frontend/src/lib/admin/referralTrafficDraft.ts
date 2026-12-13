type Row = Record<string, unknown>;

export const rewardRoles = ["inviter", "referee"] as const;
type Role = (typeof rewardRoles)[number];

function record(value: unknown): Row {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Row) : {};
}

export function readReferralTraffic(tariff: Row, period: number): Record<string, string | number> {
  const fields: Record<string, string | number> = {};
  for (const role of rewardRoles) {
    const config = record(record(tariff[`referral_traffic_${role}`])[String(period)]);
    for (const name of ["regular_gb", "premium_gb"]) {
      fields[`${role}_${name}`] = Number(config[name]) || "";
    }
    fields[`${role}_traffic_mode`] = config.permanent ? "permanent" : "carry";
  }
  return fields;
}

export function writeReferralTraffic(rows: Row[], role: Role): Row {
  const result: Row = {};
  for (const row of rows) {
    const regular = Number(row[`${role}_regular_gb`] || 0);
    const premium = Number(row[`${role}_premium_gb`] || 0);
    if (regular || premium)
      result[String(row.duration_days)] = {
        regular_gb: regular,
        premium_gb: premium,
        permanent: row[`${role}_traffic_mode`] === "permanent",
      };
  }
  return result;
}
