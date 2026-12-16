// Check the interval between a successful draft write and the updated workspace.
import assert from "node:assert/strict";
import test from "node:test";

import { saveDraftAndRefresh } from "../ui/frontend/state.js";

function editorFixture() {
  const approve = { disabled: false, isConnected: true };
  const editor = {
    querySelectorAll(selector) {
      assert.match(selector, /approve-.*:enabled/);
      return [approve];
    },
  };
  return { editor, approve };
}

test("approval stays disabled until the new draft hash is available", async () => {
  const { editor, approve } = editorFixture();
  const write = Promise.withResolvers();
  const refresh = Promise.withResolvers();
  const events = [];
  const save = saveDraftAndRefresh(
    editor,
    () => { events.push("write"); return write.promise; },
    () => { events.push("refresh"); return refresh.promise; },
  );

  assert.deepEqual(events, ["write"]);
  assert.equal(approve.disabled, true);
  write.resolve();
  await Promise.resolve();
  assert.deepEqual(events, ["write", "refresh"]);
  assert.equal(approve.disabled, true);
  refresh.resolve();
  await save;
  assert.equal(approve.disabled, false);
});

test("a failed write restores controls without refreshing over unsaved input", async () => {
  const { editor, approve } = editorFixture();
  await assert.rejects(saveDraftAndRefresh(
    editor,
    async () => { throw new Error("conflict"); },
    () => assert.fail("stale draft must stay in the editor"),
  ), /conflict/);
  assert.equal(approve.disabled, false);
});

test("failed refresh releases the editor without enabling a detached action", async () => {
  const { editor, approve } = editorFixture();
  await assert.rejects(saveDraftAndRefresh(
    editor,
    async () => {},
    async () => {
      approve.isConnected = false;
      throw new Error("offline");
    },
  ), /offline/);
  assert.equal(approve.disabled, true);
});
