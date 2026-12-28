/**
 * The parameters of the blocks of «Devices» in the theme editor: what each control writes
 * in `params` of «Places» and «Devices» (`lib/theme/devicesParams.ts`). The core's own
 * value is written as none.
 */
import { sameValue } from "$lib/builder/draft";
import { setKey } from "$lib/builder/edits";
import type { BuilderDevicesBlock, BuilderScreenBlock, ThemeBuilder } from "$lib/theme/builder";
import { changed, moved, type CompositionBlock } from "$lib/theme/composition";
import {
  DEVICE_ACTIONS,
  DEVICE_FIELDS,
  type BuilderDeviceField,
  type BuilderDevicesParams,
  type DeviceAction,
  type DeviceField,
  type StatusState,
} from "$lib/theme/devicesParams";
import type { DevicesBlock } from "$lib/theme/screensComposition";
import { coreDeviceFields, type DevicesListView } from "$lib/webapp/deviceFields";
import type { PreviewCustomerState } from "$lib/webapp/previewCustomer";
import { screenBlocksOf, withScreenBlocks, type ScreenList } from "./themeScreenEditor";

const blockOf = (builder: ThemeBuilder, list: ScreenList, type: DevicesBlock) =>
  screenBlocksOf(builder, "devices", list).find((block) => block.type === type) as
    BuilderDevicesBlock | undefined;

export function devicesParamsOf(
  builder: ThemeBuilder,
  list: ScreenList,
  type: DevicesBlock
): BuilderDevicesParams {
  return blockOf(builder, list, type)?.params || {};
}

export function devicesVariantOf(
  builder: ThemeBuilder,
  list: ScreenList,
  type: DevicesBlock
): string | undefined {
  return blockOf(builder, list, type)?.variant;
}

/** One parameter set by its dotted path (`status.form`); `undefined` for the core's own. */
export function withDevicesParam(
  builder: ThemeBuilder,
  list: ScreenList,
  type: DevicesBlock,
  path: string,
  value: unknown
): ThemeBuilder {
  const params = setKey(devicesParamsOf(builder, list, type), path, value);
  return withScreenBlocks(
    builder,
    "devices",
    list,
    (blocks) =>
      changed<CompositionBlock>(blocks, type, {
        params: Object.keys(params).length ? params : undefined,
      }) as BuilderScreenBlock[]
  );
}

/**
 * The fields of a device for the editor, in order: the theme's own, else what the view
 * shows in the core; the ones not named follow hidden.
 */
export function deviceFieldRows(
  params: BuilderDevicesParams,
  view: DevicesListView
): BuilderDeviceField[] {
  const own = params.fields ?? coreDeviceFields(view).map((type) => ({ type }));
  const named = own.map((field) => field.type);
  return [
    ...own,
    ...DEVICE_FIELDS.filter((type) => !named.includes(type)).map((type) => ({
      type,
      hidden: true,
    })),
  ];
}

export function movedField(
  rows: readonly BuilderDeviceField[],
  from: number,
  to: number
): BuilderDeviceField[] {
  return moved(rows, from, to);
}

export function toggledField(
  rows: readonly BuilderDeviceField[],
  type: DeviceField
): BuilderDeviceField[] {
  const row = rows.find((item) => item.type === type);
  return changed(rows, type, { hidden: !row?.hidden });
}

/** The fields to write: none once they are as the view shows them in the core. */
export function writtenFields(
  rows: BuilderDeviceField[],
  view: DevicesListView
): BuilderDeviceField[] | undefined {
  return sameValue(rows, deviceFieldRows({}, view)) ? undefined : rows;
}

/** The actions on a card with one put on it or taken off; all of them is the core's own. */
export function toggledAction(
  params: BuilderDevicesParams,
  action: DeviceAction,
  on: boolean
): DeviceAction[] | undefined {
  const own = params.actions ?? DEVICE_ACTIONS;
  const next = DEVICE_ACTIONS.filter((item) => (item === action ? on : own.includes(item)));
  return next.length === DEVICE_ACTIONS.length ? undefined : next;
}

/** The customer of the preview that shows a state of the status; the demo's has free places. */
export const STATUS_PREVIEW: Record<StatusState, PreviewCustomerState> = {
  available: "",
  reached: "devices_reached",
  unlimited: "devices_unlimited",
};
