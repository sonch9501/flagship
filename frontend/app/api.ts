// FLAGSHIP Core client for the GUI. Same API as the CLI. Session is an HttpOnly cookie:
// no token or secret is ever written to localStorage / IndexedDB.
export type ApiErrorBody = {
  code: string; status: number; title: string; cause: string; resolution: string;
  retryable: boolean; request_id?: string; detail?: unknown;
};

export class ApiError extends Error {
  body: ApiErrorBody;
  constructor(body: ApiErrorBody) { super(body.title); this.body = body; }
}

const DEVICE_KEY = "flagship.device"; // non-secret device identifier for device-scoped settings

export function deviceId(): string {
  try {
    let id = localStorage.getItem(DEVICE_KEY);
    if (!id) { id = "mac-" + crypto.randomUUID().slice(0, 8); localStorage.setItem(DEVICE_KEY, id); }
    return id;
  } catch { return "browser"; }
}

let lang = (navigator.language || "ja").startsWith("en") ? "en" : "ja";
export const setApiLanguage = (l: string) => { lang = l; };
let expertDetail = false;
export const setExpertDetail = (v: boolean) => { expertDetail = v; };

export async function api<T = any>(method: string, path: string, body?: unknown, init?: { headers?: Record<string, string>; text?: boolean }): Promise<T> {
  const headers: Record<string, string> = {
    "X-Flagship-Client": "gui", "X-Flagship-Device": deviceId(), "Accept-Language": lang, ...(init?.headers || {}),
  };
  if (expertDetail) headers["X-Flagship-Detail"] = "1";
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), credentials: "same-origin" });
  } catch {
    throw new ApiError({ code: "connection.failed", status: 0, retryable: true,
      title: lang === "ja" ? "サーバーに接続できません" : "Cannot reach server",
      cause: lang === "ja" ? "FLAGSHIP Core が起動していない可能性があります。" : "FLAGSHIP Core may not be running.",
      resolution: lang === "ja" ? "FLAGSHIP を起動し直してから、再試行してください。" : "Restart FLAGSHIP and retry." });
  }
  if (!res.ok) {
    let err: ApiErrorBody;
    try { err = (await res.json()).error; } catch {
      err = { code: "internal", status: res.status, title: "Error", cause: "", resolution: "", retryable: true };
    }
    throw new ApiError(err);
  }
  return (init?.text ? await res.text() : await res.json()) as T;
}

export type SettingItem = {
  key: string; category: string; label: string; description: string; value: any; source: string;
  locked_by: string | null; default: any; recommended: any; is_default: boolean; effects: string[];
  secret: boolean; mode: string; scopes: string[]; editable: boolean;
  scope_value?: any; scope_set?: boolean; scope_locked?: boolean;
};
export type SchemaSetting = { key: string; type: any; scopes: string[]; admin_only: boolean; secret: boolean;
  requires_confirmation_for: any[]; label: string; description: string; mode: string; category: string; recommended: any };
export type Schema = { categories: { id: string; order: number; label: string }[]; settings: SchemaSetting[];
  modes: { id: string; label: string }[]; scopes: { id: string; label: string }[]; effects: Record<string, string> };
export type Plan = { valid: boolean; errors: any[]; diff: any[]; impacts: string[]; requires_confirmation: string[] };
export type Me = { username: string; role: string };

export async function apiUpload<T = any>(path: string, form: FormData): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    method: "POST", body: form, credentials: "same-origin",
    headers: { "X-Flagship-Client": "gui", "X-Flagship-Device": deviceId(), "Accept-Language": lang },
  }).catch(() => null);
  if (!res) throw new ApiError({ code: "connection.failed", status: 0, title: "サーバーに接続できません", cause: "", resolution: "", retryable: true });
  if (!res.ok) {
    let err: ApiErrorBody;
    try { err = (await res.json()).error; } catch { err = { code: "internal", status: res.status, title: "Error", cause: "", resolution: "", retryable: true }; }
    throw new ApiError(err);
  }
  return res.json();
}

export type NoteSummary = { id: number; title: string; excerpt: string; category: string; tags: string[]; kind: "note" | "document";
  source_name: string; owner: string; created_at: string; updated_at: string; deleted_at: string | null; chars: number };
export type NoteFull = NoteSummary & { body: string; source_mime: string; source_size: number; has_file: boolean };
export type SearchHit = { id: number; title: string; title_highlight: string; snippet: string; category: string; kind: string; source_name: string; updated_at: string };
export type ProviderInfo = { id: number; kind: string; name: string; base_url: string; api_key_hint: string; default_model: string;
  enabled: boolean; last_test_at: string | null; last_test_ok: boolean | null; key_url: string | null };
export type TestResult = { ok: boolean; latency_ms: number; models_count: number;
  key: { limit: number | null; limit_remaining: number | null; usage: number | null; is_free_tier: boolean | null } | null };
export type ModelInfo = { id: string; name: string; context_length: number | null; prompt_per_mtok: number | null;
  completion_per_mtok: number | null; free: boolean; recommended?: boolean };
