import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../api/client";
import type { components } from "../api/schema";

export type User = components["schemas"]["UserOut"];
export type UserRole = components["schemas"]["UserRole"];

export interface ApiErrorBody {
  code: string;
  message: string;
}

export function extractErrorMessage(error: unknown, fallback: string): string {
  if (error && typeof error === "object" && "message" in error) {
    const msg = (error as { message?: unknown }).message;
    if (typeof msg === "string" && msg.length > 0) {
      return msg;
    }
  }
  return fallback;
}

export function useMe() {
  return useQuery<User | null>({
    queryKey: ["me"],
    queryFn: async () => {
      const { data, response } = await apiClient.GET("/api/auth/me");
      if (response.status === 401) {
        return null;
      }
      if (!data) {
        throw new Error("Failed to load current session");
      }
      return data;
    },
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (credentials: { email: string; password: string }) => {
      const { data, error } = await apiClient.POST("/api/auth/login", {
        body: credentials,
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Invalid email or password"));
      }
      return data;
    },
    onSuccess: (user) => {
      queryClient.setQueryData(["me"], user);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async () => {
      const { error } = await apiClient.POST("/api/auth/logout");
      if (error) {
        throw new Error(extractErrorMessage(error, "Failed to sign out"));
      }
    },
    onSuccess: () => {
      queryClient.setQueryData(["me"], null);
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
    },
  });
}
