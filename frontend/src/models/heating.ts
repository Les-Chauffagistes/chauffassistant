export type TimeSlot = { start: string; end: string; target: number };
export type Building = {
  kind: string;
  insulation: string;
  location: string;
  latitude: number | null;
  longitude: number | null;
  weather: boolean;
};
export type Profile = {
  area: number;
  height: number;
  other_heating: string;
  other_watts: number;
  other_known: boolean;
  inertia: number;
};
export type Zone = {
  schedule: TimeSlot[];
  id: string;
  name: string;
  house_id: string;
  room_ids: string[];
  master_id: string;
  enabled: boolean;
  target: number | null;
};
export type PresetLevel = { id: string; watts: number };
export type Config = {
  schedule: TimeSlot[];
  timezone: string;
  preset_profiles: Record<string, PresetLevel[]>;
  preset_hold_seconds: number;
  recovery_minutes: number;
  anticipation_minutes: number;
  enabled: boolean;
  mode: string;
  target: number;
  band: number;
  max_temperature: number;
  interval_seconds: number;
  buildings: Record<string, Building>;
  rooms: Record<string, Profile>;
  zones: Zone[];
};
export type Decision = {
  preset?: string;
  reason?: string;
  id: string;
  name: string;
  watts: number;
  status: string;
  error?: string;
};
export type State = {
  maintenance_watts?: number;
  raw_demand_watts?: number;
  trend_c_per_hour?: number;
  forecast_temperature?: number | null;
  id: string;
  name: string;
  time: string;
  temperature: number | null;
  target: number;
  master_id: string;
  state: string;
  reason: string;
  demand_watts: number;
  power_watts: number;
  power_available: boolean;
  loss_wk: number;
  capacity_whk: number;
  learning_windows: number;
  learning_reason: string;
  weather: {
    temperature: number | null;
    source: string;
    time: string;
    error?: string;
  };
  decisions: Decision[];
};
export type Place = {
  name: string;
  latitude: number;
  longitude: number;
  admin1?: string;
  country?: string;
};
