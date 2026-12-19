# Recept för att bygga .NET-API:t (steg 4 / B). "Multi-stage": två FROM.
# Poängen: bygg med den stora SDK-imagen, men låt SLUTimagen bara innehålla den
# lilla runtime-imagen + det färdigbyggda resultatet. Mindre image, mindre att
# oroa sig för (ingen kompilator eller källkod följer med ut).

# ---- Steg 1: bygg ----
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src

# Kopiera projektfilen först och hämta beroenden (eget lager → cache när bara
# koden ändras, precis som requirements.txt-tricket på Python-sidan).
COPY Presentation.Api.csproj .
RUN dotnet restore

# Kopiera in resten och publicera en release-build till /app.
COPY . .
RUN dotnet publish -c Release -o /app

# ---- Steg 2: kör ----
# Enbart runtime (ingen SDK). Startar från det byggda resultatet ovan.
FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
COPY --from=build /app .

# .NET:s container-images lyssnar på 8080 som standard. EXPOSE dokumenterar det
# (själva öppningen sker med -p vid 'podman run').
EXPOSE 8080

# REDIS_URL sätts vid körning (pekar på Redis-tjänsten i klustret senare).
ENTRYPOINT ["dotnet", "Presentation.Api.dll"]
