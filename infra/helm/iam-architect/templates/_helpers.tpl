{{- define "labels" -}}
app.kubernetes.io/name: {{ .name }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/part-of: iam-architect
{{- end }}

{{- define "podSecurity" -}}
runAsNonRoot: true
runAsUser: {{ . }}
runAsGroup: {{ . }}
fsGroup: {{ . }}
seccompProfile: { type: RuntimeDefault }
{{- end }}

{{- define "containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: [ALL] }
{{- end }}

{{- define "image" -}}
{{ .repository }}{{ if .digest }}@{{ .digest }}{{ else }}:{{ .tag }}{{ end }}
{{- end }}

{{- define "scheme" -}}{{ ternary "https" "http" .Values.internalTls.enabled }}{{- end }}

{{- define "spread" -}}
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: ScheduleAnyway
    labelSelector: { matchLabels: { app.kubernetes.io/name: {{ .name }}, app.kubernetes.io/instance: {{ .root.Release.Name }} } }
    # Count only the new pods of an update. Otherwise both new copies can end up on the same machine.
    matchLabelKeys: [pod-template-hash]
{{- end }}

{{- /* Settings that every Python service checks at start. In production they refuse to run with an unsafe value. */ -}}
{{- define "pythonEnv" -}}
- { name: ENVIRONMENT, value: production }
- { name: SERVICE_NAME, value: {{ .name }} }
- { name: OPA_URL, value: "{{ include "scheme" .root }}://opa:8181" }
- { name: PROMOTER_URL, value: "{{ include "scheme" .root }}://promoter:8000" }
- { name: SANDBOX_URL, value: "{{ include "scheme" .root }}://sandbox-runner:8000" }
- { name: OIDC_ISSUER, value: {{ .root.Values.oidc.issuer | quote }} }
- { name: OIDC_JWKS_URL, value: {{ .root.Values.oidc.jwksUrl | quote }} }
- { name: LLM_PROVIDER, value: {{ .root.Values.llm.provider }} }
- { name: LLM_MODEL, value: {{ .root.Values.llm.model }} }
- { name: ALLOW_SCRIPTED_MODEL, value: {{ .root.Values.llm.allowScripted | quote }} }
- { name: ORGANIZATIONS, value: {{ .root.Values.organizations | toJson | quote }} }
- { name: POLICY_OWNER, value: {{ .root.Values.policyOwner }} }
- { name: SPIFFE_TRUST_DOMAIN, value: {{ .root.Values.spiffeTrustDomain }} }
- { name: SAMPLE_DATA, value: "false" }
- { name: TRUST_DIR, value: /etc/iam/ca }
{{- with .root.Values.otlpEndpoint }}
- { name: OTLP_ENDPOINT, value: {{ . | quote }} }
{{- end }}
{{- range $k, $v := .root.Values.settings }}
- { name: {{ $k }}, value: {{ $v | quote }} }
{{- end }}
{{- end }}

{{- define "caVolume" -}}
- name: ca
  projected:
    sources:
      {{- if and .root.Values.internalTls.enabled (not .early) }}
      # Only the certificate is mounted, not the key that is in the same Secret.
      - secret: { name: internal-ca, items: [{ key: ca.crt, path: internal.crt }] }
      {{- end }}
      {{- with .root.Values.trustedCa.secret }}
      - secret: { name: {{ . }}, items: [{ key: ca.crt, path: extra.crt }] }
      {{- end }}
{{- end }}

{{- define "tlsVolume" -}}
- { name: tls, secret: { secretName: {{ . }}-tls, defaultMode: 0440 } }
{{- end }}
