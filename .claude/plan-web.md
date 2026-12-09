# KLE-Find Web — Vue-app med MCP-klient i back-end

## Kontekst

API og MCP-server er færdige (se `plan.md`). Ovenpå er bygget en webapplikation:

- **Vue.js**, kun **én side**, som dækker API'ets funktioner.
- API'et kaldes sjældent direkte. I stedet kalder en **MCP-klient** i back-end MCP-serveren (`/mcp/`).
- Alt ligger i **samme repo** og starter med **én kommando**: `docker compose up --build`.

Status pr. 2026-12-09 er angivet i tabellen nederst.

---

## Trufne beslutninger

| Valg | Beslutning |
|---|---|
| Placering af MCP-klienten | **Back-end.** API-nøgle, CPR-tjek (`ApprovedText`) og positivliste over værktøjer skal ligge server-side |
| Rolle for MCP-klienten | Formularer kalder værktøjer direkte. **Chatten** er en agent, hvor LLM'en vælger værktøjer |
| Chat-placering | **Ingen fane.** En chatboks i nederste højre hjørne. Den vises først, når et forslag er kommet, og den har sagen og forslagene som indhold |
| Servering af Vue | **Egen `web`-container**: Node bygger, nginx serverer og sender `/api/` og `/health` videre til `api` |
| Skrifttype og logo | Oswald hentes fra Google Fonts. Logoet ligger i `web/public/logo.svg` |
| Direkte REST | Dokumentupload (`/suggestions/document`) og KLE-opdatering/status (`/admin/*`). Alt andet går via MCP |
| Tilstand i chatten | **Ingen.** Browseren sender sagen, forslagene og samtalen med hver besked. Der gemmes intet |

---

## Hvorfor MCP-klienten ligger i back-end

1. **API-nøglen** må aldrig ligge i browseren.
2. **CPR-garantien:** Al tekst til LLM'en går gennem `cpr.approve_text()`. Det gælder både forslag og chat, også historikken som browseren sender tilbage.
3. **Adgangskontrol:** `update_kle_data` har intet login. Positivlisten i `mcp_client.py` sikrer, at hverken LLM eller browser kan starte en KLE-indlæsning via MCP.
4. **Netværk:** OpenAI kan være spærret fra kommunens net. `OPENAI_BASE_URL` og fallback findes kun i back-end.
5. **Ingen nye Python-afhængigheder.** `fastmcp.Client` og `openai` var allerede installeret.

---

## Arkitektur

```
Browser (Vue, én side)
   │  same-origin
   ▼
web  (nginx :80, host :8080)  ── statiske filer fra Vite-build
   │  /api/*, /health  →  proxy (DNS slås op igen efter genstart af api)
   ▼
api  (FastAPI :8000)
   ├─ POST /api/v1/tools/{name}      → mcp_client → /mcp/ (FastMCP)   [formularer]
   ├─ GET  /api/v1/tools             → mcp_client (allowliste)
   ├─ POST /api/v1/chat              → chat-service → LLM (OpenAI, function calling)
   │                                       └─ tool calls → mcp_client → /mcp/
   ├─ POST /api/v1/suggestions/text  (REST, bruges ikke af UI'et)
   ├─ POST /api/v1/suggestions/document  → forslag + case_text (den godkendte tekst)
   ├─ POST /api/v1/admin/update-kle, GET /api/v1/admin/status
   └─ GET  /health
   ▼
db  (PostgreSQL)
```

### Dækning af endpoints i UI'et

| Funktion | Sted i UI'et | Vej |
|---|---|---|
| Søg | Fane "Søg" | MCP `search_kle` |
| Forslag fra tekst | Fane "Forslag" → Tekst | MCP `suggest_kle` |
| Forslag fra dokument | Fane "Forslag" → Dokument | REST `POST /suggestions/document` |
| Gennemse | Fane "Gennemse" | MCP `list_main_groups`, `get_main_group`, `get_group` |
| Facetter | Fane "Facetter" | MCP `list_facet_categories`, `get_facet` |
| Emne/gruppe/hovedgruppe/facet | Detaljepanel (højre) | MCP `get_topic`, `get_group`, `get_main_group`, `get_facet` |
| Chat om forslagene | Chatboks, nederst højre | REST `POST /api/v1/chat` (agent med MCP-værktøjer) |
| KLE-opdatering | Statuslinje, knap "Opdater KLE" og "Tving" | REST `POST /admin/update-kle` |
| Status | Statuslinje | REST `GET /admin/status` og `/health` |

---

## Chatten (ændret i forhold til første plan)

