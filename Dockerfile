# glibc base: native build tools (tsc 7, rolldown, tailwind oxide) ship glibc binaries first.
FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# ffmpeg + Intel VAAPI drivers for hardware HEVC on the NAS iGPU (iHD lives in Debian non-free).
RUN sed -i 's/^Components: main$/Components: main non-free/' /etc/apt/sources.list.d/debian.sources \
 && apt-get update && apt-get install -y --no-install-recommends ffmpeg intel-media-va-driver-non-free i965-va-driver tzdata \
 && rm -rf /var/lib/apt/lists/*
# Two drivers for every Intel generation: iHD (Broadwell and newer), i965 (older). The encoder probes both
# at startup and keeps the first that can encode HEVC (DS918+: iHD, ~1.5x real time).
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY VERSION ./VERSION
COPY --from=frontend /build/dist ./static
# Files copied from a Synology share keep ACL-only modes: make the code readable for any PUID.
RUN chmod -R a+rX /app
ENV SWEEPRR_DB=/config/sweeprr.db
RUN mkdir /config && chown 1000:1000 /config
USER 1000:1000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
