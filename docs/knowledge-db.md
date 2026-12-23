# Kunskapsbas — Presentationsanalys

Det här dokumentet samlar **allt vi byggt och lärt oss hittills**, organiserat så
att du ska kunna förstå *hur* appen fungerar och *varför* den ser ut som den gör.
Det bygger vidare på den stegvisa planen i [`mvp-plan.md`](mvp-plan.md) — planen
säger vad vi skulle göra och varför i tur och ordning; det här dokumentet
beskriver hur det faktiskt hänger ihop nu när stegen är klara.

> Projektet har två spår samtidigt: **produktspåret** (appen växer från ett
> Python-skript till ett system av tjänster) och **lärandespåret** (DevOps och
> Kubernetes, ett lager i taget). Nästan allt nedan rör båda.

---

## Innehåll

1. [Vad appen gör](#1-vad-appen-gör)
2. [Arkitektur i fågelperspektiv](#2-arkitektur-i-fågelperspektiv)
3. [Hur ett anrop vandrar genom klustret](#3-hur-ett-anrop-vandrar-genom-klustret) ← kärnan
4. [Tjänsterna var för sig](#4-tjänsterna-var-för-sig)
5. [Redis: kön och datamodellen](#5-redis-kön-och-datamodellen)
6. [Kubernetes-byggstenarna vi använder](#6-kubernetes-byggstenarna-vi-använder)
7. [Nätverk, hosts och CORS](#7-nätverk-hosts-och-cors)
8. [Runtime-konfig (dev/prod)](#8-runtime-konfig-devprod)
9. [DevOps-kedjan: från kod till körande pod](#9-devops-kedjan-från-kod-till-körande-pod)
10. [Helm: paketera manifesten (och varför)](#10-helm-paketera-manifesten-och-varför) ← Stage 6
11. [Observability: mäta klustret (Prometheus + Grafana)](#11-observability-mäta-klustret-prometheus--grafana) ← Stage 6
12. [Hemligheter och konfiguration](#12-hemligheter-och-konfiguration)
13. [Vad varje stage lärde oss](#13-vad-varje-stage-lärde-oss)
14. [Begrepp och kommandon (fusklapp)](#14-begrepp-och-kommandon-fusklapp)
15. [Kända begränsningar och nästa steg](#15-kända-begränsningar-och-nästa-steg)

---

## 1. Vad appen gör

Du laddar upp en ljudinspelning av en presentation. Appen skickar ljudet till
**Google Gemini (3.8 Flash)**, som lyssnar, transkriberar (behåller "ehm") och
bedömer. Du får tillbaka en strukturerad rapport: sammanfattning, struktur,
styrkor, förbättringar, tempo, ton, utfyllnadsord (med tidsstämplar), noterbara
ögonblick och ett betyg 1–10.

Rapporten har **alltid samma fält**, för att en Pydantic-modell
(`worker/schema.py`) tvingar Gemini att svara i ett fast JSON-format.

---

## 2. Arkitektur i fågelperspektiv

Appen är **fyra tjänster** som pratar med varandra. Ingen tjänst gör allt — var
och en har ett jobb. Det var hela poängen med Stage 4: dela upp så att delarna
kan skalas och bytas oberoende.

```
                    webbläsaren (din dator)
                         |          |
         (1) hämta sidan |          | (2) ladda upp + polla status
                         v          v
                 ┌───────────────────────────┐
                 │   ingress-nginx (klustret) │   ← en "ytterdörr", två hosts
                 └───────────────────────────┘
                   |                        |
   presentation.local                 api.presentation.local
                   v                        v
            ┌────────────┐           ┌────────────┐
            │  UI (nginx)│           │ API (.NET) │
            │  React-SPA │           │  POST /jobs│
            └────────────┘           └─────┬──────┘
                                           │ lägg jobb i kö / läs status
                                           v
                                     ┌───────────┐
                                     │   Redis   │  ← kö + lagring (i minnet)
                                     └─────┬─────┘
                                           │ hämta jobb (RPOP)
                                           v
                                   ┌─────────────┐
                                   │ Worker (Py) │ ──► Google Gemini (internet)
                                   │  analysera  │ ◄──  rapport (JSON)
                                   └─────────────┘
```

- **UI** — statiska filer (React byggt till HTML/JS), serverade av nginx.
- **API** — tar emot uppladdningen, skapar ett jobb, svarar snabbt.
- **Redis** — kön mellan API och worker, och mellanlager för status/rapport.
- **Worker** — det tunga: pratar med Gemini och skriver resultatet.

Nyckelidé: **API:t är snabbt och gör inget tungt.** Det lägger bara jobbet i kön
och svarar direkt. Den långsamma Gemini-analysen sker i workern, frikopplat. Så
kan du ha många workers som delar på kön utan att UI/API blir långsammare.

---

## 3. Hur ett anrop vandrar genom klustret

Det här är den viktigaste delen att förstå. Vi följer en hel uppladdning, steg
för steg. Lägg märke till att det är **två separata trafikvägar** från
webbläsaren: en för att hämta själva sidan, en för att prata med API:t.

### Del A — att hämta sidan

1. Du skriver `http://presentation.local` i webbläsaren.
2. `/etc/hosts` på din dator översätter `presentation.local` → klustrets IP
   (`minikube ip`). Det är alltså din egen dator, inte en DNS-server på nätet,
   som pekar namnet mot minikube.
3. Anropet når **ingress-nginx-controllern** i klustret (den lyssnar på noden).
   Den tittar på `Host:`-huvudet, ser `presentation.local`, och slår upp sin
   regel: den hosten → `Service presentation-ui` på port 80.
4. **Servicen** (av typen ClusterIP) är ett stabilt namn/IP framför UI-poddarna
   och skickar anropet vidare till en **UI-pod** (nginx).
5. nginx serverar `index.html`, JS-bundlen och `config.js`. Klart — nu kör
   React i din webbläsare.

### Del B — att analysera (den intressanta vägen)

6. React läser `window.__APP_CONFIG__.apiBaseUrl` (satt av `config.js`) och får
   `http://api.presentation.local`. **Browsern anropar API:t direkt** — anropet
   går *inte* via UI-podden.
7. Du väljer en fil och klickar *Analysera*. Browsern skickar
   `POST http://api.presentation.local/jobs` med filen som `multipart/form-data`.
8. Eftersom det är en *annan* host än sidan (`api.` vs ingen prefix) är det ett
   **cross-origin-anrop**. Browsern skickar först en **CORS-preflight**
   (`OPTIONS`); API:t svarar med rätt CORS-huvuden (annars blockerar browsern
   svaret). Se [avsnitt 7](#7-nätverk-hosts-och-cors).
9. `/etc/hosts` översätter `api.presentation.local` → samma minikube-IP →
   ingress-nginx igen. Nu matchar regeln den andra hosten →
   `Service presentation-api:8080` → en **API-pod** (.NET).
10. **API:t (`POST /jobs`)** gör tre saker i Redis och svarar sedan direkt:
    - sparar ljud-bytes under nyckeln `job:<id>:audio`,
    - skapar en hash `job:<id>` med `status=queued` och `filename`,
    - gör `LPUSH jobs <id>` (lägger jobb-id:t i kö-listan).
    - returnerar `{ "id": "<id>", "status": "queued" }`.
    API:t hittar Redis via `REDIS_URL=redis://redis:6379`. Namnet `redis` slås
    upp av klustrets interna DNS (CoreDNS) till `Service redis` → redis-podden.
11. Browsern börjar **polla**: `GET api.presentation.local/jobs/<id>` varannan
    sekund. API:t gör `HGETALL job:<id>` och returnerar status (och rapporten
    när den finns).
12. **Samtidigt**, helt oberoende, snurrar **worker-podden** i en loop:
    - `RPOP jobs` → får ett `<id>` (annars `None`, sov en sekund, försök igen),
    - sätter `status=working`,
    - hämtar ljudet (`GET job:<id>:audio`), skriver det till en temporär fil,
    - anropar **Gemini** över internet (med `GEMINI_API_KEY` + `GEMINI_MODEL`),
    - får tillbaka rapporten, gör `HSET job:<id> status=done report=<JSON>`,
    - raderar `job:<id>:audio` (behövs inte mer) och sparar även en kopia på
      disk: `runs/<id>/report.json`.
13. Nästa poll från browsern ser `status=done` + `report`. React slutar polla
    och ritar upp rapporten. **Klart.**

### Varför just så här?

- **Kö i stället för direktanrop:** om API:t väntade på Gemini (upp till 90 s)
  skulle varje uppladdning blockera en förbindelse. Med kön svarar API:t på
  millisekunder och workern jobbar i bakgrunden.
- **Workern har ingen Service:** inget anropar *in* till den — den *hämtar* bara
  jobb ur kön. Därför behövs inget stabilt namn/IP framför den.
- **`RPOP` är atomärt:** kör du flera workers tar varje jobb hamna hos exakt en
  av dem. Det är så du skalar: `kubectl scale deployment presentation-worker
  --replicas=3`.

---

## 4. Tjänsterna var för sig

### UI — `ui/` (React + TypeScript, Vite, nginx)
- En enda sida (`src/App.tsx`): välj fil → `POST /jobs` → polla `GET /jobs/{id}`
  → rita rapport.
- Byggs av Vite till statiska filer. I imagen serverar **nginx** dem; en
  SPA-fallback (`try_files … /index.html`) gör att okända sökvägar ändå ger
  appen i stället för 404.
- **Statslös** med flit: inga användarsessioner i minnet → kan skalas till hur
  många repliker som helst. (Det var skälet att välja React framför Blazor
  Server, som hade krävt sticky sessions.)

### API — `api/` (ASP.NET Core minimal API, .NET 10)
- "Ytterdörren." Två endpoints: `POST /jobs` (ta emot + köa) och
  `GET /jobs/{id}` (status/rapport).
- En delad Redis-anslutning (StackExchange.Redis). Ingen Gemini-nyckel här —
  bara workern pratar med Gemini.
- Har **CORS** påslaget eftersom browsern anropar den från en annan host.

### Redis (`redis:7`, standardimage)
- Kön (`jobs`-listan) **och** mellanlager för jobbens status/rapport.
- Jobbar i minnet men sparar till disk via en **PVC** — se [avsnitt 5](#5-redis-kön-och-datamodellen).

### Worker — `worker/` (Python)
- Pollar kön med `RPOP` (inte blockerande `BRPOP` — det timeout:ar mot rootless
  podman), kör den oförändrade Gemini-analysen, skriver resultatet tillbaka.
- Innehåller den gamla Stage 0-koden: `pipeline.py`, `gemini_analyzer.py`,
  `schema.py` (Pydantic-modellen), `prompt.md` (coaching-prompten på svenska).

---

## 5. Redis: kön och datamodellen

Tre sorters nycklar används (sett direkt i koden):

| Nyckel | Typ | Vad | Livslängd |
|---|---|---|---|
| `jobs` | **list** | kön. API:t `LPUSH`, workern `RPOP` → FIFO | id:t tas bort när workern plockar det |
| `job:<id>` | **hash** | `status` (`queued`→`working`→`done`/`error`), `filename`, `report` (JSON), ev. `error` | 7 dagar från uppladdningen |
| `job:<id>:audio` | **string** | råa ljud-bytes | raderas av workern när jobbet är klart, annars efter 7 dagar |

**Livslängd (TTL):** API:t sätter en utgångstid på 7 dagar när jobbet skapas, och sedan
raderar Redis nyckeln själv. Inget städjobb behövs.

- **Varför i API:t och inte i workern?** Där *föds* jobbet. Då städas även jobb som
  misslyckas eller där workern dör halvvägs.
- **`HSET` behåller TTL:n, `SET` nollställer den.** Workern uppdaterar hashen med `HSET`,
  så klockan tickar vidare. Hade den skrivit om nyckeln med `SET` hade tiden försvunnit.
- **Gamla nycklar påverkas inte.** Jobb som skapades före ändringen har ingen TTL.

**Testat live:** ett nytt jobb gav `TTL` = 604755 (7 dagar minus 45 s), ett gammalt gav `-1`.

**Fälla: `latest` är det CI senast byggde, inte det du senast committade.** Första testet gav
`-1` för att committen inte var pushad. Ordningen är: push → vänta på grön CI →
`kubectl rollout restart`. Startar man om för tidigt hämtas den gamla imagen, utan felmeddelande.

**Stateless vs stateful — därför skalas Redis inte som de andra.** API, worker och
UI är *stateless*: de äger ingen egen data, så vilken replik som helst duger och du
kan skala dem fritt (det var hela React-valet). Redis är *stateful* — den **är** den
delade datan. Skalar du redis-Deployment:en till flera repliker får du flera
*separata* Redis i minnet som inte delar data; Service:n lastbalanserar slumpvis →
API:t lägger ett jobb i en pod, workern pollar en annan → jobb "försvinner", helt
tyst (inget felmeddelande). Så: **skala workern, aldrig Redis.** Vill man på riktigt
ha flera Redis krävs replikering/kluster via en `StatefulSet` (stabil identitet + PVC
per pod), inte en vanlig Deployment — en helt egen värld, långt bortom den här appens
behov.

### Beständig lagring: PVC

En containers filsystem dör med containern. Data som ska överleva måste ligga utanför:

- **PVC** (PersistentVolumeClaim) — *beställningen*: "jag behöver 1 Gi".
- **PV** (PersistentVolume) — *disken* som klustret skapar för att uppfylla den.
- **StorageClass** — *vilken sorts* disk, och vem som skapar den.

Podden monterar PVC:n på `/data`. Byts podden ut kopplas samma disk till den nya.

Tre val och varför:

- **`--appendonly yes` (AOF):** en disk hjälper bara om Redis skriver till den. AOF loggar
  varje ändring, så vi förlorar högst någon sekund vid en krasch.
- **`strategy: Recreate`:** en vanlig utrullning startar den nya podden *innan* den gamla
  stoppas. Två Redis på samma disk kan förstöra datan, så här stoppas den gamla först.
- **`storageClassName: csi-hostpath-sc`:** minikubes standardlagring stöder inte
  flernodskluster. Vi använder tillägget `csi-hostpath-driver` i stället.

**Testat live:** vi sparade en nyckel med `redis-cli SET`, raderade podden två gånger och
läste tillbaka värdet. Nytt poddnamn varje gång, samma nod (`minikube-m02`), datan kvar.
Jämför med UI-testet i [avsnitt 11](#11-observability-mäta-klustret-prometheus--grafana):
där *skulle* ändringen försvinna, eftersom den låg i containerns eget filsystem.

**Fälla: `rollingUpdate: Forbidden` vid `helm upgrade`.** Byter man en befintlig Deployment
till `Recreate` kan det ta stopp. Kubernetes fyllde från början själv i inställningar under
`rollingUpdate`, och Helm rör inte fält som Helm inte har satt. Lösning:
`kubectl delete deployment redis` och sedan `helm upgrade` igen (ger ett kort avbrott).

**PVC är inte backup:** raderas PVC:n eller klustret försvinner datan. Ett jobb som workern
redan plockat med `RPOP` när *workern* dör räddas inte heller, det är ju borta ur kön.

Titta själv (infra, kör i egen terminal):
```bash
kubectl exec -it deploy/redis -- redis-cli
#   KEYS *            alla nycklar
#   LRANGE jobs 0 -1  vad som ligger i kön
#   HGETALL job:<id>  status + rapport för ett jobb
#   TTL job:<id>      sekunder kvar (-1 = ingen utgångstid, -2 = nyckeln finns inte)
```

---

## 6. Kubernetes-byggstenarna vi använder

Alla manifest ligger handskrivna i `k8s/` (vi valde att förstå rå YAML innan
Helm). Objekten och *varför* de finns:

- **Deployment** — beskriver *önskat läge* för en tjänst: vilken image, hur många
  repliker. Kubernetes ser till att verkligheten matchar (startar om kraschade
  poddar osv). Vi har en per tjänst: `redis`, `presentation-api`,
  `presentation-worker`, `presentation-ui`.
- **ReplicaSet** — håller rätt *antal* kopior av *en* version av podden. Skapas av
  Deployment:en, aldrig för hand: `Deployment → ReplicaSet → Pod` (syns i poddnamnet
  `presentation-ui-6bfb44f98c-j77wg`). Varje ny version (image, env, probe, `rollout
  restart`) får ett nytt ReplicaSet, och de gamla ligger kvar med 0 poddar som historik (högst
  10 per Deployment). Därför kan dashboarden visa 19 ReplicaSets men bara 4 poddar.
- **Service** — ett stabilt namn + IP framför en uppsättning poddar, med
  lastbalansering. Poddar är flyktiga (IP ändras); Servicen är det fasta. Typen
  **ClusterIP** = nåbar bara *inne* i klustret. (`redis`, `presentation-api`,
  `presentation-ui` har en var; workern har ingen — inget anropar in till den.)
- **Ingress** — regler för hur trafik *utifrån* når Services, baserat på host.
  Vår `ingress.yaml` har två hosts. Själva jobbet görs av **ingress-nginx-
  controllern** (minikubes `ingress`-addon), som förvandlar reglerna till riktig
  nginx-konfiguration.
- **ConfigMap** — icke-hemlig konfiguration som nyckel/värde
  (`presentation-config`: `GEMINI_MODEL`, `GEMINI_TIMEOUT_S`, `REDIS_URL`,
  `API_BASE_URL`).
- **Secret** — hemlig konfiguration (`presentation-secrets`: `GEMINI_API_KEY`).
  Skapas *out-of-band* från `.env`, hamnar aldrig i git.
- **Cluster-DNS (CoreDNS)** — det som gör att tjänster hittar varandra på
  *namn* (`redis`, `presentation-api`) i stället för hårdkodade IP:n. Det är
  därför `REDIS_URL=redis://redis:6379` fungerar.

Klustret är en **minikube** med **två noder** (kvm2-drivrutin), så vi ser hur
poddar schemaläggs över flera noder. (Från början tre, se nedan.)

**Noderna kostar minne, inte poddarna.** Mätt med `kubectl top pods -A` (kräver
`minikube addons enable metrics-server`): appen tog ~185 MB och alla poddar ihop ~850 MB,
men de tre virtuella maskinerna tog 5,8 GB. Därför tog vi bort en nod, vilket frigjorde ~2 GB.

**Ta bort en nod säkert:**
```bash
kubectl get pods -A -o wide                    # vad ligger på noden? någon disk?
kubectl drain <nod> --ignore-daemonsets --delete-emptydir-data
minikube node delete m03
```
- **cordon** = inga nya poddar hit. **drain** = cordon + stäng ner poddarna, så att de startas
  på andra noder. DaemonSet-poddar hör till noden och följer med den när den tas bort.
- **Kolla diskarna först.** Redis disk ligger lokalt på `minikube-m02`. Tas den noden bort
  försvinner datan.
- **Poddar flyttar inte tillbaka själva.** Kubernetes väljer nod bara när en podd *skapas*.

**Deklarativt, inte imperativt:** `kubectl apply -f k8s/` *skickar* önskat läge
till klustret. Att ändra en YAML-fil på disk gör ingenting förrän du applar.
- Ändrar du en **Deployment** → nya poddar rullas ut automatiskt vid `apply`.
- Ändrar du bara en **ConfigMap/Secret** som läses som env → de redan körande
  poddarna uppdateras *inte* av sig själva (env fryses vid start). Då krävs
  `kubectl rollout restart deployment/<namn>`.

---

## 7. Nätverk, hosts och CORS

- **Två hosts, en ingress:** `presentation.local` → UI, `api.presentation.local`
  → API. Båda pekas mot `minikube ip` i din `/etc/hosts`. Ingress-controllern
  skiljer dem åt på `Host:`-huvudet.
- **Varför egen host åt API:t?** Vi valde att låta browsern prata **direkt** med
  API:t (i stället för att proxa via UI:t). Det håller UI och API fristående.
  Priset är CORS.
- **CORS** (Cross-Origin Resource Sharing) — en säkerhetsmekanism i browsern:
  en sida på origin A får inte läsa svar från origin B om inte B uttryckligen
  tillåter det. Eftersom sidan ligger på `presentation.local` och API:t på
  `api.presentation.local` är det olika origins. Därför slår API:t på CORS
  (`AddCors`/`UseCors`, tillåtna origins via `CORS_ORIGINS`). Utan det skulle
  browsern blockera pollningen.
- **`proxy-body-size: "0"`** i ingressen = ingen storleksgräns på uppladdningar
  (ljudfiler kan vara stora).

---

## 8. Runtime-konfig (dev/prod)

**Problemet:** en React-SPA är statiska filer som körs i browsern. Vite bakar in
`VITE_API_BASE_URL` vid *byggtid*, så API-adressen fastnar i JS-bundlen. Då kan
samma image inte återanvändas i flera miljöer utan att byggas om.

**Lösningen (runtime-konfig):** adressen läses i stället vid *start* av
containern.
- `ui/index.html` laddar `/config.js` **före** React. `config.js` sätter
  `window.__APP_CONFIG__ = { apiBaseUrl: "…" }`.
- `src/App.tsx` läser `window.__APP_CONFIG__?.apiBaseUrl` först, annars Vite-
  variabeln (nu bara en dev-fallback).
- I nginx-imagen ligger `ui/40-config.sh` i `/docker-entrypoint.d/` — nginx-
  basbilden kör alla skript där **innan** servern startar. Skriptet skriver
  `config.js` utifrån miljövariabeln `API_BASE_URL`.
- `ui/public/config.js` är standardvärdet för lokal `npm run dev`.

**Resultat:** *en* image, valfri miljö utan ombyggnad. `k8s/ui.yaml` injicerar
`API_BASE_URL` från ConfigMap:en; byter du värdet + `rollout restart` pekar UI:t
om. Bevisat i klustret genom att flippa till en staging-host och tillbaka.

- **dev** = `npm run dev` lokalt → `public/config.js` (`localhost:8080`).
- **prod** = nginx-imagen i klustret → `config.js` genererad vid start ur
  `API_BASE_URL`.

---

## 9. DevOps-kedjan: från kod till körande pod

Den mentala kedjan — varje pil måste triggas, inget sker av sig självt när du
sparar en fil:

```
källkod  →(bygg)→  image  →(push)→  registry (ghcr)  →(pull)→  nod  →  pod
```

- **Bygg:** en image skapas av en `Dockerfile`. Varje tjänst har sin egen
  (`api/`, `worker/`, `ui/`). UI och .NET använder **multi-stage**: ett tungt
  bygg-steg, sedan en liten körbild.
- **CI (GitHub Actions):** `.github/workflows/build.yml` kör vid push till
  `main`, bygger de images vars mapp har ändrats och pushar dem till
  `ghcr.io/codingcalm/presentation-{api,worker,ui}`, taggade både `:latest` och
  commitens `:<sha>` (oföränderlig). De tre ghcr-paketen är satta **Public**.
- **Taggen skrivs in i git (en per image).** Efter bygget ändrar CI `images.<namn>.tag` i
  `chart/values.yaml` till den nya SHA:n och committar. Argo CD ser ändringen och rullar ut:
  ```
  git push → CI bygger api:<sha> → CI committar taggen → Argo ser skillnad → ny podd
  ```
  - *Varför inte `:latest`?* Texten är likadan före och efter, så Argo ser ingen ändring.
  - *Varför en per image?* CI bygger bara det som ändrats; en gemensam SHA saknas för resten.
  - *Ingen evig loop:* pushar gjorda med `GITHUB_TOKEN` startar inte nya workflows.
  - *Backa:* `git revert` på CI:s commit (`deploy: update image tags ...`).
  - *Kom ihåg `git pull`* innan du jobbar vidare, för CI har committat till `main`.
  - *Är SHA en bra tagg?* Ja, vanligt i GitOps: unik och visar exakt vilken kod som kör.
    Versionsnummer (`1.4.0`) passar när man släpper medvetet. Större team lägger ofta
    `chart/` i ett eget repo, så att CI:s commits inte blandas med koden.
  - *Status:* klustret kör på egna SHA-taggar per image (verifierat). Att **CI skriver in
    taggen** är provkört lokalt men ännu ej i GitHub Actions. Det testas vid nästa ändring i
    `api/`, `worker/` eller `ui/`.
- **Registry (ghcr):** där imagerna bor så klustret kan hämta dem.
- **Pull:** noden hämtar imagen. `imagePullPolicy: Always` = hämta `:latest` på
  nytt vid varje podstart. (Men den kan bara hämta det som faktiskt är
  publicerat — den upptäcker inte dina lokala filändringar.)

**Två sätt att få en image in i klustret:**
- **Väg A (lokalt):** `podman build` på din maskin → `podman save` till en tar →
  `minikube image load`. (Tar-omvägen behövs för att minikube inte läser podmans
  lager direkt.) Självständigt, kräver ingen push.
- **Väg B (ghcr):** commita + pusha → CI bygger och publicerar → noden drar ner
  den när Argo CD rullar ut den nya taggen.

> Obs: minikube-VM:en har haft strul att nå vissa externa register
> (`registry.k8s.io`-varning vid start), men `ghcr.io` gick bra. Går en pull
> sönder (`ImagePullBackOff`) är väg A reservutgången.

---

## 10. Helm: paketera manifesten (och varför)

> **Din egen fråga, rakt på:** *"Det funkade ju lika bra med `kubectl apply` — vad
> tjänade jag på Helm?"* Ärligt svar: för **ett** statiskt, lokalt kluster som
> ditt *vinner du nästan ingenting i dag*. `apply` räcker. Helm är inte en ersättare
> som gör samma sak bättre — det är ett **paketerings- och livscykel-lager
> ovanpå** samma `apply`. Vinsten syns först när något av tre dyker upp:
> **variation** (flera miljöer), **upprepning** (samma värden på många ställen) och
> **livscykel** (installera/uppgradera/rulla tillbaka/avinstallera som *en enhet*).
> Du förlorade alltså inget — du skaffade ett verktyg vars nytta växer med projektet.

### Vad Helm faktiskt är

Tre ord räcker för grunden:

| Begrepp | Vad | I vårt fall |
|---|---|---|
| **Chart** | ett paket = mallar + standardvärden | mappen `chart/` |
| **Values** | alla värden som kan variera, på *ett* ställe | `chart/values.yaml` |
| **Release** | en *installerad* instans av chartet, med ett namn | `presentation` (`helm list`) |

Mallarna i `chart/templates/` är dina gamla `k8s/`-filer, men med "hål":
`image: {{ .Values.images.api.repository }}:{{ .Values.images.api.tag }}`. Helm fyller i hålen från
`values.yaml` och skickar resultatet till klustret.

### Hur det fungerar mekaniskt (viktigt för att det ska klicka)

```
helm install  →  rendera mallar + values till färdig YAML  →  skicka till k8s-API:t
                                                               (samma API som 'apply')
                 +  spara en "release" i klustret (REVISION 1, 2, 3 …)
```

Poängen: **Helm pratar med exakt samma Kubernetes-API som `kubectl apply`.** Det
skapar samma sorts Deployments/Services. Skillnaden är att Helm *dessutom* kommer
ihåg att de här objekten hör ihop i en namngiven release, och sparar varje version
(revision) i klustret. Det är den minnesbiten som ger alla fördelarna nedan.

### De konkreta vinsterna — med *dina* exempel

1. **En enhet, inte sex lösa filer.** `helm install presentation ./chart` skapar
   allt; `helm uninstall presentation` tar bort *precis* det releasen skapade. Med
   `apply` måste du minnas vilka filer du applat för att städa rätt (`kubectl delete
   -f k8s/` — och missar du en fil ligger den kvar och spökar).

2. **Byt miljö utan att röra manifesten.** Vill du köra en staging med en annan
   API-host och tre workers? Med `apply` får du redigera YAML-filer (och råka
   checka in miljöspecifika värden). Med Helm ändrar du *värden*, inte mallar:
   ```bash
   helm upgrade presentation ./chart \
     --set replicas.worker=3 \
     --set hosts.api=api.staging.local
   ```
   Eller en egen `values-staging.yaml` med bara det som skiljer: `helm upgrade ... -f
   values-staging.yaml`. Samma mallar, olika värden.

3. **Slut på copy-paste.** Image, tagg och `imagePullPolicy` stod hårdkodade på
   tre ställen i `k8s/`. I chartet står allt samlat i `values.yaml`,
   med en exakt version per image.

4. **Ångra — på riktigt.** Det här är det `apply` inte har. Varje `install`/`upgrade`
   blir en **revision**:
   ```bash
   helm history presentation            # se alla revisioner
   helm rollback presentation 1         # tillbaka till revision 1 om en uppgradering strular
   ```
   Med rå YAML får du själv hitta och återapplicera den gamla versionen.

5. **Versionerat & delbart paket.** `Chart.yaml` har en version (`0.1.0`). Chartet
   kan paketeras (`helm package`) och installeras av namn från ett arkiv — så här
   installerar folk t.ex. Redis, Prometheus osv. med *ett* kommando.

### Vad vi la i värden (och vad vi medvetet lät vara)

- **Lyft till `values.yaml`** (det som varierar): `images.*` (adress + tagg per image),
  `pullPolicy`, `replicas.{api,worker,ui}`, hela `config.*`-blocket (→ ConfigMap),
  `hosts.{ui,api}` (→ Ingress).
- **Lämnat hårdkodat** (med flit): **resursnamnen** (`redis`, `presentation-api`
  …) — för klustrets DNS bygger på dem; templatade vi namnen skulle tjänsterna
  sluta hitta varandra. Och **`redis:7`** — en extern image som aldrig varierar per
  miljö. Lärdom: *ett chart templatar bara det som faktiskt ändras; resten hålls
  enkelt.*

### Fälla 1: `{{ }}` i kommentarer utvärderas ändå

Go-mallmotorn kör över **hela filens text innan YAML läses**. Därför utvärderas
`{{ }}` **även i en `#`-kommentar**. Vi skrev `{{ ... }}` i en förklarande kommentar
och `helm lint` small direkt (`unexpected <.> in operand`). Regel: **skriv aldrig
bokstavliga krullparenteser i en chart-kommentar.**

### Fälla 2: `helm upgrade` utan värde-flaggor behåller dina gamla `--set`

Det här luras lätt, för det är tvärtemot intuitionen. När du kör `helm upgrade`
**utan** några värde-flaggor (`--set`/`-f`) så *återanvänder* Helm den förra
releasens användar-angivna värden (motsvarar `--reuse-values`) — den faller
**inte** tillbaka på chartets `values.yaml`. Ger du inga nya värden tolkar Helm det
som "behåll det jag redan satt".

Vi gick rakt in i den när vi skalade workern:

| Revision | Kommando | `replicas.worker` | Resultat |
|---|---|---|---|
| 1 | `helm install presentation ./chart` | 1 (chart-default) | 1 worker |
| 2 | `helm upgrade … --set replicas.worker=3` | 3 (override) | 3 workers |
| 3 | `helm upgrade presentation ./chart` *(inga flaggor)* | **3** — overriden *återanvändes* | **fortfarande 3** ← fällan |
| 4 | `helm upgrade … --reset-values` | 1 (tillbaka till chart-default) | 1 worker |

**Se vad releasen faktiskt tror:**
```bash
helm get values presentation     # visar bara DINA overrides (tom = inga → allt från values.yaml)
```

**Så här styr du det medvetet:**
- `--set x=y` / `-f fil.yaml` → lägg på/ändra ett värde (ovanpå det som redan gäller).
- `--reset-values` → släng alla tidigare overrides, använd chartets `values.yaml`.
- `--reuse-values` → behåll förra releasens värden explicit (samma som "inga flaggor").

Lärdomen: vill du att en ändring i `values.yaml` ska slå igenom, se till att inget
gammalt `--set` ligger kvar och skuggar den — kör `--reset-values`, eller sätt
värdet explicit.

### Fälla 3: `--set imageTag=<sha>` kräver att committen byggde *alla* tre images

> **Löst:** `imageTag` finns inte längre, varje image har en egen tagg (se
> [avsnitt 9](#9-devops-kedjan-från-kod-till-körande-pod)). Texten är kvar som bakgrund.

CI (`build.yml`) bygger bara den image vars **mapp ändrats** (via `dorny/paths-filter`).
Men chartet har *ett* `imageTag` som gäller **alla tre** images. Kör du `helm upgrade
--set imageTag=<sha>` med en SHA från en commit som bara rörde `api/`, finns
`presentation-api:<sha>` men **inte** `presentation-ui:<sha>` / `presentation-worker:<sha>`.
Resultat: api rullar fint, medan ui/worker fastnar i `ImagePullBackOff` (`not found`)
— och eftersom de *gamla* poddarna lever vidare märks det först vid en omstart
(t.ex. efter `minikube start`).

Vi gick rakt i den en morgon efter `minikube start`: gårdagens `metrics`-commit var
api-only, så releasen pekade ui/worker mot en SHA som aldrig byggts. Fix: peka om till
en tagg som finns för alla tre — enklast `helm upgrade presentation ./chart --set
imageTag=latest`. En SHA-pinning funkar bara om committen rörde alla tre tjänsterna
(så CI byggde alla tre med samma SHA).

### Förhållandet till `k8s/`

Vi **behöll** `k8s/` som den handskrivna referensen att jämföra mot — chartet
ersätter den inte. Kör du båda samtidigt krockar de dock (samma objekt-namn), så
välj en väg i taget: `kubectl apply -f k8s/` **eller** `helm install`.

### Verifierat

På det (ombyggda) 3-nodsklustret med **Helm v4.2.2**: `helm lint ./chart` rent →
`helm template` → `helm install presentation ./chart` (REVISION 1, `deployed`) →
alla fyra poddar `Running` → uppladdning via UI:t gav en rapport. Exakt samma
resultat som `apply`, men nu paketerat.

---

## 11. Observability: mäta klustret (Prometheus + Grafana)

Stage 6:s observability-spår. Målet: kunna **se** vad som händer i klustret i stället
för att gissa. Byggt i fyra små steg (probes → metrics-endpoints → Prometheus →
Grafana), handskrivet i `k8s/monitoring/` (samma "förstå innan Helm"-vana som `k8s/`;
monitoring hålls medvetet skilt från appen — det är dess egen angelägenhet och ligger
*inte* i Helm-chartet).

### Två verktyg, två roller

- **Prometheus** — *samlar in och lagrar* mätvärden (en tidsserie-databas). Den
  **hämtar** (scrapar) `/metrics` från varje tjänst var 15:e sekund och sparar
  siffrorna. Frågespråk: **PromQL**.
- **Grafana** — *visualiserar* datan i dashboards. Den äger ingen egen data; den
  frågar Prometheus.

Prometheus = insamling + lager; Grafana = fönstret mot datan.

### Pull, inte push (och varför det spelar roll)

Prometheus **hämtar** själv — tjänsterna skickar ingenting. Alltså måste varje tjänst
som ska mätas **lyssna på HTTP och svara på `/metrics`**:

- **API:t** är redan en webbserver → räckte med två rader (`app.UseHttpMetrics()` +
  `app.MapMetrics()`, paketet `prometheus-net.AspNetCore`). Serverar `/metrics` på :8080.
- **Workern** var *ingen* server — bara en loop som hämtar ur Redis. Den hade ingen
  dörr att knacka på. Därför gav vi den en egen liten HTTP-server:
  `prometheus_client.start_http_server(8000)` i en **bakgrundstråd** (loopen blockeras
  inte). Paket: `prometheus-client`.

> **Azure-parallell:** Application Insights är typiskt **push** (SDK:t skickar
> telemetri *ut* till tjänsten). Prometheus är motsatsen — den drar in. Samma mål,
> motsatt riktning.

### Två sorters mätvärden: counter vs gauge

| Typ | Beteende | Exempel (våra) | Frågas med |
|---|---|---|---|
| **Counter** | växer bara (nollas vid omstart) | `jobs_processed_total`, `jobs_failed_total`, `http_requests_received_total` | `rate(...[5m])` — takten, inte totalen |
| **Gauge** | upp och ner, ett nuläge | `jobs_queue_depth`, `up`, minne | läs rakt av |

Bil-liknelsen: counter = vägmätaren (bara uppåt), gauge = hastighetsmätaren (upp/ner).
I workern ökas counters med `.inc()` (symmetriskt i loopen: lyckat → `JOBS_PROCESSED`,
fel → `JOBS_FAILED`), och gaugen sätts med `.set(r.llen("jobs"))` varje varv.

### Service bara för metrics (och 1-replica-haken)

Workern hade ingen Service (inget anropar in till den). För att Prometheus ska nå den
på ett *stabilt namn* (inte flyktiga pod-IP:n) la vi till en Service
`presentation-worker:8000` — enbart för skrapning.

**Viktig hake:** en ClusterIP-Service **lastbalanserar** varje anrop till en slumpvis
pod. Med *en* worker funkar ett statiskt scrape-mål perfekt. Men skalar du workern till
flera repliker skulle varje skrap träffa en slumpvis pod → counters hoppar och blir
meningslösa. Rätt lösning då är **Kubernetes service discovery** (Prometheus upptäcker
och skrapar *varje* pod för sig, med egen `instance`-etikett) + RBAC — parkerat tills
vi faktiskt skalar. Alltså: att skala workern är själva triggern att byta till service
discovery.

### Prometheus: configen och `up`

`k8s/monitoring/prometheus.yaml` = ConfigMap (`prometheus.yml` med statiska scrape-mål)
+ Deployment (`prom/prometheus`, monterar configen på `/etc/prometheus`) + Service
(:9090). Två mål: `presentation-api:8080` och `presentation-worker:8000`.

- `up` → `1` om målet nås, `0` annars. `up{job="presentation-api"}` = 1 betyder lyckad
  scrape. Samma info finns under **Status → Targets** i UI:t.
- `prometheus.yml` ligger i en ConfigMap. Prometheus läser den bara **vid start** och
  bevakar den inte, så efter `kubectl apply` av en config-ändring behövs
  `kubectl rollout restart deployment/prometheus` för att den ska slå igenom. (Mönstret
  från [avsnitt 6](#6-kubernetes-byggstenarna-vi-använder): `apply` uppdaterar objektet,
  men en körande process börjar inte använda det nya av sig själv.)

### Grafana: datakälla som kod + `access: proxy`

`k8s/monitoring/grafana.yaml` = ConfigMap + Deployment (`grafana/grafana`, :3000) +
Service. Datakällan **provisioneras som kod**: en ConfigMap monterad på
`/etc/grafana/provisioning/datasources`, som pekar på `http://prometheus:9090`. Så
Grafana kommer upp **redan kopplad** — inget klickande. Login `admin`/`admin`.

`access: proxy` betyder att **Grafana-servern** (i sin pod) frågar Prometheus — inte din
browser. Därför funkar det interna namnet `prometheus` (cluster-DNS): browsern når aldrig
`prometheus`, men Grafana-podden gör det. Kedjan vid en panel:

```
browser ─(port-forward)→ Grafana-pod ─(http://prometheus:9090/api/v1/...)→ Prometheus-pod
        ←──────────────── graf ←──────────────────── JSON (tidsserier) ←──┘
```

### port-forward: admin-tunneln

Varken Prometheus eller Grafana har Ingress (med flit). Vi når deras UI via
`kubectl port-forward deployment/<namn> <lokal>:<pod>`, t.ex. `9091:9090` eller
`3000:3000`.

Vad det är: `kubectl` öppnar en port på **din laptop** och rör den genom **Kubernetes
API-servern** (som kubectl redan är inloggad mot) rakt in till podden. Det är **inte** en
publik dörr som Ingress — det är **admin-tunneln du redan har nycklarna till**, tillfällig
och bara för dig. Perfekt för att snabbt peta på ett internt UI medan man lär sig; inte
för produktion. (Vänster port = din laptop, höger = podden; de får skilja sig — vi körde
`9091:9090` när 9090 var upptagen lokalt. Stänger du tunneln händer inget med poddarna,
du tappar bara din väg in.)

### Probes: liveness vs readiness

En **probe** är en hälsokontroll du konfigurerar i Deployment:en; Kubernetes knackar på
en endpoint och **agerar** på svaret:

- **livenessProbe** misslyckas → **starta om** containern (botar en *hängd* process).
- **readinessProbe** misslyckas → **ta ur trafik** (ur Service:ns endpoints), *ingen*
  omstart; tillbaka när den svarar igen.

Utan probe vet k8s bara "körs processen?" — den missar *hängd men levande* och *inte redo
än*. (En process som faktiskt **dör** startas om ändå, helt utan probe.)

| Tjänst | Endpoint att proba | Probe konfigurerad? |
|---|---|---|
| **api** | `/healthz` + `/readyz` (pingar Redis) | ✅ liveness + readiness |
| **worker** | `/metrics` (:8000, sedan idag) | ❌ medvetet parkerad (en krasch startar om den ändå) |
| **ui** | `/` (nginx, :80) | ✅ liveness + readiness |

Skillnad **endpoint vs probe:** endpointen är en dörr tjänsten *exponerar*; proben är en
kontroll *i Kubernetes* som knackar på den och agerar. Workern fick en endpoint idag — det
är det som nu **gör en probe möjlig**. För workern är **liveness** det intressanta (fånga
en hängd loop); readiness spelar mindre roll eftersom ingen skickar trafik in till den.

**UI:ts probes — två saker att minnas:**

- **Proba bara dig själv.** UI-proben frågar nginx, inte API:t. Annars skulle ett API-fel
  även ta ner UI:t (och en liveness-probe skulle starta om en frisk nginx i onödan).
- **SPA-fallbacken döljer 404.** `try_files ... /index.html` gör att nginx svarar `200` på
  *vilken* okänd sökväg som helst. En probe mot ett påhittat `/healthz` ser alltså grön ut
  utan att någon sådan endpoint finns. Därför probar vi ärligt `/`.

**Testat live:** vi raderade `index.html` inne i podden (`kubectl exec ... -- rm`).

| Poddens ålder | Vad som syntes | Varför |
|---|---|---|
| 101 s | `0/1 Running`, 0 omstarter | readiness gav upp (3 missar × 5 s) → ingen trafik |
| 111 s | `RESTARTS 1` | liveness gav upp (3 missar × 10 s) → omstart |
| 111 s | `1/1 Running` | ny container från imagen → `index.html` tillbaka |

Lärdom: omstarten byter **containern**, inte **podden** (samma poddnamn). Containerns
filsystem återställs från imagen, så ändringar gjorda med `exec` försvinner. Det är därför
en omstart botar just det här felet — ett fel *i imagen* hade kommit tillbaka varje gång.

### Ingen lagring (PVC) — allt är flyktigt

Varken Prometheus mätdata eller Grafanas UI-byggda dashboards har PVC → de **försvinner
när poden byts ut** (`minikube stop/start`, `rollout restart`). Datakällan överlever dock
alltid — den är *kod* i ConfigMap:en. Beständighet (PVC och/eller dashboards-som-kod,
dvs. provisionera dashboard-JSON via ConfigMap precis som datakällan) är parkerat.

### Azure-parallellen

Du har byggt för hand exakt det som **Azure Managed Prometheus + Azure Managed Grafana**
kör under huven — samma två open source-verktyg. Skillnaden: Azure = *managed* (du ser
bara portalen) och App-Insights-stilen *push*; här = *self-hosted* + *pull*, så du ser
hela maskineriet. (PromQL ↔ KQL; Grafana ↔ Azure Workbooks/Dashboards.) Du har alltså
lärt dig *grunden* som managed-tjänsterna vilar på.

---

## 12. Hemligheter och konfiguration

- **Gemini-nyckeln** ligger i en Kubernetes-**Secret** (`presentation-secrets`),
  som klustret skapar från den krypterade filen `k8s/sealed-secret.yaml` (se nedan).
  Nyckeln hamnar **aldrig i klartext i git** (`.env` är `.gitignore`:ad). Den injiceras i
  worker-podden som miljövariabeln `GEMINI_API_KEY`.
- **Icke-hemlig konfig** ligger i en **ConfigMap** (`presentation-config`) och
  injiceras som env i berörda poddar.
- **Bra att veta:** en Kubernetes-"Secret" är bara base64 i vila + skyddad av
  behörigheter (RBAC). Inne i podden syns `GEMINI_API_KEY` som vanlig klartext i
  `env`. Sealed Secrets skyddar hemligheten *i git*, inte inne i klustret.
- **Varför `rollout restart` ibland behövs:** env-variabler (från ConfigMap/
  Secret) läses bara när podden startar. Ändrar du bara värdet måste podden
  startas om för att plocka upp det.

### Sealed Secrets: hemligheten krypterad i git

**Problemet:** allt utom nyckeln gick att återskapa från repot. En vanlig Secret kan inte
ligga i git, för base64 är *kodning*, inte kryptering — vem som helst kan läsa den.

**Lösningen är en brevlåda:** alla kan lägga i brev (kryptera med den publika nyckeln), men
bara klustret kan öppna den (med den privata nyckeln, som aldrig lämnar klustret).

```
.env → kubeseal krypterar → k8s/sealed-secret.yaml (git) → controllern låser upp → Secret → workern
```

- **controllern** körs i `kube-system` och är en egen Helm-release.
- **`kubeseal`** är kommandot på datorn som krypterar.

**Byta nyckel:** ändra `.env` och kör sedan:
```bash
kubectl create secret generic presentation-secrets --from-env-file=.env \
  --dry-run=client -o yaml | kubeseal -o yaml > k8s/sealed-secret.yaml
kubectl apply -f k8s/sealed-secret.yaml
kubectl rollout restart deployment/presentation-worker   # env läses bara vid start
```

**Testat live:** vi raderade `presentation-secrets`, och controllern återskapade den inom 5 s.
(Ett Gemini-anrop med den återskapade nyckeln gav 503, överbelastad modell, så en färdig
rapport återstår att se.)

**Fällor:**
- **Behåll `.env`.** `minikube delete` tar bort den privata nyckeln. Då går filen i git inte
  att öppna, och man får kryptera om.
- **En Secret som redan finns** skrivs inte över förrän den fått annoteringen
  `sealedsecrets.bitnami.com/managed=true`.
- **Namn och namespace är inbakade** i krypteringen. Byter man något av dem måste man kryptera om.
- **Raderas SealedSecret-objektet försvinner även Secreten**, eftersom den ägs av det.

---

## 13. Vad varje stage lärde oss

Speglar [`mvp-plan.md`](mvp-plan.md). Alla stegen nedan är **klara**.

- **Stage 0 — Python-MVP:** projektstruktur, venv, env-variabler för API-nyckeln,
  `.gitignore`. Pydantic för ett fast rapportformat. Ingen DevOps ännu.
- **Stage 1 — Containerisera:** `Dockerfile`, images vs containrar, lager,
  build-cache, portar, varför hemligheter inte ska bakas in i imagen.
- **Stage 2 — CI:** GitHub Actions, bygg/publicera automatiskt vid push,
  image-taggar (`:latest` + `:<sha>`), registry-auth mot ghcr.
- **Stage 3 — Kubernetes lokalt:** minikube (flera noder), Deployment, Service,
  Ingress, ConfigMap, Secret, `kubectl apply`, läsa loggar.
- **Stage 4 — Dela upp appen:** .NET-API + Python-worker + Redis-kö.
  Fler-tjänst-arkitektur, tjänst-till-tjänst via cluster-DNS, två runtimes i ett
  kluster, skala en tjänst oberoende (`kubectl scale`).
- **Stage 5 — React-frontend:** React + TypeScript, anropa API från en SPA, CORS
  och varför det finns, bygga/servera statiska filer med nginx, två hosts bakom
  en ingress. **Uppföljning:** runtime-konfig så en image funkar i flera miljöer.
- **Stage 6 — DevOps-polish (pågår, en sak i taget):** **Helm** — paketera
  manifesten till ett chart. Chart/values/release, mallhål (`{{ .Values… }}`),
  och `install`/`upgrade`/`rollback`/`uninstall` som *en* enhet. Varför det är
  värt besväret (och när det *inte* är det): se [avsnitt 10](#10-helm-paketera-manifesten-och-varför).
- **Stage 6 — Observability:** probes (liveness/readiness), metrics (pull, counter vs
  gauge, egen HTTP-server i workern), Prometheus (scrape + `up`) och Grafana
  (provisionerad datakälla, `access: proxy`). Self-hosted motsvarighet till Azure
  Managed Prometheus/Grafana. Detaljer: se [avsnitt 11](#11-observability-mäta-klustret-prometheus--grafana).
- **Stage 6 — Data, hemligheter och GitOps:** poddar är utbytbara men data är det inte (PVC,
  TTL), hemligheter kan ligga krypterade i git (Sealed Secrets), och git är facit för
  klustret (Argo CD, en SHA-tagg per image). Felsökning: ändra *en* sak i taget och jämför.
  Så hittades nätverksfelet i Argo.

---

## 14. Begrepp och kommandon (fusklapp)

Kommandon som rör **infra** (podman, kubectl, minikube) kör du själv i din egen
terminal — det är så du lär dig.

**Kluster / status:**
```bash
minikube start                     # starta/återuppta klustret
kubectl get nodes                  # noderna (ska vara Ready)
kubectl get pods                   # alla poddar och status
kubectl get pods -w                # följ poddarna live
kubectl describe pod <namn>        # detaljer (bra vid ImagePullBackOff mm.)
kubectl logs -f deploy/presentation-worker   # följ workerns loggar
```

**Överblick: vilket verktyg till vad?**

| Fråga | Verktyg |
|---|---|
| Stämmer klustret med git? Vad är trasigt? | Argo CD |
| CPU och RAM just nu? | `kubectl top` eller `minikube dashboard` |
| Hur har det sett ut över tid? | Grafana (kräver att Prometheus/Grafana är igång) |

```bash
kubectl top nodes                              # kräver tillägget metrics-server
kubectl top pods -A --sort-by=memory           # 1m = en tusendels kärna, Mi ≈ MB
minikube dashboard                             # välj "All namespaces" för hela klustret
kubectl port-forward svc/argocd-server -n argocd 8443:443   # Argo: https://localhost:8443
```

**Deploya / uppdatera (via git, Argo CD gör resten):**
```bash
git pull                           # CI kan ha committat en ny tagg
git push                           # ändring i chart/ eller kod → Argo rullar ut
git revert <commit>                # backa, och pusha sedan
kubectl rollout restart deployment/presentation-worker   # bara när en Secret/ConfigMap ändrats
```
Kör inte `helm upgrade` eller `kubectl scale` på appen: Argo återställer till det som står i git.

**Titta inuti:**
```bash
kubectl exec -it deploy/redis -- redis-cli         # Redis-prompt
kubectl exec deploy/presentation-ui -- cat /usr/share/nginx/html/config.js
kubectl get configmap presentation-config -o yaml  # se konfig-värdena
```

**Bygga image lokalt (väg A):**
```bash
podman build -t ghcr.io/codingcalm/presentation-ui:latest ./ui
podman save ghcr.io/codingcalm/presentation-ui:latest -o /tmp/ui.tar
minikube image load /tmp/ui.tar
```

**Ordlista:** *pod* = minsta körenhet (en/flera containrar). *image* = färdig,
oföränderlig paketering av en tjänst. *registry* = lager för images (ghcr).
*ingress* = regler för inkommande trafik på host-nivå. *ClusterIP* = Service
nåbar bara inne i klustret. *FIFO* = först in, först ut (kön). *SPA* = single
page application. *CORS* = browserns regel för korsande origins.

---

## 15. Kända begränsningar och nästa steg

**Begränsningar just nu (medvetna, för enkelhetens skull):**
- **Redis-disken har ingen backup.** Raderas PVC:n eller klustret försvinner allt.
- **Rapporter försvinner efter 7 dagar** (TTL). Vill man spara dem längre behövs en databas.
- **Hemligheten syns i klartext** inne i podden (vanlig k8s-Secret).
- **UI-imagen byggs per push** men konfigureras per miljö (det löste
  runtime-konfigen).

**Kandidater till Stage 6 (en sak i taget, när du vill):**
- ~~**Beständig Redis (PVC)** — så kö/rapporter överlever att podden byts ut.~~ ✅ **Klart** — se [avsnitt 5](#5-redis-kön-och-datamodellen).
- ~~**Hemligheter på riktigt** — Sealed Secrets.~~ ✅ **Klart** — se [avsnitt 12](#12-hemligheter-och-konfiguration).
- ~~**Helm** — paketera YAML:en till ett återanvändbart chart.~~ ✅ **Klart** — se [avsnitt 10](#10-helm-paketera-manifesten-och-varför).
- ~~**Observability** — probes, metrics, Prometheus, Grafana.~~ ✅ **Klart** — se [avsnitt 11](#11-observability-mäta-klustret-prometheus--grafana). Kvar: beständighet (PVC) för Prometheus/Grafana + dashboards-som-kod.
- ~~**GitOps (Argo CD)**~~ ✅ **Klart** — klustret synkar sig självt från repot. Installerat
  (v3.6.7, namespace `argocd`) och kopplat till `chart/` via `argocd/application.yaml`,
  synkat för hand (`Synced`, `Healthy`). Automatisk synk är på.

  **Git är facit.** `helm upgrade`/`kubectl scale` används inte längre för appen: ändra i git
  och pusha. Testat live: (1) `kubectl scale` till 3 UI-poddar återställdes till 1 på ~1 s
  (`selfHeal`), (2) `replicas.ui: 2` i `chart/values.yaml` + `git push` gav en andra podd.
  Argo frågar GitHub med några minuters mellanrum; **Refresh** på webbsidan frågar direkt.

  **Ny kod** rullas ut genom att CI skriver in en ny tagg per image i git, se
  [avsnitt 9](#9-devops-kedjan-från-kod-till-körande-pod).

  **Fälla: Argo hängde sig på `lookup argocd-redis: i/o timeout`.** Argo installerar
  NetworkPolicies (brandväggsregler mellan poddar). `kindnet`, som sköter klustrets nätverk,
  märker varje godkänd anslutning så att *svaren* släpps igenom. Men minikubes Linuxkärna
  (även i senaste v1.39.0) är byggd utan `CONFIG_NETFILTER_NETLINK_GLUE_CT`, som behövs för
  att sätta märkningen. Svaren ser då ut som nya inkommande anslutningar och kastas. Det
  drabbar **varje podd med en NetworkPolicy** i klustret, inte bara Argos.
  Lösning: en extra regel, `allow-all-ingress` (`argocd/network-policy.yaml`). Regler adderas, så den öppnar
  utan att Argos egna behöver tas bort. Priset: Argos poddar saknar brandvägg inne i
  klustret, vilket är okej i ett labb.

  **Så hittades det:** samma testpodd med och utan Argos etikett
  (`kubectl run ... --labels=...`). Bara den med etikett fick timeout, alltså var det regeln.

**Nästa gång:**
1. Ändra något litet i `api/` och pusha: testar att CI skriver in taggen och Argo rullar ut.
2. Få en färdig rapport från Gemini med den nya hemligheten (senaste försöket gav 503).
3. PVC + dashboards-som-kod för Prometheus/Grafana. De kör inte just nu
   (`kubectl apply -f k8s/monitoring/`).
4. Parkerat: låt workern försöka igen vid tillfälliga Gemini-fel som 503.

Parkerade produktidéer (inte MVP) finns i [`phase-2-ideas.md`](phase-2-ideas.md).

---

*Det här dokumentet beskriver läget den 23 december 2026, när GitOps med
Argo CD är på plats i Stage 6. Håll det uppdaterat när vi lär oss eller bygger något nytt —
samma princip som för `CLAUDE.md` och `mvp-plan.md` (se regel 9 i `CLAUDE.md`).*
