ARG BASE_CAIRO_IMAGE=base/cairo:latest

FROM builder/scarb:latest AS build
COPY . /work
WORKDIR /work
RUN hg-scarb

FROM ${BASE_CAIRO_IMAGE}
COPY --from=build /out /app/out
