-- Admin listing explorer (Nash 2026-12-10): every individual portal listing, with its full captured detail, price history and (once MacPc delivers
-- them) its contact details. Admin-only; the public site stays aggregates-only. Listing-site names never reach the browser (labels Source A, B, ...).
-- Contacts live ONLY here, encrypted with the vault key, readable one at a time with a stated reason, every read logged (same rules as pii.contact).
CREATE TABLE IF NOT EXISTS ext_macpc.listing_detail (
    lkey             text PRIMARY KEY,                -- source_id:listing_type:native id (one row per advert, the newest capture wins); internal, carries the raw source id
    ref              text GENERATED ALWAYS AS (md5(lkey)) STORED, -- the opaque id the browser sees
    source_id        text NOT NULL,                   -- raw, never sent to the browser
    listing_type     text NOT NULL,                   -- sale | rent | commercial_sale ...
    state            text NOT NULL DEFAULT 'Gujarat',
    city             text,
    locality         text,
    locality_key     text,
    property_type    text,
    segment          text,
    title            text,
    price_inr        numeric,
    price_low        numeric,
    price_high       numeric,
    price_basis      text,
    price_per_sqft   numeric,
    area_sqft        numeric,
    area_kind        text,
    bhk              text,
    listed_date      text,
    link             text,                            -- the advert's own link as captured (path or URL)
    native_id        text,
    usable           boolean,
    issues           text,
    needs_review     boolean,
    extra            jsonb,
    first_seen       timestamptz,
    last_seen        timestamptz,
    drop_id          text NOT NULL,
    loaded_at        timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS listing_detail_ref_idx ON ext_macpc.listing_detail (ref);
CREATE INDEX IF NOT EXISTS listing_detail_city_idx ON ext_macpc.listing_detail (city, listing_type);
CREATE INDEX IF NOT EXISTS listing_detail_price_idx ON ext_macpc.listing_detail (price_inr);
CREATE INDEX IF NOT EXISTS listing_detail_title_idx ON ext_macpc.listing_detail USING gin (to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(locality, '')));

CREATE TABLE IF NOT EXISTS ext_macpc.listing_observation (
    lkey         text NOT NULL,
    observed_on  date NOT NULL,
    price_inr    numeric,
    area_sqft    numeric,
    PRIMARY KEY (lkey, observed_on)
);

