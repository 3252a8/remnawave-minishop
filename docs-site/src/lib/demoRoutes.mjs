export const demoUserRoutes = [
  "home",
  // Checkout renders home with plan selection open; it still needs a page so
  // the static demo serves the route.
  "plans",
  "checkout",
  "install",
  "trial",
  "home/surveys",
  "invite",
  "devices",
  "family",
  "support",
  "settings",
  "settings/payments",
  "login",
  "login/password",
];

export const demoAdminRoutes = [
  "stats",
  "users",
  "payments",
  "promos",
  "gifts",
  "family",
  "partners",
  "ads",
  "broadcast",
  "audiences",
  "surveys",
  "logs",
  "support",
  "tariffs",
  "appearance",
  "documents",
  "translations",
  "backups",
  "plugins",
  "settings",
];

export const demoPublicRouteAliases = ["app"];
const demoAdminDetailRoutes = ["admin/settings/menu-buttons"];

export const demoPublicRoutes = [
  ...demoPublicRouteAliases,
  ...demoUserRoutes,
  "emails",
  "admin",
  ...demoAdminRoutes.map((route) => `admin/${route}`),
  ...demoAdminDetailRoutes,
];

export const demoRuntimeRoutes = [
  ...demoUserRoutes,
  "admin",
  ...demoAdminRoutes.map((route) => `admin/${route}`),
  ...demoAdminDetailRoutes,
];
