"use client";

import { useEffect, useState } from "react";
import { VerilumenBrand } from "@/components/branding/VerilumenBrand";
import { useAuthStore } from "@/stores/authStore";

const LOCAL_SESSION = {
  accessToken: "local-verilumen-jwt-token",
  username: "viewer",
  role: "VIEWER" as const,
  permissions: ["*"],
};

/**
 * Desktop / offline build: no password, no cloud auth.
 * Always ensure a local session — zustand persist can rehydrate `null` *after*
 * an early setSession and leave the splash screen stuck forever.
 */
export function AuthGate({ children }: { children: React.ReactNode }) {
  const setSession = useAuthStore((s) => s.setSession);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setSession(LOCAL_SESSION);
    setMounted(true);
  }, [setSession]);

  if (!mounted) {
    return (
      <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-6">
        <div className="vl-enter mb-6">
          <VerilumenBrand size="auth" />
        </div>
        <p className="text-[12px] text-[var(--muted)]">Opening local dashboard…</p>
      </div>
    );
  }

  return <>{children}</>;
}
