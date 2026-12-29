export const SCHEDULING_TABS = [
  {
    id: "overview",
    label: "Overview",
    to: "/scheduling",
    end: true,
    description:
      "Summarizes the inventory, the conditions you select, and the shortest schedule returned so far. A shorter time is a simulation against the original serial test time, not a production saving.",
  },
  {
    id: "comparison",
    label: "Algorithm comparison",
    to: "/scheduling/comparison",
    end: false,
    description:
      "Compares the packing methods, the AI schedule, and schedule refinement on total scheduled test time for these conditions. Sampled training episodes stay on the AI training tab.",
  },
  {
    id: "sessions",
    label: "Session explorer",
    to: "/scheduling/sessions",
    end: false,
    description:
      "Shows each session and the memories that run together, with test duration, modeled session power, controller, and IR-drop zone from the schedule the backend returned.",
  },
  {
    id: "models",
    label: "AI model",
    to: "/scheduling/models",
    end: false,
    description:
      "Trains, evaluates, and activates a saved model. Schedule generation loads the active checkpoint and does not start training.",
  },
  {
    id: "training",
    label: "AI training",
    to: "/scheduling/training",
    end: false,
    description:
      "Starts and reviews AI training for the memory relationship model and the memory selection model. Saved rows are sampled training episodes. Production generalization is not claimed.",
  },
  {
    id: "refinement",
    label: "Schedule refinement",
    to: "/scheduling/refinement",
    end: false,
    description:
      "Shows the solver result for the method you selected: status, optimality, runtime, and how the scheduled test time changed from the schedule loaded first.",
  },
  {
    id: "advanced",
    label: "Advanced analysis",
    to: "/scheduling/advanced",
    end: false,
    description:
      "Shows the memory-graph sample, modeled session power, controller assignments, and zone checks. Another sample does not change the graph the scheduler uses.",
  },
] as const;

export type SchedulingTabId = (typeof SCHEDULING_TABS)[number]["id"];

const TAB_IDS = new Set<string>(SCHEDULING_TABS.map((tab) => tab.id));

export function schedulingTabFromPath(pathname: string): SchedulingTabId {
  const head = schedulingHead(pathname);
  if (head === "comparison" || head === "sessions" || head === "models" || head === "training" || head === "refinement" || head === "advanced") {
    return head;
  }
  return "overview";
}

export function isSchedulingNavActive(pathname: string): boolean {
  if (pathname === "/scheduling" || pathname === "/scheduling/") {
    return true;
  }
  const head = schedulingHead(pathname);
  return head === "overview" || head === "analytics" || TAB_IDS.has(head);
}

function schedulingHead(pathname: string): string {
  const match = pathname.match(/^\/scheduling\/([^/]+)/);
  return match?.[1] ?? "";
}
