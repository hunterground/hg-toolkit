ARG BASE_SOLANA_IMAGE=base/solana:latest

FROM builder/anchor:latest AS build
COPY . /work
WORKDIR /work
RUN hg-anchor

FROM ${BASE_SOLANA_IMAGE}
COPY --from=build /out /app/out
