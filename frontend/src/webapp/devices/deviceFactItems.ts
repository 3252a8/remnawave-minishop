/** The fields of a device (`lib/webapp/deviceFields.ts`) as facts with their icons. */
import type { Fact } from "$components/patterns/webapp/index.js";
import {
  AppWindow,
  CalendarDays,
  Clock,
  Cpu,
  Fingerprint,
  Smartphone,
  Tag,
} from "$components/ui/icons.js";
import type { DeviceField } from "$lib/theme/devicesParams";
import type { DeviceFact } from "$lib/webapp/deviceFields";

const ICONS: Record<DeviceField, Fact["icon"]> = {
  last_active: Clock,
  client: AppWindow,
  platform: Cpu,
  model: Tag,
  type: Smartphone,
  created: CalendarDays,
  hwid: Fingerprint,
};

/** `idle`: the device is the one to take off a full list, its time stands out. */
export function deviceFactItems(facts: readonly DeviceFact[], idle = false): Fact[] {
  return facts.map(({ field, text, label }) => ({
    icon: ICONS[field],
    text,
    label: label || undefined,
    tone: idle && field === "last_active" ? "warn" : undefined,
  }));
}
