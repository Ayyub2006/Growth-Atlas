-- Console: every staged table (newest delivery of each) with its row count, for the data-coverage card. Admin + live session + fresh authenticator step-up, checked here.
-- Table names and counts only: no row content.
CREATE FUNCTION members.admin_data_tables(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('table', staging_table, 'rows', rows_loaded, 'drop_id', drop_id, 'class', classified_as, 'received_at', received_at) ORDER BY staging_table)
                   FROM (SELECT DISTINCT ON (r.staging_table) r.staging_table, r.rows_loaded, r.drop_id, r.classified_as, d.received_at
                         FROM intake.receipt r JOIN intake.drop d ON d.id = r.drop_id WHERE r.staging_table IS NOT NULL
                         ORDER BY r.staging_table, d.received_at DESC) t), '[]'::jsonb);
END $$;
REVOKE ALL ON FUNCTION members.admin_data_tables(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_data_tables(bytea) TO atlas_public;
