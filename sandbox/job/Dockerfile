# Image for one throwaway job. It contains tools only: no credentials and no network at run time.
FROM openpolicyagent/opa:1.23.2-static AS opa
FROM hashicorp/terraform:1.15 AS terraform
COPY sandbox/job/providers.tf /src/providers.tf
RUN cd /src && terraform providers mirror -platform=linux_amd64 /mirror

FROM python:3.12-slim
RUN pip install --no-cache-dir pytest==9.2.0 fastapi==0.170.5 httpx==0.29.0 "pyjwt[crypto]==2.15.1"
COPY --from=opa /opa /usr/local/bin/opa
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY --from=terraform /mirror /opt/mirror
# Unpacked providers are used in place. The job's own folder does not allow programs to run.
RUN cd /opt/mirror/registry.terraform.io/keycloak/keycloak && python -c "import glob,zipfile; [zipfile.ZipFile(z).extractall(z.split('_')[1]+'/linux_amd64') for z in glob.glob('*.zip')]" && rm -f *.zip *.json && chmod -R a+rx .
RUN printf 'provider_installation {\n  filesystem_mirror { path = "/opt/mirror" }\n}\n' > /opt/terraform.rc \
 && opa capabilities --current | python -c "import json,sys; c=json.load(sys.stdin); no={'http.send','net.lookup_ip_addr','opa.runtime'}; c['builtins']=[b for b in c['builtins'] if b['name'] not in no]; c['allow_net']=[]; json.dump(c, open('/opt/capabilities.json','w'))"
COPY policies/invariants /opt/invariants
COPY sandbox/job/run.py /opt/run.py
RUN chmod -R a+rX /opt
ENV TF_CLI_CONFIG_FILE=/opt/terraform.rc CHECKPOINT_DISABLE=1 PYTHONDONTWRITEBYTECODE=1 HOME=/work
USER 65534:65534
ENTRYPOINT ["python", "-I", "/opt/run.py"]
