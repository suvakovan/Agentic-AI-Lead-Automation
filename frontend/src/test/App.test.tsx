import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ClassificationBadge, LeadScore, SourceBadge, StatusBadge } from "../components/Badges";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LeadSimulator } from "../pages/LeadSimulator";
import { Evaluation } from "../pages/Evaluation";
import { Workflow } from "../pages/Workflow";
import { api } from "../api/endpoints";

describe("Relay AI Frontend Components", () => {
  it("renders classification, status badges and score bar", () => {
    render(
      <div>
        <ClassificationBadge tier="Hot" />
        <StatusBadge status="Invited" />
        <LeadScore points={90} />
        <SourceBadge source="whatsapp" />
      </div>
    );
    expect(screen.getByText("Hot")).toBeInTheDocument();
    expect(screen.getByText("Invited")).toBeInTheDocument();
    expect(screen.getByText("90")).toBeInTheDocument();
    expect(screen.getByText("WhatsApp")).toBeInTheDocument();
  });

  it("renders LeadSimulator with 10 scenario presets", () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <LeadSimulator />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(screen.getByText("Lead Simulator")).toBeInTheDocument();
    expect(screen.getByText("1. Hot Lead")).toBeInTheDocument();
    expect(screen.getByText("10. Opt-Out")).toBeInTheDocument();
  });

  it("shows n8n availability only when selected", async () => {
    vi.spyOn(api, "n8nStatus").mockResolvedValue({ enabled: true, reachable: true });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={qc}><MemoryRouter><LeadSimulator /></MemoryRouter></QueryClientProvider>);
    fireEvent.change(screen.getByLabelText("Execution method"), { target: { value: "n8n" } });
    expect(await screen.findByText("Server reachable; workflow not verified")).toBeInTheDocument();
  });

  it("renders Workflow ReactFlow graph and empty state", () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Workflow />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(screen.getByText("AI Workflow")).toBeInTheDocument();
    expect(screen.getByText("No workflow selected")).toBeInTheDocument();
  });

  it("renders Evaluation empty state when no runs exist", async () => {
    vi.spyOn(api, "evalSummary").mockResolvedValue({ status: "no_evaluation_runs" });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Evaluation />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(await screen.findByText("No evaluation runs found")).toBeInTheDocument();
  });
});
