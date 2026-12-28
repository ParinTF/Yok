# repo ของ Go มักมีหน้าเว็บอยู่ด้วยกัน จึงใส่ Node ไว้ให้เลย
FROM node:lts-slim AS node

FROM golang:1

# git ใช้จับว่าโมเดลแก้อะไรไปบ้าง ส่วน python3 ใช้รันเครื่องมือของเราเอง
RUN apt-get update \
    && apt-get install -y --no-install-recommends git python3 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=node /usr/local/bin/node /usr/local/bin/
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install --global --force corepack && corepack enable

# CI=1 บอกโปรแกรมเทสต์ให้รันรอบเดียวแล้วจบ ไม่งั้นบางตัวจะเฝ้าไฟล์ไปเรื่อยๆ
ENV CI=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0

# โมเดลทำงานเป็นผู้ใช้ธรรมดา ไม่ใช่ root
RUN useradd --create-home app && mkdir /work && chown app:app /work

USER app
WORKDIR /work
