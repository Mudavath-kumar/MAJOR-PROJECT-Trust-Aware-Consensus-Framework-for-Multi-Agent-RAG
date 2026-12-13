import { createFileRoute } from "@tanstack/react-router";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { MonoLabel, PageHeader, Panel } from "@/components/app/Primitives";
import { cn } from "@/lib/utils";
import {
  ARCHITECTURE_EDGES,
  ARCHITECTURE_NODES,
  type ArchitectureCategory,
  filterArchitectureNodes,
  getRelatedNodeIds,
  isArchitectureEdgeRelated,
} from "@/lib/architecture-map";

export const Route = createFileRoute("/app/architecture")({
  head: () => ({
    meta: [
      { title: "Architecture Map — TrustRAG Console" },
      {
        name: "description",
        content:
          "Explore how the TrustRAG console, API, RAG pipeline, and document storage connect.",
      },
    ],
  }),
  component: ArchitectureMap,
});

const CATEGORIES: { value: ArchitectureCategory; label: string }[] = [
  { value: "frontend", label: "Frontend" },
  { value: "backend", label: "Backend" },
  { value: "ai", label: "AI / RAG" },
  { value: "storage", label: "Storage" },
  { value: "external", label: "External" },
];

const CATEGORY_CLASSES: Record<ArchitectureCategory, string> = {
  frontend: "fill-sky-500/10 stroke-sky-500/60 text-sky-700 dark:text-sky-300",
  backend: "fill-violet-500/10 stroke-violet-500/60 text-violet-700 dark:text-violet-300",
  ai: "fill-amber-500/10 stroke-amber-500/60 text-amber-700 dark:text-amber-300",
  storage: "fill-emerald-500/10 stroke-emerald-500/60 text-emerald-700 dark:text-emerald-300",
  external: "fill-rose-500/10 stroke-rose-500/60 text-rose-700 dark:text-rose-300",
};