-- Contacts per listing (empty until MacPc delivers them). Encrypted; plaintext never leaves through a SELECT, only through listing_contact_read().
CREATE TABLE IF NOT EXISTS pii.listing_contact (
    id            bigserial PRIMARY KEY,
    lkey          text NOT NULL,
    kind          text NOT NULL CHECK (kind IN ('phone', 'email', 'whatsapp')),
    value_enc     bytea NOT NULL,
    value_hash    bytea NOT NULL,
    contact_name  text,
    contact_role  text,
    company_name  text,
    agent_reg_no  text,
    observed_at   timestamptz,
    first_seen    timestamptz NOT NULL DEFAULT now(),
    retain_until  date NOT NULL DEFAULT (current_date + 180),
    UNIQUE (lkey, kind, value_hash)
);
CREATE TABLE IF NOT EXISTS pii.listing_contact_access (
    contact_id bigint NOT NULL, who text NOT NULL, reason text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION pii.put_listing_contact(p_lkey text, p_kind text, p_value text, p_name text, p_role text, p_company text, p_reg text, p_observed timestamptz)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pii, public, pg_temp AS $$
DECLARE v bigint;
BEGIN
  INSERT INTO pii.listing_contact(lkey, kind, value_enc, value_hash, contact_name, contact_role, company_name, agent_reg_no, observed_at)
  VALUES (p_lkey, p_kind, pgp_sym_encrypt(p_value, pii._key()), digest(p_value, 'sha256'), p_name, p_role, p_company, p_reg, p_observed)
  ON CONFLICT (lkey, kind, value_hash) DO UPDATE SET observed_at = GREATEST(pii.listing_contact.observed_at, EXCLUDED.observed_at),
       retain_until = current_date + 180, contact_name = COALESCE(EXCLUDED.contact_name, pii.listing_contact.contact_name)
  RETURNING id INTO v;
  RETURN v;
END $$;

-- ---- admin reads (admin session + fresh step-up checked inside, like every members.admin_* function) ----
CREATE FUNCTION members.admin_listing_search(p_hash bytea, p_q text DEFAULT '', p_city text DEFAULT '', p_type text DEFAULT '', p_source text DEFAULT '',
    p_min numeric DEFAULT NULL, p_max numeric DEFAULT NULL, p_bhk text DEFAULT '', p_usable text DEFAULT '', p_sort text DEFAULT 'recent',
    p_limit int DEFAULT 50, p_offset int DEFAULT 0) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE out jsonb; lim int := LEAST(GREATEST(coalesce(p_limit, 50), 1), 200);
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  WITH f AS (
    SELECT d.* FROM ext_macpc.listing_detail d
    WHERE (coalesce(p_city, '') = '' OR lower(d.city) = lower(p_city))
      AND (coalesce(p_type, '') = '' OR d.listing_type = p_type)
      AND (coalesce(p_source, '') = '' OR d.source_id = p_source)
      AND (p_min IS NULL OR d.price_inr >= p_min) AND (p_max IS NULL OR d.price_inr <= p_max)
      AND (coalesce(p_bhk, '') = '' OR d.bhk = p_bhk)
      AND (coalesce(p_usable, '') = '' OR d.usable = (p_usable = 'yes'))
      AND (coalesce(p_q, '') = '' OR to_tsvector('simple', coalesce(d.title, '') || ' ' || coalesce(d.locality, '')) @@ plainto_tsquery('simple', p_q)
           OR d.native_id = p_q OR d.ref = p_q))
  SELECT jsonb_build_object('total', (SELECT count(*) FROM f), 'rows', coalesce((SELECT jsonb_agg(q.r ORDER BY q.o) FROM (
    SELECT jsonb_build_object('ref', l.ref, 'source_id', l.source_id, 'listing_type', l.listing_type, 'city', l.city, 'locality', l.locality,
        'property_type', l.property_type, 'title', l.title, 'price_inr', l.price_inr, 'price_per_sqft', l.price_per_sqft, 'area_sqft', l.area_sqft,
        'bhk', l.bhk, 'usable', l.usable, 'last_seen', l.last_seen,
        'contacts', (SELECT count(*) FROM pii.listing_contact c WHERE c.lkey = l.lkey)) AS r,
      row_number() OVER (ORDER BY CASE p_sort WHEN 'price_asc' THEN l.price_inr END ASC NULLS LAST, CASE p_sort WHEN 'price_desc' THEN l.price_inr END DESC NULLS LAST,
        l.last_seen DESC NULLS LAST, l.ref) AS o
    FROM f l ORDER BY o LIMIT lim OFFSET greatest(coalesce(p_offset, 0), 0)) q), '[]'::jsonb)) INTO out;
  RETURN out;
END $$;

CREATE FUNCTION members.admin_listing_facets(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'total', (SELECT count(*) FROM ext_macpc.listing_detail),
    'with_contacts', (SELECT count(DISTINCT lkey) FROM pii.listing_contact),
    'cities', coalesce((SELECT jsonb_agg(x ORDER BY x->>'n' DESC) FROM (SELECT jsonb_build_object('city', city, 'n', count(*)) x FROM ext_macpc.listing_detail WHERE city IS NOT NULL GROUP BY city ORDER BY count(*) DESC LIMIT 60) s), '[]'::jsonb),
    'types', coalesce((SELECT jsonb_agg(DISTINCT listing_type) FROM ext_macpc.listing_detail), '[]'::jsonb),
    'sources', coalesce((SELECT jsonb_agg(DISTINCT source_id) FROM ext_macpc.listing_detail), '[]'::jsonb),
    'bhks', coalesce((SELECT jsonb_agg(b ORDER BY b) FROM (SELECT DISTINCT bhk AS b FROM ext_macpc.listing_detail WHERE bhk IS NOT NULL) t), '[]'::jsonb));
END $$;

CREATE FUNCTION members.admin_listing_get(p_hash bytea, p_ref text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE d ext_macpc.listing_detail;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT * INTO d FROM ext_macpc.listing_detail WHERE ref = p_ref;
  IF NOT FOUND THEN RETURN NULL; END IF;
  RETURN jsonb_build_object('listing', to_jsonb(d) - 'loaded_at' - 'lkey',
    'history', coalesce((SELECT jsonb_agg(jsonb_build_object('on', o.observed_on, 'price_inr', o.price_inr, 'area_sqft', o.area_sqft) ORDER BY o.observed_on)
                          FROM ext_macpc.listing_observation o WHERE o.lkey = d.lkey), '[]'::jsonb),
    'contacts', coalesce((SELECT jsonb_agg(jsonb_build_object('id', c.id, 'kind', c.kind, 'name', c.contact_name, 'role', c.contact_role,
                          'company', c.company_name, 'agent_reg_no', c.agent_reg_no, 'observed_at', c.observed_at) ORDER BY c.id)
                          FROM pii.listing_contact c WHERE c.lkey = d.lkey), '[]'::jsonb));
END $$;

-- One contact value at a time, with a reason; the read is logged (who, why, when) and the admin write log gets a row.
CREATE FUNCTION members.admin_listing_contact_reveal(p_hash bytea, p_contact bigint, p_reason text) RETURNS text
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, members, pii, public, pg_temp AS $$
DECLARE v text; a bigint;
BEGIN
  a := members._admin(p_hash);
  IF a IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF coalesce(btrim(p_reason), '') = '' THEN RAISE EXCEPTION 'a reason is required to read a contact'; END IF;
  SELECT pgp_sym_decrypt(value_enc, pii._key()) INTO v FROM pii.listing_contact WHERE id = p_contact;
  IF v IS NULL THEN RETURN NULL; END IF;
  INSERT INTO pii.listing_contact_access(contact_id, who, reason) VALUES (p_contact, session_user, p_reason);
  PERFORM members._admin_log(a, 'POST /admin/listings/contact/reveal', p_contact::text, jsonb_build_object('reason', p_reason));
  RETURN v;
END $$;

REVOKE ALL ON FUNCTION members.admin_listing_search(bytea, text, text, text, text, numeric, numeric, text, text, text, int, int), members.admin_listing_facets(bytea),
  members.admin_listing_get(bytea, text), members.admin_listing_contact_reveal(bytea, bigint, text), pii.put_listing_contact(text, text, text, text, text, text, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_listing_search(bytea, text, text, text, text, numeric, numeric, text, text, text, int, int), members.admin_listing_facets(bytea),
  members.admin_listing_get(bytea, text), members.admin_listing_contact_reveal(bytea, bigint, text) TO atlas_public;
