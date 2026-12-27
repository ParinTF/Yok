# แก้บั๊กใช้ SDK ตัวล่าสุด ส่วนตอนอัปเกรดต้องมี SDK รุ่นเก่าไว้เปิดเว็บเดิมด้วย
ARG TAG=10.0
FROM mcr.microsoft.com/dotnet/sdk:${TAG}

ENV DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false

# git ใช้จับว่าโมเดลแก้อะไรไปบ้าง python3 กับ faketime ใช้เปิดเว็บสองรุ่นมาเทียบกัน
RUN apt-get update \
    && apt-get install -y --no-install-recommends faketime git python3 \
    && rm -rf /var/lib/apt/lists/*

# โมเดลทำงานเป็นผู้ใช้ธรรมดา image รุ่นใหม่มีผู้ใช้ชื่อ app มาให้แล้ว รุ่นเก่ายังไม่มี
RUN (id app || useradd --create-home app) && mkdir /work && chown app:app /work

USER app
WORKDIR /work
