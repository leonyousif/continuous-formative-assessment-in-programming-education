FROM maven:3.9.15-eclipse-temurin-17 AS java
FROM python:3.14.3-slim-bookworm
COPY --from=java /opt/java/openjdk /opt/java/openjdk
COPY --from=java /usr/share/maven /usr/share/maven
ENV JAVA_HOME=/opt/java/openjdk PATH="/opt/java/openjdk/bin:/usr/share/maven/bin:${PATH}" \
    TASK2_MAJORDOMO=/tmp/majordomo ZITA_SOURCE=/tmp/Zita
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
COPY integration_feasibility/task2/scripts/*.py integration_feasibility/task2/scripts/
COPY integration_feasibility/task2/fixtures integration_feasibility/task2/fixtures
COPY integration_feasibility/task2/evidence/analysis integration_feasibility/task2/evidence/analysis
COPY docker/analysis/run.sh /run-analysis
ENTRYPOINT ["sh", "/run-analysis"]
