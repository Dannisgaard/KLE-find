# KLE-Find — API og MCP-server til KLE-opmærkning

## Kontekst

Sagsbehandlere i Odense Kommune skal opmærke sager med KLE-numre fra den kommunale emneplan. At finde det rigtige nummer blandt 2.401 emner og 69 handlingsfacetter er tidskrævende og kræver rutine, og resultatet bliver let inkonsistent fra person til person.

KLE udgives som et åbent, uautentificeret REST-API på `api.kle-online.dk`. Hele emneplanen kan hentes i ét kald, så alle opslag kan ske lokalt uden netkald pr. forespørgsel.

**Formålet** er en tjeneste der tager et stykke tekst — indsat direkte eller udtrukket af et uploadet dokument — og foreslår de mest sandsynlige KLE-numre med begrundelse. Den eksponeres både som et REST-API til integration og som en MCP-server, så Claude og andre assistenter kan slå op i KLE undervejs i en samtale.

Projektmappen `C:\Projects\KLE-find` er tom bortset fra `.claude/claude.md`. Alt bygges fra bunden.

---

## Verificeret viden om datakilden

Testet direkte mod API'et 2026-12-02:

| Forhold | Fakta |
|---|---|
| `GET /resources/kle/emneplan` | 7,2 MB XML, hentet på 11 s |
| `GET /resources/kle/handlingsfacetter` | 770 KB XML |
| Svarformat | **Kun XML.** `Accept: application/json` giver 406 |
| Autentificering | Ingen (kun `/resources/imkontoplan` kræver login) |
| Udgave | `<UdgivelsesDato>2026-11-01</UdgivelsesDato>` i begge filer |

**Struktur i emneplanen** (rod `<KLE-Emneplan>`, ingen XML-namespace):

```
Hovedgruppe (37)  → HovedgruppeNr, HovedgruppeTitel, HovedgruppeVejledning/VejledningTekst,
                    HovedgruppeAdministrativInfo/(OprettetDato, RettetDato),
                    HovedgruppeFilter/FilterTitel, HovedgruppeStikord(130)/(Orden, Tekst), UUID
  Gruppe (500)    → GruppeNr, GruppeTitel, GruppeVejledning(221), GruppeAdministrativInfo,
                    GruppeFilter, GruppeRetskildeReference(229),
                    GruppeStikord(2.321)/(Orden, Tekst), UUID
    Emne (2.401)  → EmneNr, EmneTitel, EmneVejledning(1.704), EmneRetskildeReference(3.383),
                    EmneAdministrativInfo, BevaringJaevnfoerArkivloven,
                    SletningJaevnfoerPersondataloven(1.890), EmneFilter,
                    EmneStikord(15.669)/(Orden, Tekst),
                    EmneOgHandlingsfacetStikord(2.743)/(Orden, Tekst, HandlingsfacetNr), UUID
```

`RetskildeReference` → `RetskildeTitel`, `ParagrafEllerKapitel` (valgfri, 2.532), `RetsinfoAccessionsNr`, `RetsinfoURL` (3.612 i alt). **20.863 stikord** i alt.

**Handlingsfacetter** (rod `<KLE-Handlingsfacetter>`): 7 × `HandlingsfacetKategori` (Nr som "A", Titel, Vejledning, AdministrativInfo, UUID) → 69 × `Handlingsfacet` (Nr som "A00"/"P22", Titel, `BevaringJaevnfoerArkivloven`, Vejledning, AdministrativInfo, Stikord, UUID).

`VejledningTekst` indeholder HTML-fragmenter (`<p>`, `<ul>`, `<li>`) og skal strippes til ren tekst før indeksering.

---

## Trufne beslutninger

| Valg | Beslutning |
|---|---|
| Matchning | Leksikalsk kandidatudvælgelse i PostgreSQL → LLM-omrangering |
| LLM | OpenAI direkte, model `gpt-6-luna` |
| Database | PostgreSQL med dansk fuldtekst + `pg_trgm`, alt via SQLAlchemy-konstruktioner |
| MCP | FastMCP monteret på samme FastAPI-app (streamable-HTTP), ét servicelag |
| Upload | `.docx` (python-docx), `.pdf` (pypdf), `.txt`/`.md` direkte |
| CPR | Afvis forespørgslen som standard |

