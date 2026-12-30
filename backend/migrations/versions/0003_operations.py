"""Owner accounts of agents, removal of old requests, and a login for maintenance jobs."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE app.registered_agents ADD COLUMN owner_account text")

    # Deleting stays impossible, except inside purge_request below. Changing is never possible.
    op.execute("""
    CREATE OR REPLACE FUNCTION app.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'DELETE' AND TG_TABLE_SCHEMA = 'app' AND current_user = 'iam_owner' AND coalesce(current_setting('app.purging', true), '') <> '' THEN
        RETURN OLD;
      END IF;
      RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
    END $$""")

    # Runs as the table owner. Row security still applies, so it works on the caller's organisation only.
    # It returns what was removed as hashes, which the caller writes to the audit trail.
    op.execute("""
    CREATE FUNCTION app.purge_request(target uuid) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    DECLARE state text; evidence jsonb; t record;
    BEGIN
      SELECT r.status INTO state FROM app.architecture_requests r
        WHERE r.id = target AND r.organization_id = current_setting('app.organization_id')::uuid FOR UPDATE;
      IF state IS NULL THEN RAISE EXCEPTION 'request not found'; END IF;
      IF state NOT IN ('completed', 'rejected', 'cancelled', 'needs_attention') THEN RAISE EXCEPTION 'request is still open'; END IF;
      IF EXISTS (SELECT 1 FROM app.policy_artifacts p WHERE p.request_id = target AND p.attributes->>'status' = 'live') THEN
        RAISE EXCEPTION 'the live policy comes from this request';
      END IF;
      SELECT coalesce(jsonb_agg(jsonb_build_object('kind', a.kind, 'version', v.version, 'sha256', v.sha256,
               'decision', d.decision, 'decided_at', d.created_at) ORDER BY v.created_at), '[]') INTO evidence
        FROM app.artifacts a JOIN app.artifact_versions v ON v.artifact_id = a.id LEFT JOIN app.approval_records d ON d.artifact_version_id = v.id
        WHERE a.request_id = target;

      PERFORM set_config('app.purging', target::text, true);
      DELETE FROM app.approval_records USING app.artifact_versions v, app.artifacts a
        WHERE approval_records.artifact_version_id = v.id AND v.artifact_id = a.id AND a.request_id = target;
      DELETE FROM app.approval_requests USING app.artifact_versions v, app.artifacts a
        WHERE approval_requests.artifact_version_id = v.id AND v.artifact_id = a.id AND a.request_id = target;
      DELETE FROM app.agent_findings WHERE request_id = target;
      DELETE FROM app.tool_calls WHERE request_id = target;
      -- Every other table that belongs to a request, those that point at a version first.
      FOR t IN SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'app'
               JOIN pg_attribute x ON x.attrelid = c.oid AND x.attname = 'request_id' AND NOT x.attisdropped
               WHERE c.relkind = 'r' AND c.relname NOT IN ('artifacts', 'approval_requests')
      LOOP
        EXECUTE format('DELETE FROM app.%I WHERE request_id = $1', t.relname) USING target;
      END LOOP;
      DELETE FROM app.artifact_versions USING app.artifacts a WHERE artifact_versions.artifact_id = a.id AND a.request_id = target;
      DELETE FROM app.artifacts WHERE request_id = target;
      DELETE FROM app.architecture_requests WHERE id = target;
      DELETE FROM graph.checkpoint_writes WHERE thread_id = target::text;
      DELETE FROM graph.checkpoint_blobs WHERE thread_id = target::text;
      DELETE FROM graph.checkpoints WHERE thread_id = target::text;
      PERFORM set_config('app.purging', '', true);
      RETURN evidence;
    END $$""")
    op.execute("REVOKE ALL ON FUNCTION app.purge_request(uuid) FROM PUBLIC")

    op.execute("GRANT USAGE ON SCHEMA app, audit TO iam_maintenance")
    op.execute("GRANT SELECT ON app.organizations, app.registered_agents, app.architecture_requests, app.policy_artifacts, audit.audit_events TO iam_maintenance")
    op.execute("GRANT INSERT ON audit.audit_events TO iam_maintenance")
    op.execute("GRANT UPDATE (status, updated_at) ON app.registered_agents TO iam_maintenance")
    # It can stop an agent. It cannot bring one back.
    op.execute("CREATE POLICY maintenance_only_suspends ON app.registered_agents AS RESTRICTIVE FOR UPDATE TO iam_maintenance USING (status = 'active') WITH CHECK (status = 'suspended')")
    op.execute("GRANT EXECUTE ON FUNCTION app.purge_request(uuid), audit.verify(), audit.digest(audit.audit_events) TO iam_maintenance")


def downgrade() -> None:
    raise NotImplementedError("Security controls are not removed automatically. Restore a backup instead.")
