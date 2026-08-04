import axios from "axios";
import { toast } from "sonner";

import { clearStoredSession, getStoredToken } from "@/lib/auth-storage";

// baseURL is same-origin ("/api/v1"): next.config.ts rewrites /api/* to the
// FastAPI backend, so the browser never makes a cross-origin request and the
// backend (which has no CORS middleware) never needs to change.
export const apiClient = axios.create({
  baseURL: "/api/v1",
});

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && typeof window !== "undefined") {
      clearStoredSession();
      if (window.location.pathname !== "/login") {
        toast.error("Session expired", { description: "Please sign in again." });
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);
