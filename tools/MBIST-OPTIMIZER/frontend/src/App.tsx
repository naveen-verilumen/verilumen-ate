import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { OverviewPage } from "./pages/OverviewPage";
import { SchedulingPage } from "./pages/SchedulingPage";
import { SchedulingAnalyticsPage } from "./pages/SchedulingAnalyticsPage";
import { FaultRiskPage } from "./pages/FaultRiskPage";

export function App() {
  return (
    <BrowserRouter>
      <AppLayout>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/soc-optimization" element={<Navigate to="/" replace />} />
          <Route path="/dataset" element={<Navigate to="/" replace />} />
          <Route path="/constraints" element={<Navigate to="/scheduling" replace />} />
          <Route path="/scheduling/constraints" element={<Navigate to="/scheduling" replace />} />
          <Route path="/scheduling/analytics/*" element={<SchedulingAnalyticsPage />} />
          <Route path="/scheduling/analytics" element={<SchedulingAnalyticsPage />} />
          <Route path="/scheduling/overview" element={<Navigate to="/scheduling" replace />} />
          <Route path="/scheduling/*" element={<Navigate to="/scheduling" replace />} />
          <Route path="/scheduling" element={<SchedulingPage />} />
          <Route path="/scheduling-visualization-preview" element={<Navigate to="/scheduling" replace />} />
          <Route path="/technique-2" element={<Navigate to="/" replace />} />
          <Route path="/march" element={<Navigate to="/" replace />} />
          <Route path="/experimental-march-selector" element={<Navigate to="/" replace />} />
          <Route path="/risk" element={<Navigate to="/" replace />} />
          <Route path="/fault-risk" element={<FaultRiskPage />} />
          <Route path="/repair" element={<Navigate to="/" replace />} />
          <Route path="/reports" element={<Navigate to="/" replace />} />
        </Routes>
      </AppLayout>
    </BrowserRouter>
  );
}
