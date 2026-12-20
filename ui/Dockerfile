# Bygger React-UI:t (steg 5). Multi-stage: bygg med node, servera med nginx.
# Till skillnad från .NET-tjänsterna körs ingen app-process i slutimagen – bara
# nginx som serverar färdiga, statiska filer (HTML/JS/CSS).

# ---- Steg 1: bygg ----
FROM node:22 AS build
WORKDIR /src

# package*.json först → eget cache-lager för 'npm ci' (beroenden hämtas bara om
# paketlistan ändras, precis som requirements.txt / csproj-tricket).
COPY package.json package-lock.json ./
RUN npm ci

# Resten av koden, sedan en produktionsbuild. Vite läser .env.production och
# lägger resultatet i /src/dist.
COPY . .
RUN npm run build

# ---- Steg 2: servera ----
FROM nginx:1.27-alpine AS runtime
# Vår egen nginx-konfig (SPA-fallback), ersätter standardkonfigen.
COPY nginx.conf /etc/nginx/conf.d/default.conf
# De byggda filerna till nginx webbrot.
COPY --from=build /src/dist /usr/share/nginx/html
# Runtime-konfig: skriptet läggs i /docker-entrypoint.d/ där nginx-basbilden kör
# alla *.sh INNAN servern startar. Det skriver config.js ur API_BASE_URL, så att
# samma image kan peka på olika API:er i olika miljöer utan ombyggnad.
COPY 40-config.sh /docker-entrypoint.d/40-config.sh
RUN chmod +x /docker-entrypoint.d/40-config.sh
EXPOSE 80
# nginx startar själv via basbildens entrypoint – ingen egen CMD behövs.
