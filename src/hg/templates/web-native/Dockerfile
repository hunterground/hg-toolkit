ARG BASE_WEB_NATIVE_IMAGE=base/web-native:latest

FROM builder/cpp:latest AS build
COPY server.c /work/server.c
WORKDIR /work
RUN hg-cc -o /out/web server.c

FROM ${BASE_WEB_NATIVE_IMAGE}
COPY --from=build --chown=ctf:ctf --chmod=0755 /out/web /app/web
