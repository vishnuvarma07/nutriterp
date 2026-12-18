# NutriTerp local development

## Install Docker Desktop on macOS

1. Open [Docker’s Mac installation guide](https://docs.docker.com/desktop/setup/install/mac-install/).
   Choose Apple silicon for M-series Macs or Intel for Intel Macs.
2. Open `Docker.dmg`, drag Docker into Applications, then launch Docker from there.
3. Review the terms, choose the recommended settings, and wait for the engine to start.
4. In a new Terminal window, check that Docker reports both a client and server
   and that Compose is available.

```sh
docker version
docker compose version
```

## Start the stack

Start Docker Desktop or another Docker engine with Compose v2. Run these commands
from the repository root. Stop any native servers using ports 5173 or 8000 first.

```sh
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
```

Open http://127.0.0.1:5173. Django serves http://127.0.0.1:8000/menu/.
The first start creates an empty PostgreSQL database and runs Django migrations.
Load today's menus now and repeat on each new day you need fresh data.

```sh
docker compose exec backend python manage.py scrape_all
```

This command contacts UMD Dining. The existing GitHub Actions job does not
populate the local database. PostgreSQL runs on the internal Compose network.
The menu-data volume persists across stops. Neither the host SQLite file nor
a hosted DATABASE_URL is used.

## Optional photo estimates

Set GEMINI_API_KEY and optionally GEMINI_MODEL in a git-ignored .env file at
the repository root, then rerun the up command. If those settings are already
in backend/.env, use this command instead.

```sh
docker compose --env-file backend/.env up --build -d --wait
```

Only the two Gemini variables are interpolated from that file into Django.
Photo estimates send the selected items and image to Gemini. Manual entry
works without credentials.

## Development and checks

Source folders are mounted read-only inside the containers. Edit on the host
for live reload. Rebuild after changing dependency files. Run migrations that
generate new files on the host. Vite uses the Compose backend service inside
Docker and defaults to localhost during native development.

```sh
docker compose exec backend python manage.py test
docker compose exec frontend npm run lint
docker compose exec frontend npm run build
docker compose logs --tail=80 backend frontend db
docker compose down
```

The development servers are bound to loopback only. Keep production builds
and deployment settings separate from these Dockerfile.dev files.

## Troubleshooting

- **Docker cannot connect to the daemon.** Start Docker Desktop and wait until `docker version` shows a server.
- **A port is already allocated.** Stop any local Vite or Django process using 5173 or 8000, then retry startup.
- **Menus are empty.** Check `docker compose ps`, run `docker compose exec backend python manage.py scrape_all`, and inspect the command output for UMD Dining errors.
- **A service failed to start.** Run `docker compose logs --tail=80` and check the first failing service.
