import type {
  AdminMetricsResponse,
  CityHub,
  CityInfo,
  ConstraintLevel,
  DemoResponse,
  GatheringView,
  MemoryPreferences,
  MemoryProfileResponse,
  ParsedRestaurantCandidate,
  PublicGatheringSummary,
  SortStrategy,
  TravelMode,
  VoteCountSummary,
  VoteStance,
  WeatherAnalysisResponse,
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function getStoredToken(key: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

export function setStoredToken(key: string, value: string): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(key, value);
  } catch {
    // Ignore storage quota errors in restricted webviews.
  }
}

export function clearStoredToken(key: string): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    // Ignore.
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  extraHeaders: Record<string, string> = {},
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...extraHeaders,
  };
  const resp = await fetch(path, {
    ...options,
    credentials: "include",
    headers,
    cache: "no-store",
  });
  if (!resp.ok) {
    let code = "http_error";
    let message = `请求失败 (${resp.status})`;
    try {
      const data = await resp.json();
      if (data?.error?.message) {
        code = data.error.code || code;
        message = data.error.message;
      } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
        const items = data.detail
          .map((d: { msg?: string }) => (typeof d?.msg === "string" ? d.msg : ""))
          .filter(Boolean);
        if (items.length > 0) {
          code = "validation_error";
          message = items.slice(0, 2).join("；");
        }
      } else if (typeof data?.detail === "string" && data.detail.trim()) {
        message = data.detail.trim();
      }
    } catch {
      // Fallback to status text.
    }
    throw new ApiError(resp.status, code, message);
  }
  return (await resp.json()) as T;
}

function hostHeader(ref: string): Record<string, string> {
  const token = getStoredToken(`pgm_host_${ref}`);
  return token ? { "X-Host-Secret": token } : {};
}

function partHeader(code: string): Record<string, string> {
  const token = getStoredToken(`pgm_part_${code}`);
  return token ? { "X-Participant-Token": token } : {};
}

