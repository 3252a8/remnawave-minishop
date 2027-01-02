import { builtApiPath } from "./publicApi";

export function buildAdminUserSubscriptionSuspensionPath(userId: number | string) {
  return builtApiPath<"/api/admin/users/{user_id}/subscription-suspension">(
    `/admin/users/${encodeURIComponent(String(userId))}/subscription-suspension`
  );
}

export function buildAdminUserFamilyPath(userId: number | string) {
  return builtApiPath<"/api/admin/users/{user_id}/family">(
    `/admin/users/${encodeURIComponent(String(userId))}/family`
  );
}

export function buildAdminUserFamilyClosePath(userId: number | string, memberId: number) {
  return builtApiPath<"/api/admin/users/{user_id}/family/{member_id}/close">(
    `/admin/users/${encodeURIComponent(String(userId))}/family/${memberId}/close`
  );
}

export function buildAdminUserDevicesPath(userId: number | string) {
  return builtApiPath<"/api/admin/users/{user_id}/hwid-devices">(
    `/admin/users/${encodeURIComponent(String(userId))}/hwid-devices`
  );
}

export function buildAdminUserNotePath(userId: number | string) {
  return builtApiPath<"/api/admin/users/{user_id}/note">(
    `/admin/users/${encodeURIComponent(String(userId))}/note`
  );
}

export function buildAdminUserDisconnectDevicePath(userId: number | string) {
  return builtApiPath<"/api/admin/users/{user_id}/hwid-devices/disconnect">(
    `/admin/users/${encodeURIComponent(String(userId))}/hwid-devices/disconnect`
  );
}

export function buildAdminUserEditDevicePath(userId: number | string) {
  return builtApiPath<"/api/admin/users/{user_id}/hwid-devices/edit">(
    `/admin/users/${encodeURIComponent(String(userId))}/hwid-devices/edit`
  );
}
