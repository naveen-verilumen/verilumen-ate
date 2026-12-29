import { Outlet } from "react-router-dom";
import { SchedulingView } from "../features/scheduling/SchedulingView";

export function SchedulingPage() {
  return (
    <>
      <SchedulingView />
      <Outlet />
    </>
  );
}
