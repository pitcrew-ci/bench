# A Go service image without cache mounts: the layer cache holds all state.
ARG GOLANG
ARG RUNTIME
FROM ${GOLANG} AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
ARG PKG=.
RUN echo "x3c build arch=$(uname -m)" && CGO_ENABLED=0 go build -trimpath -o /out/app ${PKG}

FROM ${RUNTIME} AS runtime
COPY --from=build /out/app /usr/local/bin/app
ENTRYPOINT ["/usr/local/bin/app"]

FROM ${GOLANG} AS tools
COPY --from=build /out/app /usr/local/bin/app
