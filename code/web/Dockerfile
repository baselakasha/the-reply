FROM node:22-alpine AS dev
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
