"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { isTool } from "@/lib/suiteTools";

// Keep legacy /agents/test-time and /agents/log-analyzer links on the shared shell.
export function AgentWorkspace({ agentId }: { agentId: string | undefined }) {
  const router = useRouter();
  const key = agentId?.replaceAll("-", "_");
  useEffect(() => {
    if (isTool(key)) router.replace(`/#${key}`);
  }, [key, router]);

  if (isTool(key)) return null;
  return (
    <div className="grid min-h-screen place-content-center gap-4">
      <p>Unknown agent.</p>
      <button className="suite-action" onClick={() => router.push("/")}>Dashboard</button>
    </div>
  );
}