- **Ingen fane.** Chatten er en boks i nederste højre hjørne.
- **Vises først efter forslag.** Når et forslag fra tekst eller dokument kommer tilbage, åbnes boksen med sagen og forslagene som første indhold. Et nyt forslag nulstiller samtalen.
- **Indhold:** Sagens tekst (den indtastede tekst, eller ved dokument den godkendte tekst fra `case_text`), filnavnet og de viste forslag. Derefter brugerens spørgsmål og svar.
- **Hvad chatten kan:** Svare på spørgsmål om forslagene, eller finde et bedre nummer. Den kalder KLE-værktøjerne via MCP og må kun nævne numre, som værktøjerne har returneret. Værktøjskald vises som "Søgte i KLE: …", og numre vises som klikbare chips.
- **Hvad chatten ikke kan:** Opdatere KLE-data. `update_kle_data` er ikke på listen.
- **CPR:** Sagsteksten, forslagene og hele historikken kører gennem `approve_text()` ved hvert kald. Et CPR-nummer giver 422 uden at LLM'en kaldes.
- **Fejl:** Hvis LLM'en ikke kan nås, svarer chatten med 503 `llm_unavailable`. Forslagene virker stadig.
- **Grænser:** Højst 30 beskeder og højst 6 værktøjsrunder pr. svar (`CHAT_MAX_TOOL_ROUNDS`).

---

## Back-end: filer

| Fil | Indhold |
|---|---|
| `app/core/config.py` | `mcp_server_url`, `chat_max_tool_rounds` |
| `app/services/mcp_client.py` | MCP-klient over HTTP. Positivliste. Serverens fejl bliver til `ToolFailedError` (422, `tool_error`) med den danske besked. Transportfejl bliver til `ToolCallError` (502) |
| `app/routes/tools.py`, `app/schemas/tools.py` | `GET /api/v1/tools`, `POST /api/v1/tools/{name}` |
| `app/services/chat.py` | Agent-løkken, CPR-tjek af al tekst, værktøjskald, samling af KLE-numre, `get_chat_provider()` |
| `app/routes/chat.py`, `app/schemas/chat.py` | `POST /api/v1/chat`. `ChatIn` kræver, at sidste besked er fra brugeren |
| `app/services/llm/base.py` | `ChatProvider`-protokol, `ChatMessage`, `ToolCall`, `ToolSpec`, `ChatTurn`. Bruger- og systemindhold er `ApprovedText` |
| `app/services/llm/openai_chat.py` | OpenAI-provider med function calling |
| `app/services/llm/stub.py` | `StubChatProvider` til tests (scriptede svar) |
| `app/routes/suggestions.py` | Dokumentforslag returnerer også `case_text` |
| `app/services/kle_lookup.py` | `list_main_groups`, med REST `GET /api/v1/main-groups` og MCP-værktøjet `list_main_groups` |
| `app/core/exceptions.py` | `LlmUnavailableError` (503) |

**Tests:** 87 grønne i Docker. Dækker bl.a. værktøjsallowlisten, fejlbeskeder uden FastMCP-præfiks, CPR i sag og historik, fejlet værktøjskald sendt tilbage til LLM, chat uden LLM og LLM-fejl som 503.

---

## Front-end: `web/`

Vite + Vue 3 + TypeScript. Ingen router (én side), intet UI-bibliotek. Design fra `udvalgsystem.html` (mørkeblå header, lyseblå navbar, list-groups).

```
web/
  Dockerfile  nginx.conf  package.json  package-lock.json  vite.config.ts  tsconfig.json  index.html
  public/logo.svg
  src/
    main.ts  App.vue  style.css  types.ts
    api/http.ts        fetch-wrapper, ApiError(code, message, status)
    api/tools.ts       callTool(name, args) mod /api/v1/tools/{name}
    api/documents.ts   upload mod /api/v1/suggestions/document
    api/chat.ts        sendChat(context, messages)
    api/admin.ts       status og opdatering
    components/
      StatusBar.vue      status, KLE-udgave, Opdater og Tving
      SearchPanel.vue    fanen Søg
      SuggestPanel.vue   fanen Forslag: tekst og dokument, antal, resultater
      BrowsePanel.vue    fanen Gennemse: hovedgruppe → gruppe → emne
      FacetPanel.vue     fanen Facetter
      KleDetail.vue      detaljepanel for emne, gruppe, hovedgruppe og facet
      ChatBox.vue        chatboks nederst højre, vises efter forslag
```

**Faner:** Søg · Forslag · Gennemse · Facetter. Chat er fjernet som fane.

---

## docker-compose

- `db`: PostgreSQL 18, healthcheck.
- `api`: migrationer, KLE-seed (fejl stopper ikke), derefter uvicorn. Healthcheck på `/health`. Har `MCP_SERVER_URL=http://localhost:8000/mcp/`.
- `web`: bygges fra `./web`, starter efter `api` er healthy, udgiver `:8080`.

