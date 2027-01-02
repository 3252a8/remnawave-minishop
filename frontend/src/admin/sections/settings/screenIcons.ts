import {
  CreditCard,
  Database,
  Handshake,
  LifeBuoy,
  List,
  LockKeyhole,
  Megaphone,
  Plug,
  Server,
  Shield,
  ShoppingCart,
} from "$components/ui/icons.js";
import type { SettingsScreenId } from "$lib/admin/settingsScreens";
import type { BuilderRailIcon } from "../../builder/railIcon";

export const SCREEN_ICONS: Record<SettingsScreenId, BuilderRailIcon> = {
  general: ShoppingCart,
  payments: CreditCard,
  "login-methods": LockKeyhole,
  connection: Plug,
  notifications: Megaphone,
  support: LifeBuoy,
  programs: Handshake,
  menu: List,
  remnawave: Server,
  access: Shield,
  data: Database,
};