### Forudsætning der skal løses parallelt

`api.openai.com` resolver til 146.112.61.104 (Cisco Umbrella's blokeringsadresse) og TCP 443 fejler fra kommunens net. **IT skal give en netværksundtagelse**, før omrangeringen kan køre. Indtil da virker alt det leksikalske fuldt ud, og omrangeringen falder tilbage til leksikalsk rækkefølge. Derfor er `OPENAI_BASE_URL` konfigurerbar, så et skifte til Azure OpenAI senere ikke kræver kodeændringer. En databehandleraftale er desuden en forudsætning, før rigtige sagsdokumenter sendes afsted.

---

## Nye afhængigheder

`.claude/claude.md` kræver accept. Ud over stakkens egne (fastapi, fastmcp, sqlalchemy, alembic, pydantic, pytest):

| Pakke | Formål |
|---|---|
| `openai` | LLM-omrangering |
| `python-docx` | `.docx`-udtræk |
| `pypdf` | `.pdf`-udtræk |
| `httpx` | Hentning af XML fra kle-online |
| `asyncpg` | Async PostgreSQL-driver til SQLAlchemy |
| `python-multipart` | Kræves af FastAPI til filupload |
| `pydantic-settings` | `app/core/config.py` |

XML-parsing og HTML-stripning bruger standardbiblioteket (`xml.etree.ElementTree.iterparse`, `html.parser`) — ingen `lxml`/`beautifulsoup4`.

---

## Filtræ

```
C:\Projects\KLE-find\
├── docker-compose.yml          postgres + api, healthcheck, migrations ved opstart
├── Dockerfile
├── pyproject.toml
├── alembic.ini
├── .env.example
├── alembic/versions/           genererede migrations
└── app/
    ├── main.py                 FastAPI-app, montering af MCP på /mcp, lifespan
    ├── mcp_server.py           FastMCP-instans + tool-definitioner (tynde, kalder services)
    ├── core/
    │   ├── config.py           Settings (database, OpenAI, CPR-politik, grænser)
    │   ├── database.py         async engine, sessionmaker, get_session-dependency
    │   └── exceptions.py       domænefejl → HTTP-statuskoder
    ├── models/
    │   ├── kle.py              Hovedgruppe, Gruppe, Emne, Stikord, RetskildeReference, Filter
    │   ├── facet.py            HandlingsfacetKategori, Handlingsfacet
    │   └── soegning.py         Soegedokument (denormaliseret søgetabel), KleVersion
    ├── schemas/
    │   ├── kle.py              EmneUd, GruppeUd, HovedgruppeUd, FacetUd, RetskildeUd
    │   ├── forslag.py          ForslagInd, ForslagUd, Forslag, Begrundelse
    │   └── admin.py            OpdateringStatusUd
    ├── services/
    │   ├── kle_import.py       hent + parse XML, idempotent indlæsning
    │   ├── kle_opslag.py       hent_emne / hent_gruppe / hent_hovedgruppe / hent_facet
    │   ├── soegning.py         leksikalsk kandidatsøgning (tsvector + trigram)
    │   ├── forslag.py          orkestrering: CPR-tjek → kandidater → omrangering
    │   ├── cpr.py              CPR-detektion og -politik  ← sikkerhedskritisk
    │   ├── dokument.py         tekstudtræk fra .docx/.pdf/.txt/.md
    │   └── llm/
    │       ├── base.py         Protocol + GodkendtTekst
    │       ├── openai_provider.py
    │       └── attrap.py       deterministisk provider til test
    ├── routes/
    │   ├── forslag.py          POST /tekst, POST /dokument
    │   ├── kle.py              GET-opslag
    │   └── admin.py            POST /opdater-kle, GET /status
    └── tests/
        ├── conftest.py         testdatabase, attrap-provider, XML-stub
        ├── data/               lille emneplan-stub (~3 emner) + facet-stub
        ├── test_cpr.py
        ├── test_import.py
        ├── test_soegning.py
        ├── test_forslag.py
        ├── test_routes.py
        └── test_mcp.py
```

---

## Datamodel

Normaliserede tabeller afspejler XML'en: `hovedgruppe`, `gruppe`, `emne`, `stikord`, `retskilde_reference`, `kle_filter`, `handlingsfacet_kategori`, `handlingsfacet`. `stikord` har `niveau`-diskriminator, FK til ejeren og nullable `handlingsfacet_nr` (udfyldt for `EmneOgHandlingsfacetStikord`).

**Søgningen går mod én denormaliseret tabel `soegedokument`** — ikke tsvector på hver tabel. Begrundelse: rangering skal ske på tværs af emner, grupper og facetter i én sorteret liste; ét GIN-indeks og én forespørgsel er både hurtigere og langt enklere end en UNION over fire tabeller. Tabellen genopbygges ved hver import og er ren afledt data.

```
soegedokument
  id, niveau ('hovedgruppe'|'gruppe'|'emne'|'facet'), nummer, titel,
  stikord_tekst   (alle stikord sammenføjet)
  vejledning_tekst (HTML strippet til ren tekst)
  tsv  TSVECTOR
```

`tsv` sættes **under importen** med SQLAlchemy-konstruktioner, ikke som genereret kolonne — så undgås rå SQL-udtryk i migrationen:

```python
func.setweight(func.to_tsvector("danish", titel), "A")
  .op("||")(func.setweight(func.to_tsvector("danish", stikord_tekst), "B"))
  .op("||")(func.setweight(func.to_tsvector("danish", vejledning_tekst), "C"))
```

Vægtningen er afgørende: et træf i titlen vejer tungere end i stikord, som vejer tungere end i vejledningsteksten.

**Indekser** via `Index(..., postgresql_using="gin")`: ét på `tsv`, og ét på `titel` og `stikord_tekst` med `postgresql_ops={"titel": "gin_trgm_ops"}` til stavefejlstolerance.

`kle_version` gemmer `udgivelses_dato`, `hentet_tidspunkt`, `antal_emner` og status, så en genindlæsning kan springes over, når udgivelsesdatoen er uændret.

### Om "ingen rå SQL"

`.claude/claude.md` forbyder rå SQL-forespørgsler, og alle forespørgsler bruger derfor `select()`, `func.*` og ORM-konstruktioner. Den **ene** undtagelse er `op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")` i den første Alembic-migration — en extension kan ikke oprettes gennem ORM'en. Det er DDL i en migration, ikke en forespørgsel.

---

## CPR-beskyttelse

Sikkerhedskritisk del. Kravet er, at ingen tekst forlader systemet uden at være tjekket.

**Håndhævelse gennem typesystemet.** `app/services/llm/base.py` definerer:

```python
class GodkendtTekst:
    """Tekst der har bestået CPR-kontrol. Kan kun oprettes af cpr.sikr_tekst()."""
```

LLM-providerens signatur er `async def omrangér(self, tekst: GodkendtTekst, kandidater: list[Kandidat]) -> list[Forslag]`. Dermed er det ikke muligt at nå OpenAI-kaldet med utjekket tekst — hverken fra en route, en MCP-tool eller fremtidig kode. Det er stærkere end at lægge tjekket i routes, hvor MCP-tools let ville omgå det.

**Detektion** (`app/services/cpr.py`):

```python
def find_cpr(tekst: str) -> list[CprFund]          # position + længde, aldrig selve nummeret i __repr__
def sikr_tekst(tekst: str, politik: CprPolitik) -> GodkendtTekst   # rejser CprFundetError ved AFVIS
```

Mønster: `DDMMYY` efterfulgt af valgfri bindestreg eller mellemrum og fire cifre, afgrænset af ordgrænser.

**Modulus 11 må ikke bruges som filter.** Kontrolcifferet blev opgivet for numre udstedt fra 2007, så et gyldigt CPR-nummer kan sagtens fejle modulus 11-tjekket. Bruges det til at frasortere fund, slipper netop de nyeste numre igennem. Kriteriet er derfor format + gyldig dato, hvor dagen også accepteres forhøjet med 60 (erstatningsnumre). Modulus 11 må højst registreres som et ekstra signal i `CprFund`, aldrig bruges til at afvise et fund. Falske positiver er langt at foretrække frem for et lækket CPR-nummer.

**Politik:** `CprPolitik.AFVIS` er standard og konfigureres i `app/core/config.py`. `CprPolitik.MASKER` implementeres samtidig, så drift kan skifte uden kodeændring. Fejlsvaret indeholder **kun antal fund og tegnpositioner** — aldrig numrene selv. Råtekst og fund logges aldrig; `CprFund.__repr__` må ikke kunne lække indholdet.

Samme sted er det naturlige udvidelsespunkt, hvis andre personoplysninger skal fanges senere.

---

## Søgning og rangering

### 1. Kandidatudvælgelse (leksikalsk, i databasen)

Lang dokumenttekst kan ikke bruges direkte som tsquery. `soegning.py` udtrækker først nøgleord: normaliser, fjern danske stopord, behold ord over 3 tegn, tæl frekvens, og brug de ~25 hyppigste. For kort søgetekst (MCP-toolet `soeg_kle`) bruges `func.websearch_to_tsquery` direkte.

Score kombinerer to signaler:

```python
func.ts_rank_cd(Soegedokument.tsv, tsquery)          # fuldtekst, vægtet A/B/C
func.similarity(Soegedokument.titel, soegetekst)      # trigram, fanger stavefejl
```

Samlet score er en vægtet sum; top 40 returneres med `niveau`, `nummer`, `titel` og en kort uddragstekst.

### 2. Omrangering (LLM)

De 40 kandidater og den **CPR-tjekkede** tekst sendes til `gpt-6-luna`, som returnerer struktureret output: de X bedste numre med begrundelse og en sikkerhedsvurdering. Prompten instruerer modellen i kun at vælge blandt de leverede kandidater — den må ikke opfinde numre, og svaret valideres mod kandidatlisten, før det returneres.

**Nedfald:** ved timeout, netværksfejl eller ugyldigt svar returneres den leksikalske rangering med `omrangeret: false` i svaret. Tjenesten er altså aldrig afhængig af at LLM'en svarer.

---

## API-kontrakter

| Metode | Sti | Formål |
|---|---|---|
| POST | `/api/v1/forslag/tekst` | `{tekst, antal=5}` → forslag |
| POST | `/api/v1/forslag/dokument` | multipart-fil + `antal` → forslag |
| GET | `/api/v1/soeg?q=&limit=` | ren leksikalsk søgning |
| GET | `/api/v1/emner/{nummer}` | alt om ét emne |
| GET | `/api/v1/grupper/{nr}` · `/api/v1/hovedgrupper/{nr}` | med underliggende elementer |
| GET | `/api/v1/facetter/{kode}` · `/api/v1/facetkategorier` | handlingsfacetter |
| POST | `/api/v1/admin/opdater-kle` | genindlæs cachet KLE-data |
| GET | `/api/v1/admin/status` | udgivelsesdato, antal, sidste indlæsning |

`ForslagUd` indeholder `forslag[]` (nummer, titel, niveau, score, begrundelse, bevaring, slettefrist, retskilder), `omrangeret: bool` og `kilde` ("leksikalsk" eller "llm").

Grænser i `config.py`: maks. filstørrelse (standard 10 MB), maks. tekstlængde, tilladte filendelser. Afvist filtype giver 415, for stor fil 413, CPR-fund 422 med `{antal_fund, positioner}`.

### MCP-tools

Monteret på `/mcp`. Hver tool er nogle få linjer, der kalder samme service som den tilsvarende route:

`soeg_kle(tekst, limit)` · `foreslaa_kle(tekst, limit)` · `hent_emne(nummer)` · `hent_gruppe(nr)` · `hent_hovedgruppe(nr)` · `hent_facet(kode)` · `list_facetkategorier()` · `opdater_kle_data()`

---

## Import og opdatering

`kle_import.py` streamer med `iterparse` og kalder `elem.clear()` efter hvert færdigt `<Emne>`/`<Gruppe>`, så de 7,2 MB aldrig ligger som et fuldt DOM-træ i hukommelsen.

**Idempotens:** hele indlæsningen kører i én transaktion — slet alle KLE-rækker, indsæt på ny, opdater `kle_version`, commit. Det er enklere og mere robust end upsert mod et træ med tre niveauer og 20.863 stikord, og ved fejl rulles alt tilbage, så databasen aldrig står halvt indlæst. Læsere ser enten den gamle eller den nye udgave.

**Versionstjek:** `UdgivelsesDato` hentes først; er den uændret, og `?tving=true` ikke er sat, springes indlæsningen over.

**Langvarig kørsel:** `POST /admin/opdater-kle` starter en baggrundsopgave og svarer 202 med det samme. Status aflæses på `GET /admin/status`. En statusrække forhindrer to samtidige indlæsninger.

---

## Test

Ingen test rører netværket eller OpenAI.

- **`test_cpr.py`** — begge formater (med og uden bindestreg), ugyldige datoer afvises, dag forhøjet med 60 fanges, **numre der fejler modulus 11 fanges stadig**, og en test der verificerer at `GodkendtTekst` ikke kan konstrueres uden om `sikr_tekst`. Kun opdigtede numre, aldrig rigtige.
- **`test_import.py`** — parsing mod XML-stubben i `tests/data/` (~3 emner, 2 facetter, inkl. HTML i vejledning og et `EmneOgHandlingsfacetStikord`); dobbelt import giver samme række-antal.
- **`test_soegning.py`** — nøgleordsudtræk, vægtning (titeltræf slår stikordstræf), trigram fanger stavefejl.
- **`test_forslag.py`** — attrap-provider, inkl. at LLM-fejl giver leksikalsk nedfald med `omrangeret: false`, og at et LLM-svar med et nummer uden for kandidatlisten afvises.
- **`test_routes.py` / `test_mcp.py`** — upload af hvert format, afviste filtyper, og at MCP-tools og routes giver samme resultat.

Testdatabase: en separat PostgreSQL mod samme image (fuldtekst og `pg_trgm` kan ikke emuleres af SQLite), oprettet og nedlagt pr. testkørsel via fixture.

---

## Docker

`docker-compose.yml` med to services: `db` (`postgres:18-alpine`, navngivet volume, `pg_isready`-healthcheck) og `api` (afventer healthy db, kører `alembic upgrade head` før uvicorn). `.env.example` dokumenterer `DATABASE_URL`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL=gpt-6-luna`, `CPR_POLITIK`, `MAKS_FILSTOERRELSE_MB`.

---

## Implementeringsrækkefølge

Hvert trin efterlader noget, der kan køres og verificeres.

1. **Skelet** — `pyproject.toml`, `app/core/config.py`, `database.py`, `main.py` med `/health`, Dockerfile, docker-compose, alembic-init. *Verificeres:* `docker compose up` → `/health` svarer, db er healthy.
2. **Datamodel + første migration** — alle modeller, extension-migration, `alembic revision --autogenerate`. *Verificeres:* `alembic upgrade head` opretter tabeller og indekser.
3. **Import** — `kle_import.py` + XML-stub og `test_import.py`. *Verificeres:* tests grønne; derefter rigtig import → 37/500/2.401 rækker og 20.863 stikord.
4. **Opslag** — `kle_opslag.py` + `routes/kle.py` + skemaer. *Verificeres:* `GET /api/v1/emner/02.02.00` giver titel, bevaring, slettefrist og retskilder.
5. **CPR-modul** — `cpr.py`, `GodkendtTekst`, `test_cpr.py`. *Verificeres:* alle CPR-tests grønne, inkl. modulus 11-tilfældet. **Skal ligge før trin 7.**
6. **Leksikalsk søgning** — `soegedokument` fyldes under import, `soegning.py`, `GET /soeg`. *Verificeres:* "byggetilladelse" giver fornuftige emner i rimelig rækkefølge.
7. **Forslag** — `forslag.py` med CPR-tjek → kandidater → provider; attrap + OpenAI-provider; `POST /forslag/tekst`. *Verificeres:* virker med attrap; med rigtig nøgle når netværksundtagelsen er på plads.
8. **Dokumentupload** — `dokument.py` for alle fire formater, `POST /forslag/dokument`. *Verificeres:* en .docx, en .pdf og en .txt giver forslag; en .doc afvises med 415.
9. **MCP** — `mcp_server.py`, montering på `/mcp`, `test_mcp.py`. *Verificeres:* tilslut Claude Code til `http://localhost:8000/mcp` og kald `foreslaa_kle`.
10. **Opdatering** — baggrundsopgave, versionstjek, `/admin`-routes. *Verificeres:* første kald indlæser, andet springer over, `?tving=true` tvinger igennem.

---

## Verifikation samlet

```
docker compose up -d --build
docker compose exec api alembic upgrade head
docker compose exec api pytest -v
curl -X POST localhost:8000/api/v1/admin/opdater-kle     # 202, derefter /admin/status
curl localhost:8000/api/v1/emner/02.02.00
curl -X POST localhost:8000/api/v1/forslag/tekst \
  -H "Content-Type: application/json" \
  -d '{"tekst":"Ansøgning om tilladelse til carport tæt på skel","antal":5}'
curl -X POST localhost:8000/api/v1/forslag/dokument -F "fil=@test.docx"
```

CPR-afvisningen verificeres med et opdigtet nummer i `tekst` → 422 uden nummeret i svaret.

MCP: tilføj `http://localhost:8000/mcp` som server i Claude Code og bekræft, at de otte tools svarer.

---

## Status: implementeret (trin 1–10)

Kode, tabeller og endpoints er engelske. Brugerrettede fejlbeskeder er stadig på dansk.

| Plan | Implementeret |
|---|---|
| `/api/v1/forslag/tekst` | `POST /api/v1/suggestions/text` |
| `/api/v1/soeg` | `GET /api/v1/search` |
| `/api/v1/emner/{nr}` | `GET /api/v1/topics/{number}` |
| `/api/v1/grupper`, `/hovedgrupper`, `/facetter`, `/facetkategorier` | `/api/v1/groups/{number}`, `/main-groups/{number}`, `/facets/{number}`, `/facet-categories` |
| `forslag.py`, `soegning.py`, `kle_opslag.py` | `suggestions.py`, `search.py`, `kle_lookup.py` (+ `kle_parser.py`) |
| `POST /api/v1/forslag/dokument` | `POST /api/v1/suggestions/document` (multipart, `.docx` `.pdf` `.txt` `.md`) |
| `POST /api/v1/admin/opdater-kle`, `GET /api/v1/admin/status` | `POST /api/v1/admin/update-kle?force=`, `GET /api/v1/admin/status` (202 i baggrunden) |
| MCP-tools `soeg_kle`, `foreslaa_kle`, `hent_emne`, … | `search_kle`, `suggest_kle`, `get_topic`, `get_group`, `get_main_group`, `get_facet`, `list_facet_categories`, `update_kle_data` |

Afvigelser:
- **Stikord: 21.548**, ikke 20.863. Planen udelader `HandlingsfacetStikord` (685 stk.), og de indlæses nu.
- **Filtre** ligger i én tabel `kle_filter` med nullable FK til hovedgruppe, gruppe og emne.
- **Stikord** har én tabel `keyword` med `level` og nullable FK. `topic_facet` er emnets stikord inden for en facet.
- **JSON-felter** er engelske: `code`, `message`, `finding_count`, `positions`. Svar fra forslag: `suggestions`, `reranked`, `source` (`llm` | `lexical`).
- **Søgning** kombinerer indholdsord med OR, så en sætning ikke kræver, at alle ord findes i ét emne.
- **MCP-URL:** `http://localhost:8000/mcp/` med skråstreg. `/mcp` giver en 307-redirect.
- **Versionstjek:** Læser kun `UdgivelsesDato` først. Er den uændret, springes indlæsningen over. `force=true` tvinger den igennem.
- **Ikke implementeret:** LLM'ens "sikkerhedsvurdering" fra planen. Admin- og MCP-opdateringen har ingen login. Det bør afklares før drift.
