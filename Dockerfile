ARG ALPINE_IMAGE=alpine:3.22@sha256:2e0b81d60597f449baa56dc25d355367869d2dca4cd57e866f1e2b52af3eb55f
FROM ${ALPINE_IMAGE} AS source

ARG BOT_API_REVISION=e3e9dd8e5b3d7ab8537cd5a10dc31d5ffa8f82d1

ARG APK_REFRESH_ID=local-unqualified
RUN test -n "$APK_REFRESH_ID" && apk upgrade --no-cache && apk add --no-cache alpine-sdk linux-headers git zlib-dev openssl-dev gperf cmake
RUN mkdir -p /usr/share/tg-selfhost-botapi && apk info -v | sort > /usr/share/tg-selfhost-botapi/build-packages.txt
WORKDIR /usr/src/telegram-bot-api
# Pin the official source so upstream changes cannot silently drop the header.
RUN git init . \
 && git remote add origin https://github.com/tdlib/telegram-bot-api.git \
 && git fetch --depth 1 origin ${BOT_API_REVISION} \
 && git checkout --detach FETCH_HEAD \
 && git submodule update --init --recursive --depth 1
COPY patches/webhook-user-agent.patch /tmp/webhook-user-agent.patch
RUN git apply --check /tmp/webhook-user-agent.patch \
 && git apply /tmp/webhook-user-agent.patch \
 && git diff --check
COPY patches/botapi-secrets-redaction.patch /tmp/botapi-secrets-redaction.patch
RUN git apply --check /tmp/botapi-secrets-redaction.patch \
 && git apply /tmp/botapi-secrets-redaction.patch \
 && git diff --check
COPY tools/fixtures/issue17_security/botapi_log_driver.cpp /tmp/botapi_log_driver.cpp
RUN printf '\nadd_executable(botapi-privacy-driver /tmp/botapi_log_driver.cpp telegram-bot-api/Query.cpp telegram-bot-api/Stats.cpp)\ntarget_include_directories(botapi-privacy-driver PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})\ntarget_link_libraries(botapi-privacy-driver PRIVATE memprof tdactor tdcore tddb tdnet tdutils)\n' >> CMakeLists.txt

COPY tools/webhook_sender /opt/webhook_sender
RUN printf '\nadd_subdirectory(/opt/webhook_sender webhook_sender)\n' >> CMakeLists.txt

FROM source AS build
# One job limits peak memory consumption when building TDLib on a VPS.
ARG BUILD_JOBS=1
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr/local \
 && cmake --build build --target install -j ${BUILD_JOBS} \
 && cmake --build build --target botapi-privacy-driver -j ${BUILD_JOBS} \
 && build/botapi-privacy-driver \
 && strip /usr/local/bin/telegram-bot-api

FROM ${ALPINE_IMAGE} AS runtime-base
# Reserve the IDs used by existing data mounts before Alpine allocates system groups.
RUN addgroup -g 101 -S telegram-bot-api \
 && adduser -S -D -H -u 101 -h /var/lib/telegram-bot-api -s /sbin/nologin -G telegram-bot-api telegram-bot-api
ARG BOT_API_REVISION=e3e9dd8e5b3d7ab8537cd5a10dc31d5ffa8f82d1
# Public recipe fingerprint, stored in image metadata.
ARG BUILD_FINGERPRINT=local
ARG APK_REFRESH_ID=local-unqualified
ARG WRAPPER_REVISION=unqualified
ARG BOT_API_VERSION=unqualified
LABEL org.opencontainers.image.source="https://github.com/ichinya/tg-selfhost-botapi" \
      org.opencontainers.image.revision="${BOT_API_REVISION}" \
      io.tg-selfhost.wrapper-revision="${WRAPPER_REVISION}" \
      org.opencontainers.image.version="${BOT_API_VERSION}" \
      io.tg-selfhost.apk-refresh="${APK_REFRESH_ID}" \
      org.opencontainers.image.licenses="BSL-1.0" \
      io.tg-selfhost.bot-api-revision="${BOT_API_REVISION}" \
      io.tg-selfhost.build-key="${BUILD_FINGERPRINT}"
LABEL io.tg-selfhost.privacy-policy="issue17-v1"
ENV TELEGRAM_WORK_DIR="/var/lib/telegram-bot-api" \
    TELEGRAM_TEMP_DIR="/tmp/telegram-bot-api"
RUN test -n "$APK_REFRESH_ID" && apk upgrade --no-cache && apk add --no-cache openssl libstdc++ su-exec curl jq \
 && mkdir -p /var/lib/telegram-bot-api /tmp/telegram-bot-api /var/lib/telegram-bot-api-files \
 && chown telegram-bot-api:telegram-bot-api /var/lib/telegram-bot-api /tmp/telegram-bot-api /var/lib/telegram-bot-api-files \
 && chmod 770 /var/lib/telegram-bot-api-files
RUN mkdir -p /usr/share/tg-selfhost-botapi && apk info -v | sort > /usr/share/tg-selfhost-botapi/runtime-packages.txt
COPY --from=source /usr/share/tg-selfhost-botapi/build-packages.txt /usr/share/tg-selfhost-botapi/build-packages.txt
COPY --from=build /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
COPY --from=build /usr/src/telegram-bot-api/build/botapi-privacy-driver /usr/local/bin/botapi-privacy-driver
COPY --chmod=755 docker-entrypoint.sh /docker-entrypoint.sh
COPY --chmod=755 tools/botapi_healthcheck.sh /usr/local/bin/botapi-healthcheck
COPY --from=source /usr/src/telegram-bot-api/LICENSE_1_0.txt /usr/share/licenses/telegram-bot-api/LICENSE_1_0.txt
EXPOSE 8081/tcp
ENTRYPOINT ["/docker-entrypoint.sh"]

FROM runtime-base AS sender-test
RUN apk add --no-cache python3
COPY --from=build /usr/local/libexec/webhook-sender /usr/local/libexec/webhook-sender
COPY tools/webhook_sender/receiver.py /opt/webhook_sender/receiver.py
ENTRYPOINT ["python3", "/opt/webhook_sender/receiver.py"]

FROM runtime-base AS runtime
