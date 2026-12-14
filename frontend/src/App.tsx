import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { OverviewPage } from "@/pages/OverviewPage";
import { NewAnalysisPage } from "@/pages/NewAnalysisPage";
import { AnalysisRunPage } from "@/pages/AnalysisRunPage";
import { AnalysisResultPage } from "@/pages/AnalysisResultPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { ApiStatusPage } from "@/pages/ApiStatusPage";
import { SettingsPage } from "@/pages/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/analysis/new" element={<NewAnalysisPage />} />
          <Route path="/analysis/run/:threadId" element={<AnalysisRunPage />} />
          <Route path="/analysis/result/:threadId" element={<AnalysisResultPage />} />
          <Route path="/history" element={<HistoryPage savedOnly={false} />} />
          <Route path="/saved" element={<HistoryPage savedOnly={true} />} />
          <Route path="/status" element={<ApiStatusPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
