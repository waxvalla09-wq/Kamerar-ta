# İĞDIR-EXPLORER X platformu. Kullanımı compose.yaml ve README'de.

# ---- arayüz derlenir
FROM node:22-slim AS arayuz
WORKDIR /igdir/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
COPY backend/igdir/data /igdir/backend/igdir/data
RUN npm run build

# ---- sunucu
FROM python:3.13-slim
ENV TZ=Europe/Istanbul PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 IGDIR_DATA_DIR=/veri
WORKDIR /igdir/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore -r requirements.txt
# Yazılım Merkezi modülleri kaynağından gösterir ve dener, bu yüzden rover'ın kodu da imajdadır
COPY scripts /igdir/scripts
COPY ml /igdir/ml
COPY firmware /igdir/firmware
COPY ros2_ws /igdir/ros2_ws
COPY backend ./
COPY --from=arayuz /igdir/frontend/dist /igdir/frontend/dist
COPY frontend/src /igdir/frontend/src
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore --no-deps -e . \
 && python -m compileall -q igdir \
 && useradd --uid 10001 --create-home igdir \
 && install -d -o igdir -g igdir -m 700 /veri
USER igdir
VOLUME /veri
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/auth/session', timeout=4)"]
CMD ["python", "-m", "igdir.server", "--adres", "0.0.0.0"]
