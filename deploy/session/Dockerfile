FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-pip python3-dev build-essential \
        xvfb x11vnc x11-utils xauth openbox novnc websockify \
        fonts-noto-cjk fontconfig ghostscript \
        libreoffice-core libreoffice-writer \
        libegl1 libopengl0 libgl1 libglib2.0-0 \
        libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
        libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 \
        libxcb-xinerama0 libxcb-xfixes0 libxcb-xkb1 libxi6 libxtst6 \
        libxcomposite1 libxdamage1 libxrandr2 libxfixes3 libxcursor1 \
        libxrender1 libsm6 libdbus-1-3 libfontconfig1 curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt /app/requirements-full.txt
RUN pip3 install --break-system-packages --no-cache-dir -r /app/requirements-full.txt

COPY src /app/src
COPY gui_pyside6 /app/gui_pyside6
COPY web /app/web
COPY deploy/session/entrypoint.sh /app/deploy/session/entrypoint.sh
COPY run_msds_pyside6.py /app/run_msds_pyside6.py
COPY chemical_database /app/chemical_database
COPY pictograms /app/pictograms
COPY hpstatements /app/hpstatements
COPY fonts /app/fonts
COPY config /app/config
COPY assets /app/assets
COPY ghs_templates /app/ghs_templates
COPY keyword_map.json /app/keyword_map.json

RUN chmod +x /app/deploy/session/entrypoint.sh \
    && mkdir -p /data/workspace /data/home

VOLUME ["/data"]
EXPOSE 6080
ENTRYPOINT ["/app/deploy/session/entrypoint.sh"]
