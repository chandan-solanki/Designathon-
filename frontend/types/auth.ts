export interface DevLoginRequest {
  email: string;
}

export interface DevLoginUser {
  id: string;
  groups: string[];
}

export interface DevLoginResponse {
  access_token: string;
  token_type: string;
  user: DevLoginUser;
}

export interface AuthUser {
  id: string;
  email: string;
  groups: string[];
}

export interface Persona {
  email: string;
  displayName: string;
  groups: string[];
}

export const ADMIN_GROUP = "Admin";

export function isAdmin(user: Pick<AuthUser, "groups"> | null | undefined): boolean {
  return Boolean(user?.groups.includes(ADMIN_GROUP));
}

// Mirrors the fixed seed catalog in backend/app/providers/local/mock_identity_provider.py.
// There is no "list users" endpoint, so the login picker hardcodes display
// names for the known dev accounts; the groups actually granted always come
// from the dev-login response, never from this list.
export const DEMO_PERSONAS: Persona[] = [
  {
    email: "admin@example.com",
    displayName: "Admin User",
    groups: ["Admin", "Finance", "HR", "AllEmployees"],
  },
  {
    email: "hr@example.com",
    displayName: "HR User",
    groups: ["HR", "AllEmployees"],
  },
  {
    email: "finance@example.com",
    displayName: "Finance User",
    groups: ["Finance", "AllEmployees"],
  },
  {
    email: "employee@example.com",
    displayName: "Employee User",
    groups: ["AllEmployees"],
  },
];
