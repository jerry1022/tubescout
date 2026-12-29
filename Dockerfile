FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN --mount=type=secret,id=ca,target=/run/secrets/ca if [ -s /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; pip install --no-cache-dir . && mkdir /data && chown 10001:10001 /data
ENV TUBESCOUT_DB=/data/tubescout.db HOME=/data
USER 10001:10001
EXPOSE 8787
ENTRYPOINT ["tubescout"]
CMD ["serve","--container"]
