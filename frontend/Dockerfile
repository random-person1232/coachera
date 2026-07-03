# Frontend image — Next.js production server on :5001. It also reverse-proxies
# /api and /uploads to the backend (see next.config.ts), so it is the only
# service that needs a published port.
FROM node:22-slim

WORKDIR /app

ENV NEXT_TELEMETRY_DISABLED=1

# Next.js freezes rewrite destinations into the build output, so the backend
# URL must be set at BUILD time (a runtime env var is too late). In the compose
# stack the backend is reachable as http://backend:8000 over the private network.
ARG BACKEND_ORIGIN=http://backend:8000
ENV BACKEND_ORIGIN=$BACKEND_ORIGIN

# Public origin of the deployed site. Everything SEO-facing (canonical URLs,
# sitemap, OG tags, JSON-LD) derives from it, and NEXT_PUBLIC_* vars are baked
# into the bundle at build time — so it must be a build arg too.
ARG NEXT_PUBLIC_SITE_URL=https://coachera.app
ENV NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL

# Install dependencies first for layer caching. NODE_ENV is intentionally left
# unset here so devDependencies (typescript, tailwind) are available for the build.
COPY package*.json ./
RUN npm install

# Source + production build (bakes in BACKEND_ORIGIN above).
COPY . .
RUN npm run build

EXPOSE 5001

CMD ["npm", "run", "start"]
