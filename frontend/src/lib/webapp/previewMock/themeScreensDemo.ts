/**
 * The demo's states for the views of the cabinet's screens a theme arranges (`?mock=`):
 * a large, a reached and no limit of devices, more places to buy; and the activity of the
 * demo's devices.
 */
import { DEV_MOCK } from "./devMock";

type DemoDevice = Record<string, unknown>;

const HOUR = 3600_000;

/** When each demo device last fetched the subscription, hours ago; the last one has no data. */
const ACTIVITY_HOURS: readonly (number | null)[] = [1, 72, null];

/** What the panel tells of them besides: the type, and one renamed device with its model. */
const DETAILS: readonly DemoDevice[] = [
  { device_type: "phone" },
  { device_type: "laptop" },
  { device_type: "phone", default_name: "Pixel 9" },
];

function withDetails<D extends DemoDevice>(device: D, index: number): D {
  if (device.device_type || !DETAILS[index]) return device;
  const details = DETAILS[index];
  return details.default_name && !device.custom_name
    ? { ...device, ...details, custom_name: device.display_name }
    : { ...device, device_type: details.device_type };
}

const pad = (value: number) => String(value).padStart(2, "0");

/** As the server writes `last_connected_at_text`, in UTC: dd.mm.yyyy hh:mm. */
function dateText(at: Date): string {
  return `${pad(at.getUTCDate())}.${pad(at.getUTCMonth() + 1)}.${at.getUTCFullYear()} ${pad(
    at.getUTCHours()
  )}:${pad(at.getUTCMinutes())}`;
}

/**
 * The demo's devices with when they last fetched the subscription: an hour ago, three days
 * ago, and one without the data — every group of «Activity» has a device.
 */
export function withDemoActivity<D extends DemoDevice>(devices: readonly D[]): D[] {
  const now = Date.now();
  return devices.map(withDetails).map((device, index) => {
    const hours = ACTIVITY_HOURS[index];
    if (hours === null || hours === undefined || device.last_connected_at) return device;
    const at = new Date(now - hours * HOUR);
    return { ...device, last_connected_at: at.toISOString(), last_connected_at_text: dateText(at) };
  });
}

/** Applies a state of the screens' views; false when the mode is not one of them. */
export function applyThemeScreensDemo(mode: string): boolean {
  const devices = (DEV_MOCK.data.devices || {}) as Record<string, unknown>;
  const limits: Record<string, number> = {
    "devices-many": 30,
    "devices-topup": 5,
    "devices-full": Array.isArray(devices.devices) ? devices.devices.length : 0,
    "devices-unlimited": 0,
  };
  if (Object.hasOwn(limits, mode)) {
    const max = limits[mode];
    DEV_MOCK.data.devices = {
      ...devices,
      max_devices: max,
      max_devices_label: max ? String(max) : "∞",
    };
    const subscription = DEV_MOCK.data.subscription as Record<string, unknown> | undefined;
    if (subscription) {
      subscription.max_devices = max;
      if (mode === "devices-topup") subscription.can_topup_devices = true;
    }
    return true;
  }
  return false;
}
