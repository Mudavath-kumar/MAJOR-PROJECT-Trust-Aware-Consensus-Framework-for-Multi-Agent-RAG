export function describeUnindexedDocument(status: string, chunkCount: number): string {
  if (status === "ready" && chunkCount <= 0) {
    return "The backend marked this document ready but returned no indexed chunks.";
  }

  const visibleStatus = status.trim() || "unknown";
  return `The backend returned status "${visibleStatus}" with ${chunkCount} chunks. This document is not ready for retrieval.`;
}

export function describeUploadFailure(reason: unknown): string {
  if (reason instanceof Error && reason.message.trim()) return reason.message.trim();
  return "Upload and indexing failed. Check the file and try again.";
}
