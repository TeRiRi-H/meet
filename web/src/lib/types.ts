export type SortStrategy = "minimax" | "min_total" | "prioritize_member";
export type TravelMode = "transit" | "driving" | "walking" | "bicycling";
export type ConstraintLevel = "must" | "prefer" | "any";
export type CheckStatus = "satisfied" | "violated" | "unverified";
export type VoteStance = "approve" | "acceptable" | "reject";

export interface CityInfo {
  city: string;
  city_name: string;
  city_code: string;
  adcode: string;
  has_local_hubs?: boolean;
  is_popular?: boolean;
}

export interface CityHub {
  id: string;
  name: string;
  aliases: string[];
  lng: number;
  lat: number;
  business_area: string;
  lines: string[];
  is_hot_area: boolean;
  city: string;
  city_name: string;
  city_code: string;
  adcode: string;
}

export interface ConstraintCheck {
  kind: string;
  level: ConstraintLevel;
  status: CheckStatus;
  message: string;
  delta?: number | null;
  affected_member_ids: string[];
  missing_field?: string | null;
  hint?: string | null;
}

export interface MemberRouteEval {
  member_id: string;
  display_name: string;
  duration_min: number | null;
  eta: string | null;
  late_by_min: number;
  commute_over_min?: number;
  max_commute_min?: number | null;
  walk_distance_m: number | null;
  mode: TravelMode;
  is_estimate: boolean;
}

export interface RestaurantEval {
  restaurant_id: string;
  name: string;
  address: string;
  near_station: string;
  avg_cost_est: number | null;
  cost_source: string;
  open_hours_raw: string | null;
  metro_distance_m: number | null;
  source: string;
  member_routes: MemberRouteEval[];
  max_duration_min: number | null;
  total_duration_min: number | null;
  latest_eta: string | null;
  checks: ConstraintCheck[];
  has_must_violation: boolean;
  unverified_must_count: number;
  prefer_score: number;
  matched_cuisines?: string[];
  cuisine_match_count?: number;
  is_estimate: boolean;
  reason_summary: string;
  delta_vs_baseline?: string | null;
}

export interface ConflictOption {
  option_key: string;
  title: string;
  restaurant_id: string;
  restaurant_name: string;
  near_station: string;
  avg_cost_est: number | null;
  max_duration_min: number | null;
  latest_eta: string | null;
  suggested_time: string | null;
  time_delay_min: number;
  commute_over_min?: number;
  budget_over_yuan: number;
  tradeoff_text: string;
  large_delay_warning: boolean;
  affected_member_ids: string[];
  evaluation: RestaurantEval;
}

export interface DecisionResult {
  outcome_type:
    | "recommended"
    | "conflict"
    | "locked_ok"
    | "locked_warning"
    | "no_candidates";
  strategy: SortStrategy;
  effective_budget_max: number | null;
  budget_constraint_note?: string | null;
  recommended: RestaurantEval | null;
  backup: RestaurantEval | null;
  ranked_options: RestaurantEval[];
  eliminated_options: RestaurantEval[];
  conflict_summary?: string | null;
  conflict_options: ConflictOption[];
  fallback_suggestions: string[];
  explanation: string;
}

export interface NavigationLinks {
  amap?: string;
  baidu?: string;
  tencent?: string;
}

export interface DemoResponse {
  is_demo: boolean;
  disclaimer: string;
  target_time: string;
  azhe_delayed: boolean;
  xiaoman_budget_cap: boolean;
  decision: DecisionResult;
  group_message: string;
  final_notice?: string;
  navigation_links: NavigationLinks;
  imported_names?: string[];
}

export interface ActivityLogEntry {
  id: string;
  at: string;
  actor_label: string;
  action: string;
  summary: string;
  privacy_redacted: boolean;
}

export interface ParsedRestaurantCandidate {
  name: string;
  area_hint?: string | null;
  avg_cost_hint?: number | null;
  coord_lng?: number | null;
  coord_lat?: number | null;
  source_pattern: string;
}

export interface VoteCountSummary {
  option_key: string;
  approve: number;
  acceptable: number;
  reject: number;
  is_stale: boolean;
  my_stance?: VoteStance | null;
}

export interface CollabMemberSummary {
  id: string;
  display_name: string;
  role: string;
  status: string;
  duration_min: number | null;
  eta: string | null;
  late_by_min: number;
  has_late_risk: boolean;
}

