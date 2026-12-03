const BOT_URL = process.env.BOT_URL ?? "http://127.0.0.1:8090";

export function botFetch(path: string, init: { method?: string; body?: unknown; user?: string } = {}) {
  const headers: Record<string, string> = { "x-admin-key": process.env.BOT_ADMIN_KEY ?? "" };
  if (init.user) headers["x-admin-user"] = init.user;
  if (init.body !== undefined) headers["content-type"] = "application/json";
  return fetch(`${BOT_URL}/admin/api/${path}`, {
    method: init.method ?? "GET",
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    cache: "no-store",
  });
}
