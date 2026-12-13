import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import {
  ARCHITECTURE_EDGES,
  ARCHITECTURE_NODES,
  filterArchitectureNodes,
  getRelatedNodeIds,
  isArchitectureEdgeRelated,
} from "../src/lib/architecture-map.ts";

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");

test("architecture nodes have unique ids and source paths that exist", () => {
  const ids = ARCHITECTURE_NODES.map((node) => node.id);
  assert.equal(new Set(ids).size, ids.length);

  for (const node of ARCHITECTURE_NODES) {
    assert.ok(node.label.trim());
    assert.ok(node.summary.trim());
    assert.ok(node.sourcePaths.length > 0);
    for (const sourcePath of node.sourcePaths) {
      assert.ok(existsSync(resolve(projectRoot, sourcePath)), `${sourcePath} must exist`);
    }
  }
});

test("every architecture edge references existing nodes", () => {
  const ids = new Set(ARCHITECTURE_NODES.map((node) => node.id));
  for (const edge of ARCHITECTURE_EDGES) {
    assert.ok(ids.has(edge.from), `unknown source node ${edge.from}`);
    assert.ok(ids.has(edge.to), `unknown target node ${edge.to}`);
    assert.ok(edge.label.trim());
  }
});

test("search matches labels and source paths and applies category filters", () => {
  assert.ok(filterArchitectureNodes("FastAPI").some((node) => node.id === "rag-service"));
  assert.ok(filterArchitectureNodes("vectorstore").some((node) => node.id === "retrieval"));
  const frontendNodes = filterArchitectureNodes("", "frontend");
  assert.ok(frontendNodes.length > 0);
  assert.ok(frontendNodes.every((node) => node.category === "frontend"));
  assert.deepEqual(filterArchitectureNodes("not-a-component"), []);
});

test("related nodes include direct incoming and outgoing connections only", () => {
  const related = getRelatedNodeIds("rag-service");
  assert.ok(related.has("express-api"));
  assert.ok(related.has("retrieval"));
  assert.ok(!related.has("rag-service"));
  assert.ok(!related.has("unrelated"));
  assert.deepEqual(getRelatedNodeIds("not-a-component"), new Set());
});

test("edge highlighting includes only direct connections of the selected node", () => {
  const directIncoming = ARCHITECTURE_EDGES.find(
    (edge) => edge.from === "express-api" && edge.to === "rag-service",
  );
  const twoHopsAway = ARCHITECTURE_EDGES.find(
    (edge) => edge.from === "console" && edge.to === "express-api",
  );
  assert.ok(directIncoming);
  assert.ok(twoHopsAway);
  assert.equal(isArchitectureEdgeRelated(directIncoming, "rag-service"), true);
  assert.equal(isArchitectureEdgeRelated(twoHopsAway, "rag-service"), false);
  assert.equal(isArchitectureEdgeRelated(twoHopsAway, null), true);
});

test("opposite-direction console edges use separate curves", () => {
  const request = ARCHITECTURE_EDGES.find((edge) => edge.id === "console-upload");
  const response = ARCHITECTURE_EDGES.find((edge) => edge.id === "api-console");
  assert.ok(request);
  assert.ok(response);
  assert.notEqual(request.curveOffset ?? 0, response.curveOffset ?? 0);
});
