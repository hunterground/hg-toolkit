ARG BASE_PWN_XINETD_IMAGE=base/pwn-xinetd:latest

FROM builder/cpp:latest AS build
COPY chall.c /work/chall.c
WORKDIR /work
RUN hg-cc --static --no-pie -o /out/pwn chall.c

FROM ${BASE_PWN_XINETD_IMAGE}
COPY --from=build --chown=ctf:ctf --chmod=0755 /out/pwn /app/pwn
