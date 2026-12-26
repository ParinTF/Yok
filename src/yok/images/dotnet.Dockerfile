FROM mcr.microsoft.com/dotnet/sdk:10.0

ENV DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1

# image นี้มี git กับผู้ใช้ธรรมดาชื่อ app มาให้แล้ว
RUN mkdir /work && chown app:app /work

USER app
WORKDIR /work
