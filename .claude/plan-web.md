# KLE-Find Web — Vue-app med MCP-klient i back-end

## Kontekst

API og MCP-server er færdige (se `plan.md`). Nu skal der en webapplikation ovenpå:

- **Vue.js**, kun **én side**, som dækker alle API'ets funktioner.
- API'et kaldes sjældent direkte. I stedet kalder en **MCP-klient** back-endens MCP-server (`/mcp/`).
- Alt ligger i **samme repo** og starter med **én kommando** (`docker compose up --build`).

### Trufne beslutninger

| Valg | Beslutning |
|---|---|
| Rolle for MCP-klienten | **Chat-agent**: en LLM vælger selv hvilke MCP-værktøjer der skal kaldes. Formularerne kalder værktøjerne direkte uden LLM |
| Placering af MCP-klienten | **Back-end** (se begrundelse nedenfor) |
| Servering af Vue | **Egen `web`-container**: Node bygger, nginx serverer og sender `/api/` videre til `api` |
| Direkte REST | Kun **dokumentupload**, **KLE-opdatering** og **status/health**. MCP-serveren ændres ikke |

---

## Hvor skal MCP-klienten ligge? Back-end.

En MCP-klient *kan* køre i browseren (TypeScript-SDK'et har en streamable-HTTP-transport), men her er back-end klart bedst:

1. **API-nøglen.** Chat-agenten skal bruge OpenAI. Nøglen må aldrig ligge i browseren.
2. **CPR-garantien.** Back-endens `ApprovedText` sikrer, at tekst kun når LLM'en efter `cpr.approve_text()`. Ligger agenten i browseren, går chatbeskeder uden om den garanti. I back-end bruger agenten den samme mekanisme.
3. **Adgang til værktøjer.** `update_kle_data` har intet login. En back-end-klient bruger en positivliste, så hverken LLM'en eller browseren kan starte en indlæsning via MCP.
4. **Netværk.** OpenAI er spærret fra kommunens net, indtil IT giver en undtagelse. `OPENAI_BASE_URL` og fallback-logikken findes kun i back-end.
5. **Ingen nye Python-afhængigheder.** `fastmcp.Client` og `openai` er allerede installeret. Browseren slipper for MCP-SDK, sessions-header (`Mcp-Session-Id`) og CORS.

MCP-klienten forbinder over HTTP til `MCP_SERVER_URL` (standard `http://localhost:8000/mcp/`, med skråstreg, ellers 307). Den taler altså rigtig MCP, også selvom serveren kører i samme proces, og URL'en kan senere pege på en anden MCP-server. I tests bruges FastMCP's in-process-transport (`Client(mcp_server.mcp)`).

---

## Arkitektur

```
Browser (Vue, én side)
   │  same-origin, ingen CORS
   ▼
web  (nginx :8080)  ── statiske filer fra Vite-build
   │  /api/*, /health  →  proxy
   ▼
api  (FastAPI :8000)
   ├─ POST /api/v1/chat ──────► services/chat.py ──► LLM (OpenAI)
   │                                 │ tool calls
   ├─ POST /api/v1/tools/{name} ─► services/mcp_client.py ──HTTP──► /mcp/ (FastMCP)
   │                                                                   │
   ├─ POST /api/v1/suggestions/document   (direkte REST)               ▼
   ├─ POST /api/v1/admin/update-kle       (direkte REST)          services/* (som i dag)
   └─ GET  /api/v1/admin/status, /health  (direkte REST)
   ▼
db  (PostgreSQL)
```

### Dækning af alle endpoints

| Funktion | Sted på siden | Vej |
|---|---|---|
| Leksikalsk søgning | Søg | MCP `search_kle` via `/api/v1/tools` |
| Forslag fra tekst | Forslag → tekst | MCP `suggest_kle` via `/api/v1/tools` |
| Forslag fra dokument | Forslag → upload | REST `POST /suggestions/document` (MCP har intet filværktøj) |
| Emne, gruppe, hovedgruppe, facet | Detaljepanel og Gennemse | MCP `get_topic` / `get_group` / `get_main_group` / `get_facet` |
| Facetkategorier | Facetter | MCP `list_facet_categories` |
| Chat | Chat | Ny `POST /api/v1/chat` → agent → MCP-værktøjer |
| KLE-opdatering | Statuslinje (knap) | REST `POST /admin/update-kle?force=` (kører i baggrunden; MCP-versionen blokerer) |
| Status | Statuslinje (poll hvert 3. sekund, mens den kører) | REST `GET /admin/status` |
| Health og info | Statuslinje (online-markør) og sidefod (version, model) | REST `/health` og `/` (nginx: `/api/info` → `/`) |

---

## Back-end: nye dele

Følger konventionerne: tynde routes, logik i `services/`, async overalt, type hints, engelske navne.

| Fil | Indhold |
|---|---|
| `app/core/config.py` | `mcp_server_url: str = "http://localhost:8000/mcp/"`, `chat_max_tool_rounds: int = 6`, `chat_max_messages: int = 30` |
| `app/schemas/chat.py` | `ChatMessageIn(role: Literal["user","assistant"], content)`, `ChatIn(messages)`, `ToolCallOut(name, arguments, ok)`, `ChatOut(reply, tool_calls, kle_numbers)` |
| `app/schemas/tools.py` | `ToolCallIn(arguments: dict)`, `ToolOut(name, description, input_schema)` |
| `app/services/mcp_client.py` | Wrapper om `fastmcp.Client`. `list_tools()`, `call_tool(name, arguments)`. Positivliste: alle værktøjer **undtagen** `update_kle_data`. Pakker `{"result": …}` ud som i `test_mcp.py`. Laver MCP-fejl om til `ToolCallError(KleFindError)`, så den eksisterende exception handler giver samme JSON-fejlformat |
| `app/services/llm/base.py` | Ny protokol `ChatProvider.complete(messages, tools) -> ChatTurn`. Brugerbeskeder er `ApprovedText` |
| `app/services/llm/openai_chat.py` | OpenAI-implementering med function calling. MCP-værktøjernes `inputSchema` bliver til OpenAI-funktionsdefinitioner |
| `app/services/llm/stub.py` | Stub-chatprovider til tests (kalder fx `search_kle` én gang og svarer derefter) |
| `app/services/chat.py` | Agent-løkken: CPR-tjek af hver brugerbesked → LLM → værktøjskald via `mcp_client` → resultat tilbage til LLM, højst `chat_max_tool_rounds` runder. Systemprompten er på dansk og beder modellen om kun at nævne KLE-numre, som værktøjerne har returneret. Samler alle KLE-numre fra værktøjsresultaterne i `kle_numbers`, så UI'et kan vise dem som klikbare |
| `app/routes/chat.py` | `POST /api/v1/chat` |
| `app/routes/tools.py` | `GET /api/v1/tools`, `POST /api/v1/tools/{name}` |
| `app/main.py` | `include_router` for de to nye routere |

**Tilstandsløs chat:** Browseren sender hele samtalen med hver gang. Back-end gemmer intet, og der skal ingen tabeller eller migrationer til. Hver brugerbesked CPR-tjekkes ved hvert kald (det er billigt).

**Uden LLM** (ingen nøgle, `LLM_ENABLED=false` eller spærret net) svarer `/chat` med `503` og koden `llm_unavailable`. UI'et viser en besked i chatpanelet. Alt andet på siden virker stadig.

---

## Front-end: `web/`

Vite + Vue 3 (Composition API) + TypeScript. Ingen router (én side), ingen Pinia (delt tilstand via composables), intet UI-bibliotek (egen CSS). Brugerfladen er på dansk, koden på engelsk.

```
web/
  Dockerfile          # node:22-alpine build → nginx:alpine
  nginx.conf          # SPA-fallback, proxy /api/ og /health til api:8000,
                      # client_max_body_size 11m, proxy_read_timeout 120s (chat)
  package.json  package-lock.json  vite.config.ts  tsconfig.json  index.html
  src/
    main.ts  App.vue  style.css
    api/http.ts         # fetch-wrapper; fejl → ApiError(code, message, positions?)
    api/tools.ts        # callTool<T>(name, args) mod /api/v1/tools/{name}
    api/chat.ts  api/admin.ts  api/documents.ts
    types.ts            # TS-typer der spejler app/schemas (topic, group, suggestion, …)
    composables/useSelectedKle.ts   # valgt nummer → detaljepanel
    composables/useKleStatus.ts     # status-poll + health
    components/
      StatusBar.vue      # KLE-udgave, "indlæser…", Opdater-knap (+ tving), online-markør
      ChatPanel.vue      # samtale, værktøjskald vist som "Søgte efter …", KLE-numre som chips
      SuggestPanel.vue   # fanerne Tekst og Dokument; antal; viser llm/leksikalsk kilde
      SearchPanel.vue    # søgefelt + limit
      BrowsePanel.vue    # hovedgruppe → gruppe → emne
      FacetPanel.vue     # kategorier og facetter
      KleDetail.vue      # titel, vejledning, bevaring, slettefrist, retskilder (links)
      KleNumber.vue      # klikbar chip; niveau ud fra formatet: 02 / 02.02 / 02.02.00 / A00
```

**Layout:** statuslinje øverst. Venstre kolonne: faner (Chat · Forslag · Søg · Gennemse · Facetter). Højre kolonne: detaljepanelet. Alle KLE-numre på hele siden er `KleNumber`-chips, der åbner detaljepanelet.

**Udvikling med hot reload:** `npm run dev` i `web/` med Vite-proxy `/api` → `http://localhost:8000`, mens `db` og `api` kører i compose.

---

## docker-compose

```yaml
  api:
    # som i dag, plus:
    environment:
      MCP_SERVER_URL: http://localhost:8000/mcp/
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 5s
      retries: 30
      start_period: 20s

  web:
    build: ./web
    depends_on:
      api:
        condition: service_healthy
    ports:
      - "8080:80"
```

Én kommando: `docker compose up --build` → `http://localhost:8080`. API'et og `/mcp/` er stadig tilgængelige på `:8000` for Claude og andre klienter.

`.gitignore`: tilføj `web/node_modules/` (`dist/` er der allerede). Tilføj `web/.dockerignore` med `node_modules` og `dist`.

---

## Nye afhængigheder (kræver accept)

**Python:** ingen.

**Node (kun i `web/`):**

| Pakke | Formål |
|---|---|
| `vue` | Framework |
| `vite`, `@vitejs/plugin-vue` | Build og dev-server |
| `typescript`, `vue-tsc` | Typer og typetjek i build |
| `vitest`, `@vue/test-utils` *(valgfri)* | Komponenttests |

Bevidst fravalgt: markdown-rendering i chatten (kræver `markdown-it` og `DOMPurify`). Svar vises som ren tekst med `white-space: pre-wrap`, og KLE-numre vises som chips ud fra `kle_numbers`.

---

## Implementeringsrækkefølge

Hvert trin kan køres og verificeres for sig.

1. **MCP-klient + tools-route.** `config`, `mcp_client.py`, `schemas/tools.py`, `routes/tools.py`, `test_tools.py`. *Verificeres:* `POST /api/v1/tools/get_topic {"arguments":{"number":"02.02.00"}}` giver samme data som `GET /api/v1/topics/02.02.00`. `update_kle_data` afvises med 403.
2. **Chat-agent.** `ChatProvider`, OpenAI-chatprovider, stub, `services/chat.py`, `routes/chat.py`, `test_chat.py` (stub + in-process MCP). *Verificeres:* tests grønne. En besked med et opdigtet CPR-nummer afvises uden at LLM'en kaldes. Uden nøgle → 503 `llm_unavailable`.
3. **Vue-skelet + web-container.** `web/` med Vite, `App.vue`, statuslinje (status, health, opdatering), nginx, compose og healthcheck. *Verificeres:* `docker compose up --build` → `:8080` viser KLE-udgave, og Opdater-knappen starter en indlæsning, der kan følges.
4. **Søg, Gennemse, Facetter, Detaljepanel.** *Verificeres:* "byggetilladelse" giver hits; klik på et hit viser emnet med retskilder; hovedgruppe → gruppe → emne kan navigeres.
5. **Forslag.** Tekst via MCP, dokument via REST. *Verificeres:* .docx, .pdf og .txt giver forslag; .doc giver 415-beskeden; for stor fil giver 413-beskeden.
6. **Chat-panel.** *Verificeres:* "Borger søger om carport tæt på skel" → agenten kalder `suggest_kle` og eventuelt `get_topic`, og svaret viser klikbare KLE-numre.
7. **Finish.** Fejlvisning, tomme tilstande, `vue-tsc` i Docker-buildet, opdateret README-afsnit i `plan.md`.

---

## Risici og åbne punkter

- **OpenAI er spærret**, indtil IT åbner. Chatten virker ikke før da, men resten af siden gør. Stub-provideren gør det muligt at udvikle og teste chatten alligevel.
- **CPR-positioner går tabt over MCP.** En MCP-fejl indeholder kun beskeden, ikke `finding_count` og `positions`. Formularen "Forslag fra tekst" viser derfor kun beskeden og ikke, hvor i teksten numrene står. Skal positionerne markeres, bør den formular bruge REST `POST /suggestions/text`.
- **Intet login.** Opdater-knappen er synlig for alle, ligesom admin-routes i dag. Det bør afklares før drift, evt. med et simpelt admin-token.
- **Databehandleraftale.** Chatten sender sagstekst til OpenAI, ligesom forslagene gør. Samme forudsætning gælder.
- **Omkostning og tid.** Et chatsvar giver 2–4 LLM-kald. Det holdes nede af `chat_max_tool_rounds` og nginx' timeout på 120 s.
