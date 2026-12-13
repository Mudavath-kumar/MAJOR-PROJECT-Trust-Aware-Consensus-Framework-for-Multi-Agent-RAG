import assert from "node:assert/strict";
import test from "node:test";
import { describeUnindexedDocument, describeUploadFailure } from "../src/lib/upload-status";

test("unindexed documents explain why they are unavailable for retrieval", () => {
  assert.equal(
    describeUnindexedDocument("uploaded", 0),
    'The backend returned status "uploaded" with 0 chunks. This document is not ready for retrieval.',
  );
  assert.equal(
    describeUnindexedDocument("ready", 0),
    "The backend marked this document ready but returned no indexed chunks.",
  );
});

test("upload failures preserve useful API details and have a fallback", () => {
  assert.equal(
    describeUploadFailure(new Error("Unsupported document type")),
    "Unsupported document type",
  );
  assert.equal(
    describeUploadFailure(new Error("  ")),
    "Upload and indexing failed. Check the file and try again.",
  );
  assert.equal(
    describeUploadFailure(undefined),
    "Upload and indexing failed. Check the file and try again.",
  );
});
