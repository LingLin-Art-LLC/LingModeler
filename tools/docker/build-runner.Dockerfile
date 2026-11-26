# fu-build-runner, rebuilt from the CURRENT ../ling tree (the image built on 2026-08-24 predates the Windows target and
# the parser LingModeler needs). Same as ling/Dockerfile.build-runner, plus:
#   - ling-kernel's out-of-tree path dependencies (bring-browser, horizon-browser, ling-messenger) come in as named
#     build contexts, because they live beside ../ling and are outside its build context
#   - nasm (aws-lc-sys assembles its x86-64 Windows code with it)
#   - targets are added to the `stable` toolchain that ling/rust-toolchain.toml pins, which is also made the default
# Build from the Programs folder layout (paths relative to LingModeler):
#   docker build -f tools/docker/build-runner.Dockerfile \
#     --build-context bring=../bring-browser --build-context horizon=../horizon-browser \
#     --build-context messenger=../ling-messenger -t fu-build-runner:2030.0 ../ling
FROM rust:1-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config libasound2-dev libx11-dev libxi-dev libxcursor-dev libxrandr-dev libgl1-mesa-dev \
    libxkbcommon-dev libwayland-dev libudev-dev clang curl mingw-w64 nasm binutils-aarch64-linux-gnu \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN rustup toolchain install stable --profile minimal && rustup default stable && \
    rustup target add wasm32-unknown-unknown x86_64-pc-windows-gnu --toolchain stable && \
    curl https://rustwasm.github.io/wasm-pack/installer/init.sh -sSf | sh && \
    rustup toolchain install nightly --profile minimal --component rust-src && \
    rustup target add aarch64-unknown-none --toolchain nightly

# ling-kernel's path dependencies resolve to /opt/<name> from /opt/ling/crates/ling-kernel
COPY --from=bring Cargo.toml /opt/bring-browser/Cargo.toml
COPY --from=bring src /opt/bring-browser/src
COPY --from=horizon Cargo.toml /opt/horizon-browser/Cargo.toml
COPY --from=horizon src /opt/horizon-browser/src
COPY --from=messenger Cargo.toml /opt/ling-messenger/Cargo.toml
COPY --from=messenger src /opt/ling-messenger/src

WORKDIR /opt/ling
COPY . .
RUN cargo build --release --bin ling --bin lingc

ENV PATH="/opt/ling/target/release:${PATH}"
ENV LING_HOME="/opt/ling"
ENV CARGO_TARGET_DIR="/opt/cargo-target-shared"

# warm the shared target dir and the offline registry cache (web + lin must pass; win / lingos / rpi are best effort)
RUN mkdir -p /opt/warmup && \
    printf 'bind start = do {\n    println("build farm warmup ok")\n}\n' > /opt/warmup/hello.ling && \
    cd /opt/warmup && ling build hello.ling --platform web,lin --out dist && \
    for p in win lingos rpi; do \
        ling build hello.ling --platform $p --out dist-$p \
            || echo "WARNING: build farm warmup for '$p' failed; its package builds will fail too"; \
    done && \
    cd / && rm -rf /opt/warmup

WORKDIR /work
