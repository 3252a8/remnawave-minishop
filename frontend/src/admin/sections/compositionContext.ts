import { createContext } from "svelte";
import type { AdminSectionComponentProps } from "./extensionTypes";

export type AdminCompositionContext = AdminSectionComponentProps;

const [read, provideAdminComposition, has] = createContext<AdminCompositionContext>();
export { provideAdminComposition };

export function getAdminComposition(): AdminCompositionContext | undefined {
  return has() ? read() : undefined;
}
