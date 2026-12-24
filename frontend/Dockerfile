# Build context: repository root, same as the backend image.

FROM node:24-alpine AS builder

WORKDIR /app/frontend

COPY frontend/package.json frontend/yarn.lock ./
# No scripts: "prepare" installs git hooks, which the image has no use for
RUN yarn install --frozen-lockfile --ignore-scripts

COPY frontend ./
RUN yarn build


FROM nginx:1.30-alpine AS runner

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/frontend/dist /usr/share/nginx/html

EXPOSE 80
