FROM docker:29.1-cli@sha256:931f63d7100eb6734405d92d8bd9f4aa708c587510e5cc673bb9ac196a3d733f
RUN apk add --no-cache python3 py3-yaml
WORKDIR /opt/nc34
COPY provisioner.py provision_apps.py provision_context_agent.py app-packages.lock.yaml context-agent.lock.yaml context-agent-info.xml build-manifest.json LICENSE ./
ENTRYPOINT ["python3", "/opt/nc34/provisioner.py"]
