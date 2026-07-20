FROM node:22-alpine AS base

WORKDIR /app

COPY package*.json ./

RUN npm ci

FROM base AS development

# Real source arrives at runtime via the bind mount in compose.yaml
# (./frontend:/app, with frontend_node_modules overlaid on /app/node_modules
# so the host bind mount does not hide the modules installed above —
# 04-docker.md SS8.5).

EXPOSE 3000

CMD ["npm", "run", "dev"]

FROM base AS build

COPY . .

RUN npm run build

FROM nginx:alpine AS production

COPY --from=build /app/dist /usr/share/nginx/html