Én kommando: `docker compose up --build` → http://localhost:8080. API'et og `/mcp/` er stadig på `:8000`.

---

## Afvigelser fra den oprindelige plan

| Plan | Hvad der blev bygget | Hvorfor |
|---|---|---|
| Chat som fane | Chatboks nederst højre, vises efter forslag | Ønske fra brugeren |
| Gennemse via `get_main_group` | Også `list_main_groups` (REST + MCP) | Der fandtes ingen måde at liste hovedgrupper på |
| Forslag fra tekst via REST, hvis CPR-positioner skal vises | Via MCP. Teksten "1 mulige CPR-numre" vises, men ikke positionerne | Hold MCP som eneste vej for tekst. Positioner kan kun vises via REST |
| Nginx med fast `proxy_pass` | Variabel og Docker-DNS (`resolver 127.0.0.11`) | Nginx holdt en gammel IP, når API'et genstartede |
| MCP-fejl som 502 | `tool_error` 422 med serverens besked | Brugeren skal se "Teksten indeholder … CPR-numre" og "findes ikke" |
| Dokumentforslag som `SuggestionsOut` | `DocumentSuggestionsOut` med `case_text` | Chatten skal vise sagens indhold |

---

## Status

| Trin | Indhold | Status |
|---|---|---|
| 1 | MCP-klient og tools-endpoint | Færdig |
| 2 | Chat-agent (back-end) | Færdig, stub-testet |
| 3 | Vue-skelet, web-container, compose | Færdig |
| 4 | Søg, Gennemse, Facetter, detaljepanel | Færdig, typetjekket og bygget. Ikke klikket igennem i browser |
| 5 | Forslag, tekst og dokument | Færdig, testet live via proxy. Ikke klikket igennem i browser |
| 6 | Chatboks med sag og forslag | Færdig, backend testet. Frontend typetjekket. Ikke klikket igennem i browser |
| 7 | Fejlvisning, tomme tilstande, afslutning | Færdig. Vue-build og backend-tests i Docker er grønne. Ikke klikket igennem i browser |

**Commit:** `cfaf90f` dækker trin 1–5 og de dele af trin 6, der var klar dengang. Chat-arbejdet er ikke committet endnu.

---

## LLM-log

Siden `/log` (link "LLM-log" i statuslinjen) viser hvert LLM-kald: tidspunkt, type (`rerank` eller `chat`), model, varighed, tokens ind/ud/i alt og status, plus en sum for de seneste 7 dage.

- **Lager:** tabel `llm_call_log` (migration `e7153ab418ff`). Rækker ældre end `LLM_LOG_RETENTION_DAYS` (30) slettes ved skrivning.
- **Kun metadata.** Ingen sagstekst, prompt eller svar. `detail` er tal eller værktøjsnavne. Verificeret med en markørtekst: den findes ingen steder i tabellen.
- **Fejl i loggen** sluges, så et LLM-kald aldrig fejler på grund af loggen.
- **API:** `GET /api/v1/admin/llm-log?limit=` og `GET /api/v1/admin/llm-log/summary?days=`. Ingen login, som på de øvrige admin-ruter.
- **Ikke med:** pris, endpoint-kilde (fx hvilken knap der udløste kaldet) og filtre.

## Sådan startes det

```
docker compose up --build        # db, api og web. Første start henter KLE-data (kan tage et par minutter)
```

- Siden: http://localhost:8080
- API og MCP: http://localhost:8000 (`/docs`, `/mcp/`)
- Tests: `docker compose run --rm -e TEST_DATABASE_URL=... api pytest -q` (testdatabasen `kle_test`)
- Ændrer du `.env`, skal containeren genskabes: `docker compose up -d --force-recreate api`. En almindelig `restart` læser ikke de nye værdier.

**Fejlvisning:** Domænefejl og MCP-fejl viser serverens danske besked. Nginx-fejl (413, 502–504) og uventede fejl får en forståelig besked. Tomme lister har en tekst.

---

## Risici og åbne punkter

- **OpenAI:** Netværket kan være spærret. `.env` indeholder en OpenAI-nøgle, og API'et forsøger derfor at kalde OpenAI. Det gav 404 under test, og så bruges ordrangering for forslag, og chatten svarer med 503. Når IT åbner netværket, eller modellen er rigtig, skal det tjekkes igen.
- **Intet login.** Opdater KLE og Tving er synlige for alle, ligesom admin-routes i dag. Det bør afklares før drift.
- **Databehandleraftale.** Sagstekst og chat sendes til OpenAI, ligesom forslagene. Samme forudsætning gælder.
- **Siden er ikke klikket igennem i browser.** Det skal gøres, før den tages i brug.
- **Omkostning og tid.** Et chatsvar kan give op til 6 LLM-kald. Nginx' timeout er 120 s.
