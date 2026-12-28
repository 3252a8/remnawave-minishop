import {
  ArrowDownUp,
  CalendarDays,
  Coins,
  CreditCard,
  FileText,
  GalleryHorizontal,
  Gauge,
  Gift,
  Minus,
  Plus,
  RectangleEllipsis,
  RefreshCw,
  Repeat2,
  Scale,
  Send,
  ShoppingCart,
  Palette,
  Sliders,
  TextAlignStart,
  Ticket,
  Type,
  Wallet,
  WalletCards,
} from "$components/ui/icons.js";
import type { CheckoutBlockType } from "$lib/checkout/layout";
import type { CheckoutEditorStep } from "$lib/admin/checkoutScreens";

/** One icon for a part of the window, in the order and in the look alike. */
export const BLOCK_ICONS: Record<CheckoutBlockType, typeof Plus> = {
  header: TextAlignStart,
  description: FileText,
  text: Type,
  tariffs: GalleryHorizontal,
  limits: Gauge,
  periods: CalendarDays,
  compare: Scale,
  strategy: ArrowDownUp,
  addons: Plus,
  amount: Coins,
  delivery: Send,
  promo: Ticket,
  balance: Wallet,
  methods: CreditCard,
  summary: RectangleEllipsis,
  divider: Minus,
};

export const STEP_ICONS: Record<CheckoutEditorStep, typeof Plus> = {
  template: Sliders,
  style: Palette,
  first_purchase: ShoppingCart,
  renewal: RefreshCw,
  tariff_change: Repeat2,
  addon: Plus,
  balance_topup: WalletCards,
  gift: Gift,
};
