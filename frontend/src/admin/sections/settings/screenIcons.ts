import {
  Activity,
  CreditCard,
  Database,
  Handshake,
  History,
  LifeBuoy,
  LockKeyhole,
  Mail,
  Megaphone,
  Menu,
  Plug,
  Send,
  Server,
  Shield,
  ShoppingCart,
  Users,
} from "$components/ui/icons.js";
import type { SettingsScreenId } from "$lib/admin/settingsLayout";
import type { BuilderRailIcon } from "../../builder/railIcon";

export const SCREEN_ICONS: Record<SettingsScreenId, BuilderRailIcon> = {
  general: ShoppingCart,
  payments: CreditCard,
  "login-methods": LockKeyhole,
  connection: Plug,
  notifications: Megaphone,
  support: LifeBuoy,
  programs: Handshake,
  bot: Send,
  "menu-buttons": Menu,
  journal: History,
  remnawave: Server,
  email: Mail,
  operation: Activity,
  protection: Shield,
  access: Users,
  data: Database,
};
