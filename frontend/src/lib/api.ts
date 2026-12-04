export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    if (
      response.status === 401 &&
      !path.startsWith("/api/v1/auth/") &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new Event("local-auth-expired"));
    }
    throw new Error(data.error || `HTTP ${response.status}`);
  }
  return data as T;
}
export const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));
