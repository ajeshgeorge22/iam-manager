"""Row-level security, least-privilege grants, immutable tables and the audit hash chain."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SHARED = {"organizations"}
IMMUTABLE = ["app.artifact_versions", "app.approval_records", "audit.audit_events"]

WORKER_INSERT = [
    "business_requirements", "technical_requirements", "agent_executions", "agent_findings", "tool_calls", "artifacts", "artifact_versions", "approval_requests",
    "trace_links", "architecture_designs", "authentication_designs", "authorization_designs", "identity_governance_designs", "workload_identity_designs",
    "privileged_access_designs", "modernization_plans", "architecture_roadmaps", "security_assessments", "threat_models", "implementation_artifacts", "policy_artifacts",
    "identity_domains", "architecture_decision_records", "risk_register", "policy_test_results",
]


def upgrade() -> None:
    op.execute("""
    DO $$
    DECLARE t record;
    BEGIN
      FOR t IN SELECT n.nspname, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'organization_id' AND NOT a.attisdropped
               WHERE c.relkind = 'r' AND n.nspname IN ('app', 'audit')
      LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', t.nspname, t.relname);
        EXECUTE format('ALTER TABLE %I.%I FORCE ROW LEVEL SECURITY', t.nspname, t.relname);
        EXECUTE format('CREATE POLICY one_organization ON %I.%I USING (organization_id = current_setting(''app.organization_id'')::uuid)', t.nspname, t.relname);
      END LOOP;
      FOR t IN SELECT unnest(ARRAY['documents', 'chunks']) AS relname
      LOOP
        EXECUTE format('ALTER TABLE knowledge.%I ENABLE ROW LEVEL SECURITY', t.relname);
        EXECUTE format('CREATE POLICY shared_or_own ON knowledge.%I FOR SELECT USING (organization_id IS NULL OR organization_id = current_setting(''app.organization_id'')::uuid)', t.relname);
      END LOOP;
    END $$;
    """)

    # The worker must find work before it knows the organisation. This function returns ids and nothing else.
    op.execute("CREATE POLICY owner_reads_queue ON app.architecture_requests FOR SELECT TO iam_owner USING (true)")
    op.execute("""
    CREATE FUNCTION app.pending_jobs() RETURNS TABLE (organization_id uuid, request_id uuid)
    LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
      SELECT r.organization_id, r.id FROM app.architecture_requests r WHERE r.status IN ('queued', 'running') ORDER BY r.updated_at LIMIT 50
    $$""")
    op.execute("REVOKE ALL ON FUNCTION app.pending_jobs() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION app.pending_jobs() TO iam_worker")

    # Records that prove something cannot be changed, not even by the table owner's ordinary statements.
    op.execute("""
    CREATE FUNCTION app.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege'; END $$""")
    for table in IMMUTABLE:
        op.execute(f"CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION app.refuse_change()")
        op.execute(f"CREATE TRIGGER no_truncate BEFORE TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION app.refuse_change()")

    op.execute("""
    CREATE FUNCTION audit.digest(e audit.audit_events) RETURNS text LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
      SELECT encode(sha256(convert_to(jsonb_build_array(e.prev_hash, e.seq, e.organization_id, e.actor_kind, e.actor, e.action, e.target_kind, e.target_id,
        e.decision, e.details, e.trace_id, extract(epoch FROM e.occurred_at))::text, 'UTF8')), 'hex')
    $$""")
    op.execute("""
    CREATE FUNCTION audit.chain() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    BEGIN
      -- One writer at a time per organisation. Each organisation counts 1, 2, 3, so a missing number means a missing record.
      PERFORM pg_advisory_xact_lock(hashtextextended('audit' || NEW.organization_id::text, 0));
      NEW.occurred_at := clock_timestamp();
      SELECT seq + 1, hash INTO NEW.seq, NEW.prev_hash FROM audit.audit_events WHERE organization_id = NEW.organization_id ORDER BY seq DESC LIMIT 1;
      NEW.seq := coalesce(NEW.seq, 1);
      NEW.prev_hash := coalesce(NEW.prev_hash, '');
      NEW.hash := audit.digest(NEW);
      RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER chain BEFORE INSERT ON audit.audit_events FOR EACH ROW EXECUTE FUNCTION audit.chain()")
    op.execute("""
    CREATE FUNCTION audit.verify() RETURNS TABLE (checked bigint, first_broken bigint) LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
      SELECT count(*), min(seq) FILTER (WHERE hash <> expected OR prev_hash <> previous OR seq <> position)
      FROM (SELECT e.seq, e.hash, e.prev_hash, audit.digest(e) AS expected, coalesce(lag(e.hash) OVER (ORDER BY e.seq), '') AS previous,
            row_number() OVER (ORDER BY e.seq) AS position FROM audit.audit_events e) x
    $$""")

    for role in ("iam_api", "iam_worker", "iam_promoter", "iam_lab"):
        op.execute(f"GRANT USAGE ON SCHEMA app, audit TO {role}")
        op.execute(f"GRANT SELECT ON app.organizations TO {role}")
        op.execute(f"GRANT INSERT ON audit.audit_events TO {role}")
        # Needed so that an insert can return the record number; row security still limits what is visible.
        op.execute(f"GRANT SELECT ON audit.audit_events TO {role}")
    op.execute("GRANT EXECUTE ON FUNCTION audit.verify(), audit.digest(audit.audit_events) TO iam_api")

    op.execute("GRANT USAGE ON SCHEMA knowledge TO iam_api, iam_worker")
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA app, knowledge TO iam_api, iam_worker")
    op.execute("REVOKE SELECT ON app.alembic_version FROM iam_api, iam_worker")

    # The API records people's decisions. It cannot write designs.
    op.execute("GRANT INSERT ON app.users, app.user_roles, app.architecture_requests, app.approval_records, app.registered_agents TO iam_api")
    op.execute("GRANT UPDATE ON app.users, app.architecture_requests, app.approval_requests, app.registered_agents TO iam_api")
    op.execute("GRANT DELETE ON app.user_roles TO iam_api")

    # The worker writes designs. It has no permission to write an approval record.
    op.execute("GRANT INSERT ON " + ", ".join(f"app.{t}" for t in WORKER_INSERT) + " TO iam_worker")
    op.execute("GRANT UPDATE ON app.architecture_requests, app.agent_executions, app.approval_requests, app.artifacts TO iam_worker")
    op.execute("GRANT DELETE ON app.business_requirements, app.technical_requirements, app.identity_domains, app.architecture_decision_records, app.risk_register TO iam_worker")

    op.execute("GRANT SELECT ON app.artifacts, app.artifact_versions, app.approval_requests, app.approval_records, app.users, app.policy_artifacts TO iam_promoter")
    op.execute("GRANT UPDATE (attributes) ON app.policy_artifacts TO iam_promoter")

    # The sample inventory service reads agent registrations with a login that Vault creates for a few minutes.
    op.execute("GRANT USAGE ON SCHEMA app TO inventory_app")
    op.execute("GRANT SELECT ON app.organizations TO inventory_app")
    op.execute("GRANT SELECT (organization_id, spiffe_id, status, scopes, expires_at) ON app.registered_agents TO inventory_app")

    # The lab may suspend its own demo agent and nothing else.
    op.execute("GRANT SELECT ON app.registered_agents, app.evaluation_results TO iam_lab")
    op.execute("GRANT INSERT ON app.evaluation_results TO iam_lab")
    op.execute("GRANT UPDATE (status, updated_at) ON app.registered_agents TO iam_lab")
    op.execute("CREATE POLICY lab_demo_agent_only ON app.registered_agents AS RESTRICTIVE FOR UPDATE TO iam_lab USING (name = 'replenishment') WITH CHECK (status IN ('active', 'suspended'))")


def downgrade() -> None:
    raise NotImplementedError("Security controls are not removed automatically. Restore a backup instead.")
