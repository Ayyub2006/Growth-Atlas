-- Plan 2 Task 4: admin accounts, sessions and the login rate limit.
-- Each admin has THEIR OWN database login role (admin_<name>, member of atlas_admin) so that
-- pii.read_contact logs the real actor (session_user). These tables hold credentials: only the
-- auth service role (member of atlas_admin_auth) may touch them; admins and the public cannot.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'atlas_admin_auth') THEN
    CREATE ROLE atlas_admin_auth NOLOGIN;
  END IF;
END $$;

CREATE TABLE admin_user (
  name text PRIMARY KEY CHECK (name ~ '^[a-z][a-z0-9]{1,24}$'),
  pw_hash text NOT NULL,               -- argon2id
  totp_secret_enc bytea NOT NULL,      -- Fernet ciphertext; the key lives only in .env
  db_role text NOT NULL UNIQUE,
  active boolean NOT NULL DEFAULT true,
  last_totp_step bigint NOT NULL DEFAULT 0,  -- replay guard: a code is usable once
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (db_role = 'admin_' || name)
);

CREATE TABLE admin_login_failure (
  id bigserial PRIMARY KEY,
  ip text NOT NULL,
  username text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX admin_login_failure_ip_idx ON admin_login_failure(ip, at);
CREATE INDEX admin_login_failure_user_idx ON admin_login_failure(username, at);

CREATE TABLE admin_session (
  token_hash text PRIMARY KEY,         -- sha256 of the cookie token; the token itself is never stored
  admin_name text NOT NULL REFERENCES admin_user(name) ON DELETE CASCADE,
  csrf_token text NOT NULL,
  ip text,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL
);
CREATE INDEX admin_session_expiry_idx ON admin_session(expires_at);

GRANT SELECT ON admin_user TO atlas_admin_auth;
GRANT UPDATE (last_totp_step) ON admin_user TO atlas_admin_auth;
GRANT SELECT, INSERT, DELETE ON admin_login_failure, admin_session TO atlas_admin_auth;
GRANT USAGE ON SEQUENCE admin_login_failure_id_seq TO atlas_admin_auth;
GRANT USAGE ON SCHEMA public TO atlas_admin_auth;
