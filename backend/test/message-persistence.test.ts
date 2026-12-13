import assert from "node:assert/strict";
import test from "node:test";
import mongoose from "mongoose";
import Message from "../src/models/Message.js";

test("assistant messages retain the source-scope snapshot across serialization", () => {
  const message = new Message({
    conversation_id: new mongoose.Types.ObjectId(),
    sender: "assistant",
    content: "A grounded answer.",
    source_scope: ["RAAG _4_-2.pdf"],
    source_document_ids: ["507f1f77bcf86cd799439011"],
  });

  const savedShape = message.toObject();
  assert.deepEqual(savedShape.source_scope, ["RAAG _4_-2.pdf"]);
  assert.deepEqual(savedShape.source_document_ids, ["507f1f77bcf86cd799439011"]);
});
