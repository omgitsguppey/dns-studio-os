// The paid adapter is absent. Every DNS-owned pod is unexpected until this changes.
export async function inspect(key, request = fetch) {
  if (!key) return { outcome: "disconnected", unexpected: null };
  let n = 0,
    cursor = null;
  const cursors = new Set();
  do {
    const url = new URL("https://api.runpod.io/v2/pods");
    if (cursor) url.searchParams.set("cursor", cursor);
    const response = await request(url, {
      method: "GET",
      redirect: "error",
      headers: { Authorization: "Bearer " + key },
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) throw Error("RunPod read failed");
    const { pods, pagination } = await response.json();
    if (!Array.isArray(pods) || typeof pagination?.hasNextPage !== "boolean")
      throw Error("Invalid inventory");
    for (const pod of pods) {
      if (typeof pod.name !== "string") throw Error("Invalid pod");
      if (pod.name.startsWith("dns-os-")) n++;
    }
    if (!pagination.hasNextPage) break;
    cursor = pagination.nextCursor;
    if (!cursor || cursors.has(cursor) || cursors.size > 35)
      throw Error("Incomplete inventory");
    cursors.add(cursor);
  } while (cursor);
  return { outcome: n ? "unexpected" : "clear", unexpected: n };
}

export default {
  async scheduled(event, env) {
    await env.CHECKS.send({ scheduled: event.scheduledTime });
  },
  async queue(batch, env) {
    for (const item of batch.messages) {
      const scheduled = item.body.scheduled;
      if (!Number.isSafeInteger(scheduled)) throw Error("Invalid timestamp");
      let status;
      try {
        status = await inspect(env.RUNPOD_READ);
      } catch {
        status = { outcome: "failed", unexpected: null };
      }
      await env.DB.batch([
        env.DB.prepare("INSERT OR IGNORE INTO checks VALUES(?,?,?,?)").bind(
          scheduled,
          Date.now(),
          status.outcome,
          status.unexpected,
        ),
        env.DB.prepare("DELETE FROM checks WHERE scheduled<?").bind(
          Date.now() - 30 * 86400000,
        ),
      ]);
      if (status.outcome === "unexpected" || status.outcome === "failed")
        console.error(
          "DNS inventory requires review",
          status.outcome,
          status.unexpected,
        );
      item.ack();
    }
  },
};
