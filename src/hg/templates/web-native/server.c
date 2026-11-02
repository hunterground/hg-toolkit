#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int port_from_env(void) {
    const char *value = getenv("HG_WEB_PORT");
    int port;

    if (value == NULL || value[0] == '\0') {
        return 8080;
    }
    port = atoi(value);
    return port > 0 ? port : 8080;
}

int main(void) {
    int port = port_from_env();
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    int yes = 1;
    struct sockaddr_in addr;

    if (fd < 0) {
        perror("socket");
        return 1;
    }
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons((unsigned short)port);
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind");
        return 1;
    }
    if (listen(fd, 16) < 0) {
        perror("listen");
        return 1;
    }

    for (;;) {
        int client = accept(fd, NULL, NULL);
        char req[2048];
        char method[8];
        char path[256];
        const char *body = "Not Found";
        char hdr[256];
        ssize_t n;
        int code = 404;
        int blen;

        if (client < 0) {
            continue;
        }
        n = read(client, req, sizeof(req) - 1);
        if (n <= 0) {
            close(client);
            continue;
        }
        req[n] = '\0';
        if (sscanf(req, "%7s %255s", method, path) == 2
            && strcmp(method, "GET") == 0
            && strcmp(path, "/") == 0) {
            body = "hello\n";
            code = 200;
        }
        blen = (int)strlen(body);
        snprintf(hdr, sizeof(hdr),
                 "HTTP/1.0 %d %s\r\n"
                 "Content-Type: text/plain\r\n"
                 "Content-Length: %d\r\n"
                 "Connection: close\r\n"
                 "\r\n",
                 code, code == 200 ? "OK" : "Not Found", blen);
        if (write(client, hdr, strlen(hdr)) >= 0) {
            write(client, body, (size_t)blen);
        }
        close(client);
    }
}
