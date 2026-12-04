BEGIN;
CREATE TABLE IF NOT EXISTS schema_migrations (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS devices (
 id text PRIMARY KEY, name text NOT NULL, type text NOT NULL,
 manufacturer text NOT NULL, model text NOT NULL, driver text NOT NULL,
 ip_address inet, online boolean NOT NULL DEFAULT false, last_seen timestamptz,
 control_mode text NOT NULL DEFAULT 'manual' CHECK (control_mode IN ('manual','auto')),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS rooms (
 id text PRIMARY KEY, name text NOT NULL,
 sensor_strategy text NOT NULL DEFAULT 'primary' CHECK (sensor_strategy IN ('primary','average')),
 thermostat_configuration jsonb NOT NULL DEFAULT '{"enabled":false,"mode":"off","targetTemperature":20,"hysteresis":0.3}'
);
CREATE TABLE IF NOT EXISTS heating_devices (
 device_id text PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
 room_id text REFERENCES rooms(id) ON DELETE SET NULL,
 min_heat_watts integer NOT NULL CHECK (min_heat_watts >= 0),
 max_heat_watts integer NOT NULL CHECK (max_heat_watts >= min_heat_watts), enabled boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS temperature_sensors (
 device_id text PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
 room_id text REFERENCES rooms(id) ON DELETE SET NULL, temperature double precision, last_seen timestamptz
);
CREATE TABLE IF NOT EXISTS metrics (
 timestamp timestamptz NOT NULL, device_id text REFERENCES devices(id) ON DELETE CASCADE,
 room_id text REFERENCES rooms(id) ON DELETE CASCADE, values jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS metrics_timestamp_idx ON metrics(timestamp);
INSERT INTO schema_migrations(version) VALUES (1) ON CONFLICT DO NOTHING;
COMMIT;
