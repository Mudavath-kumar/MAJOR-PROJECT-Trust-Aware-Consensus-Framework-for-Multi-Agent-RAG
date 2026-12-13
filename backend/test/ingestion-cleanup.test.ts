import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { cleanupFailedIngestion } from "../src/services/document-ingestion-cleanup.js";
import { prepareDocumentUpload } from "../src/services/document-upload-preparation.js";

test("attempts vector and object cleanup even if one rollback action fails", async () => {
  const attempted: string[] = [];
  const failures = await cleanupFailedIngestion("doc-1", "user-1", "bucket/path", {
    deleteVectors: async (documentId, userId) => {
      attempted.push(`vectors:${documentId}:${userId}`);
      throw new Error("AI service unavailable");
    },
    deleteStoredObject: async (storagePath) => {
      attempted.push(`object:${storagePath}`);
    },
  });

  assert.deepEqual(attempted.sort(), ["object:bucket/path", "vectors:doc-1:user-1"]);
  assert.deepEqual(failures, ["AI service unavailable"]);
});

test("staging failure removes the uploaded object and temporary directory", async () => {
  const attempted: string[] = [];

  await assert.rejects(
    prepareDocumentUpload(
      {
        objectKey: "user-1/doc.pdf",
        buffer: Buffer.from("pdf"),
        contentType: "application/pdf",
        tempFilename: "doc.pdf",
      },
      {
        uploadObject: async (key) => {
          attempted.push(`upload:${key}`);
          return key;
        },
        createTempDirectory: async () => {
          attempted.push("mkdir");
          return "temp-1";
        },
        writeTempFile: async () => {
          attempted.push("write");
          throw new Error("disk full");
        },
        createDocument: async () => {
          attempted.push("create-record");
          return { id: "unused" };
        },
        deleteStoredObject: async (key) => {
          attempted.push(`delete-object:${key}`);
        },
        removeTempDirectory: async (directory) => {
          attempted.push(`remove-temp:${directory}`);
        },
      },
    ),
    /disk full/,
  );

  assert.deepEqual(attempted, [
    "upload:user-1/doc.pdf",
    "mkdir",
    "write",
    "delete-object:user-1/doc.pdf",
    "remove-temp:temp-1",
  ]);
});

test("document-record failure rolls back B2 and temp resources and retains cleanup errors", async () => {
  const attempted: string[] = [];

  await assert.rejects(
    prepareDocumentUpload(
      {
        objectKey: "user-1/doc.pdf",
        buffer: Buffer.from("pdf"),
        contentType: "application/pdf",
        tempFilename: "doc.pdf",
      },
      {
        uploadObject: async (key) => key,
        createTempDirectory: async () => "temp-2",
        writeTempFile: async (filePath) => {
          attempted.push(`write:${filePath}`);
        },
        createDocument: async () => {
          attempted.push("create-record");
          throw new Error("database write failed");
        },
        deleteStoredObject: async (key) => {
          attempted.push(`delete-object:${key}`);
          throw new Error("B2 delete failed");
        },
        removeTempDirectory: async (directory) => {
          attempted.push(`remove-temp:${directory}`);
        },
      },
    ),
    (error: unknown) => {
      assert.equal((error as Error).message.includes("database write failed"), true);
      assert.equal((error as Error).message.includes("B2 delete failed"), true);
      return true;
    },
  );

  assert.deepEqual(attempted, [
    `write:${path.join("temp-2", "doc.pdf")}`,
    "create-record",
    "delete-object:user-1/doc.pdf",
    "remove-temp:temp-2",
  ]);
});
