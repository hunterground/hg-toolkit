ARG BASE_PWN_QEMU_SYSTEM_IMAGE=base/pwn-qemu-system:latest
FROM ${BASE_PWN_QEMU_SYSTEM_IMAGE}

COPY bzImage /app/bzImage
COPY rootfs.cpio /app/rootfs.cpio
ENV PWN_QEMU_ARCH=x86_64
