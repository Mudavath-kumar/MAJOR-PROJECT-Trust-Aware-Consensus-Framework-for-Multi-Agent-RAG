import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiClient, type AnalyticsResponse } from "@/lib/api-client";
import { MonoLabel, PageHeader, Panel } from "@/components/app/Primitives";

export const Route = createFileRoute("/app/analytics")({
  head: () => ({
    meta: [
      { title: "Analytics — TrustRAG Console" },
      {
        name: "description",
        content:
          "Confidence and trust distribution, query volume, latency and hallucination rate over time.",
      },
      { property: "og:title", content: "TrustRAG Analytics" },
      { property: "og:description", content: "Measure reliability, not just usage." },
    ],
  }),
  component: Analytics,
});

const AXIS = { stroke: "currentColor", fontSize: 11, tickLine: false, axisLine: false } as const;
const TOOLTIP = {
  contentStyle: {
    background: "rgba(15,15,15,0.92)",
    border: "1px solid rgba(255,255,255,0.14)",
    borderRadius: 12,
    fontSize: 12,
    color: "#fff",
  },
} as const;
function ChartCard({
  title,
  hint,
  children,
}: {
  title: string;
  hint: string;
  children: React.ReactNode;
}) {
  return (
    <Panel className="animate-rise p-5">
      <MonoLabel>{title}</MonoLabel>
      <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
      <div className="mt-4 h-56 text-muted-foreground">
        <ResponsiveContainer width="100%" height="100%">
          {children as React.ReactElement}
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

function Analytics() {
  const [range, setRange] = useState<"7d" | "30d" | "all">("7d");
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    void ApiClient.getAnalytics(range)
      .then((response) => {
        if (!cancelled) setData(response);
      })
      .catch((reason) => {
        if (!cancelled)
          setError(reason instanceof Error ? reason.message : "Unable to load analytics");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [range]);

  const metrics = data?.metrics ?? {
    total_queries: 0,
    avg_confidence_score: 0,
    consensus_rate: 0,
    avg_consensus_score: 0,
    avg_latency_ms: 0,
    total_documents_indexed: 0,
    total_chunks: 0,
  };
  const trends = Array.isArray(data?.recent_trends) ? data.recent_trends : [];
  const agents = Array.isArray(data?.agent_performance) ? data.agent_performance : [];

  return (
    <>
      <PageHeader
        eyebrow="Reliability"
        title="Measure the trust, not just the traffic."
        description="How confident the system is, how much the agents agree, and how often it drifts."
        action={
          <div className="flex rounded-full border border-border bg-secondary/80 p-1">
            {(["7d", "30d", "all"] as const).map((r) => (
              <button
                key={r}
                onClick={() => setRange(r)}
                className={`rounded-full px-3 py-1 font-mono text-[10px] uppercase tracking-wider transition-all ${
                  range === r
                    ? "bg-card text-foreground font-semibold shadow-xs"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {r === "7d" ? "7 Days" : r === "30d" ? "30 Days" : "All Time"}
              </button>
            ))}
          </div>
        }
      />

      {error && (
        <p className="mb-6 rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">
          {error}
        </p>
      )}

      {loading && !data && (
        <Panel className="mb-6 p-5 text-sm text-muted-foreground">Loading analytics…</Panel>
      )}

      {/* KPI Ribbon */}
      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: "Indexed documents",
            val: data ? String(metrics.total_documents_indexed) : "—",
            change: data ? `${metrics.total_chunks} chunks` : "Loading",
            good: true,
            desc: "Documents ready for retrieval",
          },
          {
            label: "Questions answered",
            val: data ? String(metrics.total_queries) : "—",
            change: "stored",
            good: true,
            desc: "Completed assistant responses",
          },
          {
            label: "Avg confidence",
            val: data ? `${Number(metrics.avg_confidence_score).toFixed(1)}%` : "—",
            change: "measured",
            good: true,
            desc: "Across stored answers",
          },
          {
            label: "Consensus rate",
            val: data ? `${Number(metrics.consensus_rate).toFixed(1)}%` : "—",
            change: data ? `${metrics.avg_latency_ms}ms avg` : "Loading",
            good: true,
            desc: "Answers reaching the configured threshold",
          },
        ].map((kpi) => (
          <Panel key={kpi.label} className="animate-rise p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                {kpi.label}
              </span>
              <span
                className={`font-mono text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                  kpi.good ? "bg-emerald-500/10 text-emerald-500" : "bg-amber-500/10 text-amber-500"
                }`}
              >
                {kpi.change}
              </span>
            </div>
            <div className="mt-2 text-2xl font-bold tracking-tight tabular-nums">{kpi.val}</div>
            <p className="mt-1 text-[11px] text-muted-foreground truncate">{kpi.desc}</p>
          </Panel>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard
          title="Confidence trend"
          hint="Average answer confidence for the last seven days"
        >
          <AreaChart data={trends}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
            <XAxis dataKey="date" {...AXIS} />
            <YAxis {...AXIS} />
            <Tooltip {...TOOLTIP} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
            <Area
              type="monotone"
              dataKey="avg_score"
              stroke="var(--chart-1)"
              fill="var(--chart-1)"
              fillOpacity={0.16}
            />
          </AreaChart>
        </ChartCard>

        <ChartCard title="Agent confidence" hint="Observed confidence by agent execution">
          <BarChart data={agents}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
            <XAxis dataKey="agent" {...AXIS} />
            <YAxis {...AXIS} />
            <Tooltip {...TOOLTIP} />
            <Bar dataKey="avg_confidence" fill="var(--chart-2)" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ChartCard>

        <ChartCard
          title="Questions per day"
          hint="Stored assistant responses for the last seven days"
        >
          <AreaChart data={trends}>
            <defs>
              <linearGradient id="q" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.5} />
                <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
            <XAxis dataKey="date" {...AXIS} />
            <YAxis {...AXIS} />
            <Tooltip {...TOOLTIP} />
            <Area
              type="monotone"
              dataKey="queries"
              stroke="var(--chart-1)"
              fill="url(#q)"
              strokeWidth={2}
            />
          </AreaChart>
        </ChartCard>

        <ChartCard title="Agent latency" hint="Average milliseconds by agent">
          <BarChart data={agents}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
            <XAxis dataKey="agent" {...AXIS} />
            <YAxis {...AXIS} />
            <Tooltip {...TOOLTIP} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
            <Bar dataKey="avg_latency" fill="var(--chart-3)" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ChartCard>

        <ChartCard title="Confidence versus volume" hint="Daily confidence and question count">
          <LineChart data={trends}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
            <XAxis dataKey="date" {...AXIS} />
            <YAxis {...AXIS} />
            <Tooltip {...TOOLTIP} />
            <Line
              type="monotone"
              dataKey="avg_score"
              stroke="var(--chart-3)"
              strokeWidth={2}
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="queries"
              stroke="var(--chart-4)"
              strokeWidth={2}
              dot={false}
            />
          </LineChart>
        </ChartCard>
      </div>
    </>
  );
}