export interface SoloParticipant {
  id: string;
  display_name: string;
  role: string;
  status: string;
  origin_label: string | null;
  earliest_departure_at: string;
  travel_mode: TravelMode;
  budget_max: number | null;
  budget_level: ConstraintLevel;
  dietary_tags: string[];
  preferred_cuisines?: string[];
  max_commute_min?: number | null;
  row_version?: number;
  private_note: string | null;
}

export interface MyParticipantProfile {
  id: string;
  display_name: string;
  role: string;
  status: string;
  origin_label: string | null;
  earliest_departure_at: string;
  travel_mode: TravelMode;
  budget_max: number | null;
  budget_level: ConstraintLevel;
  dietary_tags: string[];
  dietary_level: ConstraintLevel;
  preferred_cuisines?: string[];
  max_commute_min?: number | null;
  row_version?: number;
  private_note: string | null;
  navigation_links: NavigationLinks;
}

export interface GatheringView {
  id: string;
  share_code: string;
  title: string;
  mode: "solo" | "collab";
  status: string;
  is_demo: boolean;
  city: string;
  revision: number;
  is_stale: boolean;
  target_time: string;
  strict_arrival_time?: boolean;
  dining_duration_min: number;
  cuisine_keywords: string[];
  strategy: SortStrategy;
  locked_restaurant_id: string | null;
  confirmed_restaurant_id: string | null;
  confirmed_time: string | null;
  confirmed_message: string | null;
  invite_enabled: boolean;
  viewer_role?: "host" | "participant";
  participants?: SoloParticipant[];
  participants_summary?: CollabMemberSummary[];
  my_profile?: MyParticipantProfile | null;
  decision: DecisionResult | null;
  votes_summary?: VoteCountSummary[];
  recent_changes?: ActivityLogEntry[];
  navigation_links: NavigationLinks;
  estimate_disclaimer: string;
  host_secret?: string;
  participant_token?: string;
  group_message_draft?: string;
  final_notice_draft?: string | null;
  imported_names?: string[];
}

export interface PublicGatheringSummary {
  share_code: string;
  title: string;
  city: string;
  mode: string;
  status: string;
  target_time: string;
  dining_duration_min: number;
  cuisine_keywords: string[];
  invite_enabled: boolean;
  participants_count: number;
  ready_count: number;
  max_duration_min: number | null;
  confirmed_restaurant_name: string | null;
  confirmed_restaurant_address: string | null;
  confirmed_time: string | null;
}

export interface WeatherAnalysisResponse {
  forecast: {
    adcode: string;
    city_name: string;
    condition_text: string;
    temperature_c: number | null;
    wind_level: number | null;
    forecast_date: string;
    source: string;
    fetched_at: string;
  };
  is_severe: boolean;
  severity_reasons: string[];
  impacted: boolean;
  advice: string;
  mode_alternatives: Array<{
    member_id: string;
    display_name: string;
    current_mode: TravelMode;
    walk_distance_m: number | null;
    transit_duration_min: number | null;
    driving_duration_min: number | null;
    reason: string;
  }>;
  shelter_restaurants: Array<{
    restaurant_id: string;
    name: string;
    near_station: string;
    metro_distance_m: number | null;
    avg_cost_est: number | null;
  }>;
  weather_group_message: string | null;
}

export interface MemoryPreferences {
  default_city: string | null;
  default_origin_label: string | null;
  default_origin_lng: number | null;
  default_origin_lat: number | null;
  default_travel_mode: TravelMode;
  default_budget_max: number | null;
  dietary_tags: string[];
  favorite_poi_ids: string[];
  blocked_poi_ids: string[];
}

export interface MemoryProfileResponse {
  memory_opt_in: boolean;
  has_recovery_code: boolean;
  recovery_code?: string | null;
  preferences: MemoryPreferences | null;
  updated_at?: string;
  stale_days?: number;
  needs_reconfirm?: boolean;
}

export interface AdminMetricsResponse {
  real_gatherings_created: number;
  proposals_generated: number;
  median_seconds_to_first_proposal: number | null;
  confirmation_rate: number;
  group_message_copy_rate: number;
  proposals_confirmed: number;
  group_messages_copied: number;
  recompute_success_rate: number;
  invite_open_to_submit_rate: number;
  withdraw_reasons: Record<string, number>;
  host_retention_30d_rate: number;
  hosts_active_30d: number;
  hosts_returning_30d: number;
  provider_quota: {
    poi_month: string;
    poi_used: number;
    poi_limit: number;
    poi_ratio: number;
    poi_warning: boolean;
    poi_circuit_open: boolean;
    route_day: string;
    route_used: number;
    route_limit: number;
    weather_day: string;
    weather_used: number;
    cache_hits: number;
  };
  demo_events_excluded: number;
}
