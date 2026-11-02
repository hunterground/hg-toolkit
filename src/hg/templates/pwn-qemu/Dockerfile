ARG BASE_PWN_QEMU_IMAGE=base/pwn-qemu:latest

FROM builder/cpp-cross:latest AS build
COPY chall.c /work/chall.c
WORKDIR /work
RUN hg-cc --target aarch64 --static --no-pie -o /out/pwn chall.c

FROM ${BASE_PWN_QEMU_IMAGE}
COPY --from=build --chown=ctf:ctf --chmod=0755 /out/pwn /app/pwn
