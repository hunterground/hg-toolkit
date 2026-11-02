ARG BASE_ETH_IMAGE=base/eth:latest

FROM builder/foundry:latest AS build
COPY . /work
WORKDIR /work
RUN hg-forge

FROM ${BASE_ETH_IMAGE}
COPY --from=build /out /app/out
