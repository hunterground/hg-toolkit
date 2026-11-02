ARG BASE_WEB_TOMCAT_IMAGE=base/web-tomcat:latest
FROM ${BASE_WEB_TOMCAT_IMAGE}

COPY webapps/ROOT/ /app/tomcat/webapps/ROOT/
RUN chown -R ctf:ctf /app/tomcat/webapps/ROOT
