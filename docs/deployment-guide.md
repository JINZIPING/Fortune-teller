# Deployment guide

This guide uses the current production domains:

- Frontend: `https://fortune.sharkshark-studio.xyz`
- Backend: `https://vps1.sharkshark-studio.xyz`
- VPS IPv4: `139.99.101.105`

## 1. Cloudflare DNS

Backend record:

```text
A    vps1    139.99.101.105    Proxied
```

Frontend record depends on where the frontend is hosted.

If using Cloudflare Pages, add this custom domain in the Pages project:

```text
fortune.sharkshark-studio.xyz
```

If serving frontend from the same VPS:

```text
A    fortune    139.99.101.105    Proxied
```

Cloudflare SSL/TLS mode:

```text
Full (strict)
```

Do not use `Flexible`.

## 2. VPS setup

SSH into the server:

```sh
ssh root@139.99.101.105
```

Install base packages:

```sh
apt update
apt install -y git nginx curl certbot python3-certbot-nginx
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc
```

Clone the project:

```sh
mkdir -p /opt/fortune-teller
cd /opt/fortune-teller
git clone <YOUR_REPO_URL> .
```

## 3. Backend environment

```sh
cd /opt/fortune-teller/backend
cp .env.example .env
nano .env
```

Set:

```env
DEEPSEEK_API_KEY=your_real_deepseek_key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_FLASH_MODEL=deepseek-v4-flash
DEEPSEEK_PRO_MODEL=deepseek-v4-pro
FRIEND_ACCESS_PASSWORD=your_friend_password
```

Install and test:

```sh
uv sync
uv run pytest
```

## 4. Backend systemd service

Create the service:

```sh
nano /etc/systemd/system/fortune-backend.service
```

Paste:

```ini
[Unit]
Description=Fortune Teller Backend
After=network.target

[Service]
WorkingDirectory=/opt/fortune-teller/backend
ExecStart=/root/.local/bin/uv run fastapi run app/main.py --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

Start it:

```sh
systemctl daemon-reload
systemctl enable fortune-backend
systemctl start fortune-backend
systemctl status fortune-backend
```

Local VPS test:

```sh
curl http://127.0.0.1:8000/health
```

## 5. Nginx backend reverse proxy

Create the Nginx site:

```sh
nano /etc/nginx/sites-available/fortune-backend
```

Use exactly:

```nginx
server {
    listen 80;
    server_name vps1.sharkshark-studio.xyz;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Do not replace `server_name` with the IP. The IP belongs in Cloudflare DNS. `proxy_pass http://127.0.0.1:8000` is correct because FastAPI runs locally on the VPS.

Enable the site:

```sh
ln -s /etc/nginx/sites-available/fortune-backend /etc/nginx/sites-enabled/
nginx -t
systemctl reload nginx
```

Issue HTTPS certificate:

```sh
certbot --nginx -d vps1.sharkshark-studio.xyz
```

Verify:

```sh
curl https://vps1.sharkshark-studio.xyz/health
```

Expected fields:

```json
{
  "status": "ok",
  "knowledge_loaded": true,
  "deepseek_configured": true,
  "access_control_enabled": true
}
```

## 6. Frontend API URL

The Astro frontend must build with:

```text
PUBLIC_API_BASE_URL=https://vps1.sharkshark-studio.xyz
```

If using Cloudflare Pages, set this in Pages environment variables:

```text
PUBLIC_API_BASE_URL = https://vps1.sharkshark-studio.xyz
```

Then redeploy.

If building manually:

```sh
cd zapping-zero
PUBLIC_API_BASE_URL=https://vps1.sharkshark-studio.xyz npm run build
```

Astro bakes `PUBLIC_API_BASE_URL` into the static frontend at build time. If this value changes, rebuild and redeploy the frontend.

## 7. Final checks

From your local machine:

```sh
curl https://vps1.sharkshark-studio.xyz/health
```

Open:

```text
https://fortune.sharkshark-studio.xyz
```

Submit a reading with the shared friend password from:

```env
FRIEND_ACCESS_PASSWORD=your_friend_password
```

Watch backend logs:

```sh
journalctl -u fortune-backend -f
```

## 8. Deployment update flow

After pushing code changes:

```sh
cd /opt/fortune-teller
git pull
cd backend
uv sync
uv run pytest
systemctl restart fortune-backend
```

If frontend code or `PUBLIC_API_BASE_URL` changes, rebuild and redeploy the frontend too.
