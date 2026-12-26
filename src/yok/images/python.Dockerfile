FROM python:3.13-slim

# git ใช้จับว่าโมเดลแก้อะไรไปบ้าง
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# repo ของ Python ส่วนใหญ่เทสต์ด้วย pytest ลงไว้เลยเพราะตอนทำงานจริงไม่มีเน็ต
RUN pip install --no-cache-dir pytest

# โมเดลทำงานเป็นผู้ใช้ธรรมดา ไม่ใช่ root
RUN useradd --create-home --uid 1000 agent \
    && mkdir /work \
    && chown agent:agent /work

# library ที่ลงเพิ่มทีหลังจะไปอยู่ในบ้านของ agent คำสั่งของมันต้องหาเจอด้วย
ENV PATH="/home/agent/.local/bin:${PATH}"

USER agent
WORKDIR /work