function ArchitectureMap() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<ArchitectureCategory | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const matchingNodes = useMemo(
    () => filterArchitectureNodes(query, category === "all" ? undefined : category),
    [query, category],
  );
  const matchingIds = useMemo(() => new Set(matchingNodes.map((node) => node.id)), [matchingNodes]);
  const selectedNode = ARCHITECTURE_NODES.find((node) => node.id === selectedId) ?? null;
  const relatedIds = useMemo(
    () => (selectedId ? getRelatedNodeIds(selectedId) : new Set<string>()),
    [selectedId],
  );
  const relatedNodes = ARCHITECTURE_NODES.filter((node) => relatedIds.has(node.id));
  const hasFilter = query.trim().length > 0 || category !== "all";

  return (
    <>
      <PageHeader
        eyebrow="System map"
        title="See how TrustRAG fits together."
        description="Follow an upload or a question through the console, services, evidence pipeline, and storage."
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <Panel className="min-w-0 overflow-hidden p-4 sm:p-5">
          <div className="flex flex-col gap-4">
            <label className="relative block max-w-md">
              <Search
                size={15}
                aria-hidden="true"
                className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search components or source paths"
                aria-label="Search architecture components"
                className="h-10 w-full rounded-xl border border-border bg-background pl-9 pr-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
            </label>

            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by subsystem">
              <button
                type="button"
                aria-pressed={category === "all"}
                onClick={() => setCategory("all")}
                className={cn(
                  "rounded-full border px-3 py-1.5 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  category === "all"
                    ? "border-foreground/30 bg-secondary text-foreground"
                    : "border-border text-muted-foreground hover:bg-secondary",
                )}
              >
                All
              </button>
              {CATEGORIES.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  aria-pressed={category === item.value}
                  onClick={() => setCategory(item.value)}
                  className={cn(
                    "rounded-full border px-3 py-1.5 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    category === item.value
                      ? "border-foreground/30 bg-secondary text-foreground"
                      : "border-border text-muted-foreground hover:bg-secondary",
                  )}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-5 overflow-x-auto rounded-xl border border-border bg-background/70">
            <svg
              viewBox="0 0 1000 680"
              role="group"
              aria-labelledby="architecture-map-title architecture-map-description"
              className="h-auto min-w-[760px] w-full"
            >
              <title id="architecture-map-title">TrustRAG component and data-flow map</title>
              <desc id="architecture-map-description">
                Directed connections show document upload, question answering, retrieval, consensus,
                and authentication flows. Select a component to inspect its role and source paths.
              </desc>
              <defs>
                <marker
                  id="architecture-arrow"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="7"
                  markerHeight="7"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 0 L 10 5 L 0 10 z" className="fill-muted-foreground" />
                </marker>
              </defs>

              {ARCHITECTURE_EDGES.map((edge) => {
                const from = ARCHITECTURE_NODES.find((node) => node.id === edge.from);
                const to = ARCHITECTURE_NODES.find((node) => node.id === edge.to);
                if (!from || !to) return null;

                const x = (from.position.x + to.position.x) / 2;
                const controlY = (from.position.y + to.position.y) / 2 + (edge.curveOffset ?? 0);
                const labelY = controlY - 12;
                const isRelevant =
                  !hasFilter || (matchingIds.has(edge.from) && matchingIds.has(edge.to));
                const isConnected = isArchitectureEdgeRelated(edge, selectedId);

                return (
                  <g key={edge.id} aria-hidden="true">
                    <path
                      d={`M ${from.position.x} ${from.position.y} Q ${x} ${controlY} ${to.position.x} ${to.position.y}`}
                      fill="none"
                      markerEnd="url(#architecture-arrow)"
                      className={cn(
                        "stroke-muted-foreground/50 transition-opacity",
                        (!isRelevant || !isConnected) && "opacity-15",
                        isRelevant && isConnected && selectedId !== null && "stroke-accent",
                      )}
                      strokeWidth={isRelevant && isConnected && selectedId !== null ? 2.5 : 1.5}
                    />
                    <text
                      x={x}
                      y={labelY}
                      textAnchor="middle"
                      className={cn(
                        "fill-muted-foreground text-[10px]",
                        (!isRelevant || !isConnected) && "opacity-25",
                      )}
                    >
                      {edge.label}
                    </text>
                  </g>
                );
              })}

              {ARCHITECTURE_NODES.map((node) => {
                const selected = node.id === selectedId;
                const isRelevant = !hasFilter || matchingIds.has(node.id);
                const isConnected = selectedId === null || selected || relatedIds.has(node.id);

                return (
                  <g
                    key={node.id}
                    role="button"
                    tabIndex={0}
                    aria-label={`${node.label}. ${node.summary}`}
                    aria-pressed={selected}
                    onClick={() => setSelectedId(node.id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setSelectedId(node.id);
                      }
                    }}
                    className="group cursor-pointer outline-none"
                  >
                    <rect
                      x={node.position.x - 90}
                      y={node.position.y - 38}
                      width="180"
                      height="76"
                      rx="16"
                      className={cn(
                        "transition-opacity",
                        CATEGORY_CLASSES[node.category],
                        selected && "stroke-[3]",
                        "group-focus-visible:stroke-foreground group-focus-visible:stroke-[3]",
                        (!isRelevant || !isConnected) && "opacity-30",
                      )}
                    />
                    <text
                      x={node.position.x}
                      y={node.position.y - 3}
                      textAnchor="middle"
                      className={cn(
                        "fill-foreground text-[12px] font-semibold pointer-events-none",
                        (!isRelevant || !isConnected) && "opacity-50",
                      )}
                    >
                      {node.label}
                    </text>
                    <text
                      x={node.position.x}
                      y={node.position.y + 17}
                      textAnchor="middle"
                      className={cn(
                        "fill-muted-foreground text-[10px] capitalize pointer-events-none",
                        (!isRelevant || !isConnected) && "opacity-50",
                      )}
                    >
                      {node.category === "ai" ? "AI / RAG" : node.category}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2" aria-label="Map legend">
            {CATEGORIES.map((item) => (
              <span
                key={item.value}
                className="inline-flex items-center gap-2 text-xs text-muted-foreground"
              >
                <span
                  aria-hidden="true"
                  className={cn("size-2.5 rounded-full border", CATEGORY_CLASSES[item.value])}
                />
                {item.label}
              </span>
            ))}
          </div>

          {hasFilter && matchingNodes.length === 0 && (
            <p className="mt-4 text-sm text-muted-foreground" role="status">
              No components match these filters. Clear the search or choose another subsystem.
            </p>
          )}
        </Panel>

        <Panel className="p-5">
          {selectedNode ? (
            <>
              <MonoLabel>Component details</MonoLabel>
              <h2 className="mt-2 text-xl font-semibold">{selectedNode.label}</h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                {selectedNode.summary}
              </p>
              <div className="mt-5">
                <MonoLabel>Source paths</MonoLabel>
                <ul className="mt-2 space-y-2">
                  {selectedNode.sourcePaths.map((sourcePath) => (
                    <li
                      key={sourcePath}
                      className="break-all rounded-lg border border-border bg-background px-3 py-2 font-mono text-xs text-muted-foreground"
                    >
                      {sourcePath}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="mt-5">
                <MonoLabel>Direct connections</MonoLabel>
                {relatedNodes.length ? (
                  <ul className="mt-2 space-y-1">
                    {relatedNodes.map((node) => (
                      <li key={node.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedId(node.id)}
                          className="rounded-sm text-left text-sm text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          {node.label}
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-muted-foreground">
                    Select a component to explore its connections.
                  </p>
                )}
              </div>
            </>
          ) : (
            <div className="flex min-h-48 flex-col justify-center">
              <MonoLabel>Explore the system</MonoLabel>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                Select any component in the map to see what it does, where it lives, and what it
                connects to.
              </p>
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
