import path from "node:path";

export interface DocumentUploadPreparationInput {
  objectKey: string;
  buffer: Buffer;
  contentType: string;
  tempFilename: string;
}

export interface DocumentUploadPreparationDependencies<TDocument> {
  uploadObject: (key: string, buffer: Buffer, contentType: string) => Promise<string>;
  createTempDirectory: () => Promise<string>;
  writeTempFile: (filePath: string, buffer: Buffer) => Promise<void>;
  createDocument: (storagePath: string) => Promise<TDocument>;
  deleteStoredObject: (storagePath: string) => Promise<void>;
  removeTempDirectory: (directory: string) => Promise<void>;
}

export interface PreparedDocumentUpload<TDocument> {
  storagePath: string;
  tempDir: string;
  tempPath: string;
  document: TDocument;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export async function prepareDocumentUpload<TDocument>(
  input: DocumentUploadPreparationInput,
  dependencies: DocumentUploadPreparationDependencies<TDocument>,
): Promise<PreparedDocumentUpload<TDocument>> {
  let storagePath = input.objectKey;
  let tempDir: string | undefined;

  try {
    storagePath = await dependencies.uploadObject(
      input.objectKey,
      input.buffer,
      input.contentType,
    );
    tempDir = await dependencies.createTempDirectory();
    const tempPath = path.join(tempDir, input.tempFilename);
    await dependencies.writeTempFile(tempPath, input.buffer);
    const document = await dependencies.createDocument(storagePath);
    return { storagePath, tempDir, tempPath, document };
  } catch (error) {
    const cleanupTasks: Array<Promise<void>> = [
      dependencies.deleteStoredObject(storagePath),
    ];
    if (tempDir) cleanupTasks.push(dependencies.removeTempDirectory(tempDir));
    const cleanupResults = await Promise.allSettled(cleanupTasks);
    const cleanupFailures = cleanupResults.flatMap((result) =>
      result.status === "rejected" ? [messageOf(result.reason)] : [],
    );
    const originalMessage = messageOf(error);
    const suffix = cleanupFailures.length
      ? `; upload cleanup incomplete: ${cleanupFailures.join("; ")}`
      : "";
    throw new Error(`${originalMessage}${suffix}`, { cause: error });
  }
}
