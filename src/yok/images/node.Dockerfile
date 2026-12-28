FROM node:lts-slim

# git ใช้จับว่าโมเดลแก้อะไรไปบ้าง ส่วน python3 ใช้รันเครื่องมือของเราเอง
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git python3 \
    && rm -rf /var/lib/apt/lists/*

# corepack ทำให้ใช้ pnpm กับ yarn รุ่นที่ repo เลือกไว้ได้
RUN npm install --global --force corepack && corepack enable

# CI=1 บอกโปรแกรมเทสต์ให้รันรอบเดียวแล้วจบ ไม่งั้นบางตัวจะเฝ้าไฟล์ไปเรื่อยๆ
ENV CI=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0 NEXT_TELEMETRY_DISABLED=1

# โมเดลทำงานเป็นผู้ใช้ธรรมดา ซึ่ง image นี้มีมาให้แล้ว
RUN mkdir /work && chown node:node /work

USER node
WORKDIR /work
