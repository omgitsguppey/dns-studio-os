import { inspect } from "./monitor.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
test("no credentials means no network", async () =>
  assert.equal(
    (await inspect("", () => assert.fail())).outcome,
    "disconnected",
  ));
test("read only across pages", async () => {
  let n = 0;
  const r = await inspect("test", async (url, options) => {
    assert.equal(url.origin, "https://api.runpod.io");
    assert.equal(options.method, "GET");
    n++;
    return Response.json({
      pods: [{ name: n === 1 ? "someone-else" : "dns-os-check" }],
      pagination: { hasNextPage: n === 1, nextCursor: "opaque" },
    });
  });
  assert.equal(n, 2);
  assert.equal(r.unexpected, 1);
});
test("revoked credentials cannot give all clear", async () =>
  assert.rejects(
    inspect("test", async () => new Response("", { status: 403 })),
  ));
