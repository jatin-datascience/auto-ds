# Dockerfile — builds the React app and serves it with Nginx.
# Uses TWO stages: a big "kitchen" stage to build, a tiny "plate" stage to serve.

# ---------------- Stage 1: build (Node.js) ----------------
FROM node:22-alpine AS build

WORKDIR /app

# Install packages first (layer caching, same trick as the backend).
# npm ci = install EXACTLY what package-lock.json says (reproducible, made for CI/Docker)
COPY package.json package-lock.json ./
RUN npm ci

# Copy the source code and build static files into /app/dist
COPY . .

# The backend address the BROWSER will call. Vite bakes it into the JS at BUILD time,
# so it must be given here (docker-compose passes it as a build arg).
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# ---------------- Stage 2: serve (Nginx) ----------------
# Only the built files are copied over. Node, node_modules and the source code
# stay behind in stage 1, so the final image is ~50 MB instead of ~500 MB.
FROM nginx:alpine

# Nginx serves anything in this folder as a website
COPY --from=build /app/dist /usr/share/nginx/html

# Nginx listens on port 80 inside the container
EXPOSE 80

# The nginx:alpine image already starts Nginx by itself (no CMD needed)
