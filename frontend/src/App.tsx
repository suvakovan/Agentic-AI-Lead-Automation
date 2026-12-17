import axios from "axios";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Toaster } from "@/components/ui/sonner";
import { AppShell } from "./components/AppShell";
import { Overview } from "./pages/Overview";
import { Leads } from "./pages/Leads";
import { LeadDetails } from "./pages/LeadDetails";
import { LeadSimulator } from "./pages/LeadSimulator";
import { Workflow } from "./pages/Workflow";
import { Conversations } from "./pages/Conversations";
import { Meetings } from "./pages/Meetings";
import { HumanReview } from "./pages/HumanReview";
import { Evaluation } from "./pages/Evaluation";
import { Analytics } from "./pages/Analytics";
import { ActivityLogs } from "./pages/ActivityLogs";
import { Settings } from "./pages/Settings";
import { Automation } from "./pages/Automation";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: (failureCount, error) => {
        if (axios.isAxiosError(error)) {
          const status = error.response?.status;
          if (status && [400, 401, 403, 404, 422, 503].includes(status)) return false;
        }
        return failureCount < 1;
      },
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<AppShell />}>
              <Route path="/" element={<Overview />} />
              <Route path="/leads" element={<Leads />} />
              <Route path="/leads/:leadId" element={<LeadDetails />} />
              <Route path="/simulator" element={<LeadSimulator />} />
              <Route path="/workflow" element={<Workflow />} />
              <Route path="/conversations" element={<Conversations />} />
              <Route path="/meetings" element={<Meetings />} />
              <Route path="/human-review" element={<HumanReview />} />
              <Route path="/evaluation" element={<Evaluation />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/activity" element={<ActivityLogs />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/automation" element={<Automation />} />
            </Route>
          </Routes>
        </BrowserRouter>
        <Toaster position="top-right" richColors />
      </TooltipProvider>
    </QueryClientProvider>
  );
}

export default App;
