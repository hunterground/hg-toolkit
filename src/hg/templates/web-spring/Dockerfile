ARG BASE_WEB_SPRING_IMAGE=base/web-spring:latest

FROM builder/java:latest AS build
COPY . /work
WORKDIR /work
RUN hg-java -o /out/app.jar

FROM ${BASE_WEB_SPRING_IMAGE}
COPY --from=build --chown=ctf:ctf --chmod=0644 /out/app.jar /app/app.jar