export const api = {
  getDemoDinner: () => request<DemoResponse>("/api/v1/demo/dinner"),
  stepDemoDinner: (body: {
    azhe_delayed?: boolean;
    xiaoman_budget_cap?: boolean;
    strategy?: SortStrategy;
    prioritize_member_id?: string | null;
    locked_restaurant_id?: string | null;
    selected_option_key?: string | null;
    privacy_mode?: boolean;
  }) =>
    request<DemoResponse>("/api/v1/demo/dinner/step", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  demoImportText: (body: {
    text: string;
    azhe_delayed?: boolean;
    xiaoman_budget_cap?: boolean;
    strategy?: SortStrategy;
    prioritize_member_id?: string | null;
    locked_restaurant_id?: string | null;
    selected_option_key?: string | null;
  }) =>
    request<DemoResponse>("/api/v1/demo/dinner/import-text", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listCities: () => request<{ cities: CityInfo[] }>("/api/v1/cities"),
  searchHubs: (city: string, q: string) =>
    request<{ source: string; hubs: CityHub[] }>(
      `/api/v1/cities/${encodeURIComponent(city)}/hubs?q=${encodeURIComponent(q)}`,
    ),

  createGathering: (body: {
    title: string;
    mode: "solo" | "collab";
    city: string;
    target_time?: string | null;
    strict_arrival_time?: boolean | null;
    cuisine_keywords: string[];
    strategy: SortStrategy;
    participants: Array<{
      display_name: string;
      role: "host" | "member";
      origin: {
        label: string;
        lng: number;
        lat: number;
        hub_id?: string;
        city_code?: string;
        adcode?: string;
      };
      earliest_departure_at?: string | null;
      travel_mode: TravelMode;
      budget_max?: number | null;
      budget_level: ConstraintLevel;
      dietary_tags: string[];
      dietary_level: ConstraintLevel;
      preferred_cuisines?: string[];
      max_commute_min?: number | null;
      private_note?: string | null;
    }>;
  }) =>
    request<GatheringView>("/api/v1/gatherings", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  getGathering: (ref: string) =>
    request<GatheringView>(`/api/v1/gatherings/${encodeURIComponent(ref)}`, {}, {
      ...partHeader(ref),
      ...hostHeader(ref),
    }),

  recompute: (
    ref: string,
    body: {
      expected_revision?: number;
      expected_fields?: Record<string, unknown>;
      strategy?: SortStrategy;
      prioritize_member_id?: string;
      locked_restaurant_id?: string;
      unlock_restaurant?: boolean;
      target_time?: string;
      strict_arrival_time?: boolean;
    },
  ) =>
    request<GatheringView>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/recompute`,
      { method: "POST", body: JSON.stringify(body) },
      hostHeader(ref),
    ),

  chatUpdate: (ref: string, message: string, expected_revision?: number) =>
    request<{
      applied: boolean;
      used_llm: boolean;
      fallback_to_form: boolean;
      message: string;
      clarification_needed: string[];
      gathering: GatheringView;
    }>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/chat`,
      { method: "POST", body: JSON.stringify({ message, expected_revision }) },
      hostHeader(ref),
    ),

  addOrPatchRestaurant: (
    ref: string,
    body: {
      expected_revision?: number;
      restaurant_id?: string;
      search_by_name?: string;
      name?: string;
      near_station?: string;
      coord_lng?: number;
      coord_lat?: number;
      avg_cost_est?: number;
      open_hours_raw?: string;
    },
  ) =>
    request<GatheringView>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/restaurants`,
      { method: "POST", body: JSON.stringify(body) },
      hostHeader(ref),
    ),

  parseRestaurantText: (ref: string, text: string) =>
    request<{
      candidates: ParsedRestaurantCandidate[];
      used_llm: boolean;
      max_import: number;
    }>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/restaurants/parse-text`,
      { method: "POST", body: JSON.stringify({ text }) },
      hostHeader(ref),
    ),

  batchImportRestaurants: (
    ref: string,
    items: Array<{
      name: string;
      area_hint?: string | null;
      avg_cost_hint?: number | null;
      coord_lng?: number | null;
      coord_lat?: number | null;
    }>,
    expected_revision?: number,
  ) =>
    request<GatheringView>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/restaurants/batch-import`,
      { method: "POST", body: JSON.stringify({ items, expected_revision }) },
      hostHeader(ref),
    ),

  confirmGathering: (
    ref: string,
    body: {
      restaurant_id: string;
      confirmed_time?: string;
      selected_option_key?: string;
      message_override?: string;
    },
  ) =>
    request<{
      status: string;
      confirmed_restaurant_id: string;
      confirmed_time: string;
      group_message: string;
      final_notice: string;
      gathering: GatheringView;
    }>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/confirm`,
      { method: "POST", body: JSON.stringify(body) },
      hostHeader(ref),
    ),

  trackCopyMessage: (ref: string) =>
    request<{ status: string }>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/copy-message`,
      { method: "POST" },
    ),

  toggleInvite: (ref: string, action: "enable" | "disable" | "reset") =>
    request<{
      share_code: string;
      mode: string;
      invite_enabled: boolean;
      invite_token: string | null;
      invite_path: string | null;
    }>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/invite/toggle`,
      { method: "POST", body: JSON.stringify({ action }) },
      hostHeader(ref),
    ),

  getPublicSummary: (shareCode: string, inviteToken?: string | null) => {
    const q = inviteToken ? `?t=${encodeURIComponent(inviteToken)}` : "";
    return request<PublicGatheringSummary>(
      `/api/v1/g/${encodeURIComponent(shareCode)}/public${q}`,
      {},
      { ...partHeader(shareCode), ...hostHeader(shareCode) },
    );
  },

  joinGathering: (
    shareCode: string,
    body: {
      invite_token: string;
      expected_revision?: number;
      display_name: string;
      origin_label: string;
      origin_lng: number;
      origin_lat: number;
      hub_id?: string;
      earliest_departure_at?: string | null;
      travel_mode: TravelMode;
      budget_max?: number | null;
      budget_level: ConstraintLevel;
      dietary_tags: string[];
      dietary_level: ConstraintLevel;
      preferred_cuisines?: string[];
      max_commute_min?: number | null;
      private_note?: string | null;
    },
  ) =>
    request<GatheringView>(`/api/v1/g/${encodeURIComponent(shareCode)}/participants`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  updateMe: (
    shareCode: string,
    body: {
      expected_revision?: number;
      expected_participant_version?: number;
      earliest_departure_at?: string;
      late_by_minutes?: number;
      travel_mode?: TravelMode;
      budget_max?: number | null;
      budget_level?: ConstraintLevel;
      dietary_tags?: string[];
      preferred_cuisines?: string[];
      max_commute_min?: number | null;
      clear_max_commute?: boolean;
      private_note?: string | null;
      status?: "ready" | "withdrawn";
      withdraw_reason?: string;
      origin_label?: string;
      origin_lng?: number;
      origin_lat?: number;
    },
  ) =>
    request<GatheringView>(
      `/api/v1/g/${encodeURIComponent(shareCode)}/me`,
      { method: "PATCH", body: JSON.stringify(body) },
      partHeader(shareCode),
    ),

  deleteMe: (shareCode: string, reason = "主动撤回") =>
    request<{ status: string; revision: number }>(
      `/api/v1/g/${encodeURIComponent(shareCode)}/me?reason=${encodeURIComponent(reason)}`,
      { method: "DELETE" },
      partHeader(shareCode),
    ),

  castVote: (
    shareCode: string,
    body: {
      expected_revision?: number;
      option_key: string;
      stance: VoteStance;
      note?: string;
    },
  ) =>
    request<{ revision: number; votes_summary: VoteCountSummary[] }>(
      `/api/v1/g/${encodeURIComponent(shareCode)}/votes`,
      { method: "POST", body: JSON.stringify(body) },
      { ...partHeader(shareCode), ...hostHeader(shareCode) },
    ),

  getWeatherAnalysis: (ref: string) =>
    request<WeatherAnalysisResponse>(
      `/api/v1/gatherings/${encodeURIComponent(ref)}/weather-analysis`,
      {},
      { ...partHeader(ref), ...hostHeader(ref) },
    ),

  getMemoryProfile: () => {
    const tok = getStoredToken("pgm_memory");
    return request<MemoryProfileResponse>(
      "/api/v1/memory/profile",
      {},
      tok ? { "X-Memory-Token": tok } : {},
    );
  },

  upsertMemoryProfile: (body: {
    memory_opt_in: boolean;
    preferences?: MemoryPreferences;
    generate_recovery_code?: boolean;
  }) => {
    const tok = getStoredToken("pgm_memory");
    return request<MemoryProfileResponse & { memory_token?: string }>(
      "/api/v1/memory/profile",
      { method: "PUT", body: JSON.stringify(body) },
      tok ? { "X-Memory-Token": tok } : {},
    );
  },

  recoverMemory: (recovery_code: string) =>
    request<MemoryProfileResponse & { memory_token?: string }>("/api/v1/memory/recover", {
      method: "POST",
      body: JSON.stringify({ recovery_code }),
    }),

  confirmMemoryProfile: () => {
    const tok = getStoredToken("pgm_memory");
    return request<MemoryProfileResponse>(
      "/api/v1/memory/confirm",
      { method: "POST" },
      tok ? { "X-Memory-Token": tok } : {},
    );
  },

  deleteMemory: () => {
    const tok = getStoredToken("pgm_memory");
    return request<{ deleted: boolean }>(
      "/api/v1/memory/profile",
      { method: "DELETE" },
      tok ? { "X-Memory-Token": tok } : {},
    );
  },

  getAdminMetrics: (adminToken: string) =>
    request<AdminMetricsResponse>(
      "/api/v1/admin/metrics",
      {},
      { Authorization: `Bearer ${adminToken}` },
    ),
};
