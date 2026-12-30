# Image for one throwaway job. It contains tools only: no credentials and no network at run time.
FROM openpolicyagent/opa:1.23.3-static@sha256:897ef5d4b6620fdefbf24cc2bcb82d1fddc66d0f89235f4ca723710b722323a2 AS opa
FROM hashicorp/terraform:1.17.3@sha256:6d6999dfef9c3b8c2e2b34bd13cd8c5f856b17565933d505c62add4893891a0f AS terraform
COPY sandbox/job/providers.tf /src/providers.tf
RUN cd /src && terraform providers mirror -platform=linux_amd64 /mirror

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY sandbox/job/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock && pip uninstall -y pip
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
