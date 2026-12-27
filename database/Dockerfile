# Keep the server and extension headers on the same PostgreSQL minor release.
FROM postgres:18 AS runtime
RUN apt-get update && apt-get install -y --only-upgrade postgresql-18 \
    && rm -rf /var/lib/apt/lists/*

FROM runtime AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates git postgresql-server-dev-18="$(dpkg-query -W -f='${Version}' postgresql-18)"
WORKDIR /src
RUN git clone --branch v1.0.0 --depth 1 https://github.com/pgvector/pgvector.git \
    && cd pgvector && test "$(git rev-parse HEAD)" = 5ffa949c3f286ec8fe3b37ec4c17dd24d2522afc \
    && make -j2 OPTFLAGS="" && make DESTDIR=/extensions install
RUN git clone --branch v1.7.0 --depth 1 https://github.com/timescale/pg_textsearch.git \
    && cd pg_textsearch && test "$(git rev-parse HEAD)" = 25544c4f1f4d31a742b8fa85bf868470aa822ede \
    && make -j2 && make DESTDIR=/extensions install

FROM runtime
COPY --from=build /extensions/ /
