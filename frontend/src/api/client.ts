import axios from "axios";

const TOKEN_KEY = "relay_staff_token";
const ROLE_KEY = "relay_staff_role";

export function getStaffToken(): string {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setStaffToken(token: string, role = "ADMIN"): void {
  if (token.trim()) {
    localStorage.setItem(TOKEN_KEY, token.trim());
    localStorage.setItem(ROLE_KEY, role);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function getStaffRole(): string {
  return localStorage.getItem(ROLE_KEY) || "ADMIN";
}

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "",
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  const token = getStaffToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
    config.headers["X-Reviewer-Role"] = getStaffRole();
  }
  return config;
});

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (err.response?.status === 401) return "Staff Bearer token required. Configure it in Settings.";
    if (err.response?.status === 503 && typeof detail === "string" &&
        /(?:staff authorization|reviewer access) is not configured/i.test(detail)) {
      return `${detail} Start the app using .\\start.ps1 (or set WORKFLOW_REVIEWER_TOKEN in .env), then paste the token in Settings.`;
    }
    if (typeof detail === "string") return detail;
    if (err.response?.status === 503) return "Backend service or reviewer token unavailable.";
    return err.message;
  }
  return err instanceof Error ? err.message : "Unexpected error";
}
