#!/usr/bin/env python3
"""Run the project's check commands and render their REAL output as PNG images.

Usage: python3 scripts/capture_evidence.py [name-filter]

Each image shows the command, its output, and a footer with host and time.
Output is captured live from this machine; nothing is typed in by hand.
Browser pages (Docker Hub, the app, the certificate warning) need real screenshots.
"""
import datetime
import os
import re
import socket
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = 'dc() { docker compose -f docker/docker-compose.yml "$@"; }; '
URL = "https://app.company.test:8443"

# (relative file name, title, shell command)
CAPTURES = [
    ("docker/01-images", "Built images and Docker Hub tags",
     "docker images | grep -E 'phase2|hims97'"),
    ("docker/02-exit-challenge", "Container exits: status, logs, exit code",
     "docker rm -f p2-fail >/dev/null 2>&1; docker run -d --name p2-fail phase2-backend:1.0 >/dev/null; sleep 2; "
     "docker ps -a --filter name=p2-fail --format '{{.Names}} {{.Status}}'; docker logs p2-fail; "
     "docker inspect -f 'exit={{.State.ExitCode}}' p2-fail; docker rm p2-fail >/dev/null"),
    ("docker/03-nonroot-health-stats", "Non-root users, health and resource use",
     "docker run --rm --entrypoint id phase2-backend:1.0; docker run --rm --entrypoint id phase2-frontend:1.0; "
     "docker inspect -f '{{.Name}} health={{.State.Health.Status}}' $(dc ps -q); "
     "docker stats --no-stream $(dc ps -q)"),
    ("compose/04-compose-ps", "Compose services, networks and volumes",
     "dc ps; docker network ls | grep p2app; docker volume ls | grep p2app"),
    ("compose/05-only-nginx-exposed", "Only NGINX publishes ports; database not reachable from NGINX",
     "dc ps --format '{{.Service}} {{.Ports}}'; dc exec -T nginx wget -qO- -T 3 http://db:5432 2>&1 | head -2"),
    ("compose/06-api-database-persistence", "API and database through NGINX",
     f"curl -sk {URL}/api/health; echo; curl -sk {URL}/api/notes; echo; "
     "docker inspect -f '{{range .Mounts}}volume={{.Name}} {{end}}' $(dc ps -q db)"),
    ("nginx/07-redirect-and-headers", "HTTP redirect, HTTPS and security headers",
     "curl -sI http://app.company.test:8080/ | grep -iE '^HTTP|^location'; "
     f"curl -skI {URL}/ | grep -iE '^HTTP|^server|x-|referrer|permissions|strict'"),
    ("nginx/08-allowlist-and-limits", "IP allowlist, forwarded headers and body-size limit",
     f"curl -sk -o /dev/null -w 'whoami from laptop: %{{http_code}}\\n' {URL}/api/whoami; "
     f"curl -sk {URL}/api/whoami; echo; "
     "docker run --rm --network p2app_web_net curlimages/curl -sk -o /dev/null "
     "-w 'whoami from another container: %{http_code}\\n' https://nginx/api/whoami; "
     f"head -c 2M /dev/zero | curl -sk -o /dev/null -w '2MB upload: %{{http_code}}\\n' --data-binary @- {URL}/api/notes"),
    ("nginx/09-validate-config", "Validate the NGINX configuration",
     "dc exec -T nginx nginx -t 2>&1"),
    ("nginx/10-separate-logs", "Separate access and error logs",
     "dc exec -T nginx ls -l /var/log/nginx/app.access.log /var/log/nginx/app.error.log; "
     "dc exec -T nginx tail -n 4 /var/log/nginx/app.access.log"),
]

# Output recorded earlier with tee, rendered as images (the text files stay in your home folder).
RECORDED = [
    ("compose/11-failure-tests-A", "Failure tests 5 to 8A (recorded output)", "cat ~/p2-evidence-A.txt"),
    ("compose/12-failure-tests-B", "Failure tests B1 to B4 (recorded output)", "cat ~/p2-evidence-B.txt"),
]

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]


def load_font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def secrets():
    found = []
    env = os.path.join(ROOT, "docker", ".env")
    if os.path.exists(env):
        for line in open(env):
            if line.startswith("DB_PASSWORD=") and len(line.strip()) > 12:
                found.append(line.strip().split("=", 1)[1])
    return found


def clean(text):
    for s in secrets():
        text = text.replace(s, "********")
    text = re.sub(r"(PASSWORD[=:]\s*)\S+", r"\1********", text)
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    return text.replace("\t", "    ").replace("\r", "")


def render(path, title, command, output):
    width_chars = 150
    lines = [f"$ {command}"] if len(command) < 400 else [f"$ {command[:400]}..."]
    lines = textwrap.wrap(lines[0], width_chars, subsequent_indent="    ") or [""]
    header = len(lines)
    lines.append("")
    for raw in output.splitlines() or ["(no output)"]:
        lines.extend(textwrap.wrap(raw, width_chars, drop_whitespace=False, replace_whitespace=False) or [""])
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines += ["", f"[{title}]  rendered from live command output on {socket.gethostname()} at {stamp}"]
    font = load_font(15)
    line_h, pad = 21, 16
    img_w = int(font.getlength("M" * width_chars)) + 2 * pad
    img = Image.new("RGB", (img_w, line_h * len(lines) + 2 * pad), (30, 30, 36))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        if i < header:
            color = (120, 220, 140)
        elif i == len(lines) - 1:
            color = (140, 150, 170)
        else:
            color = (230, 230, 230)
        d.text((pad, pad + i * line_h), line, font=font, fill=color)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)


def run(command):
    p = subprocess.run(PREFIX + command, shell=True, executable="/bin/bash", cwd=ROOT,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, timeout=180)
    return p.stdout


def main():
    flt = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, title, cmd in CAPTURES + RECORDED:
        if flt and flt not in name:
            continue
        out = clean(run(cmd))
        shown = cmd if not cmd.startswith("cat ~/p2-evidence") else cmd
        dest = os.path.join(ROOT, "screenshots", name + ".png")
        render(dest, title, shown, out)
        print("saved", os.path.relpath(dest, ROOT))


if __name__ == "__main__":
    main()
