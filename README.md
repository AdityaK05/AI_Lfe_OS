# NOVA: THE ULTIMATE AI LIFE OPERATING SYSTEM

<p align="center">
  <em>FORGET EVERYTHING YOU KNOW ABOUT CHATBOTS. WELCOME TO THE FUTURE OF DIGITAL AUTONOMY.</em>
</p>

<p align="center">
  <a href="https://github.com/AdityaK05/AI_Lfe_OS/actions/workflows/production-ci.yml"><img alt="Nova Production CI" src="https://github.com/AdityaK05/AI_Lfe_OS/actions/workflows/production-ci.yml/badge.svg?branch=main"></a>
</p>

---

## THE PARADIGM SHIFT

NOVA is not a toy. NOVA is not a simple wrapper around an LLM. 
NOVA is a monolithic, highly-reactive, autonomous agentic ecosystem built to act as the central nervous system of your digital life. 

With a responsive light and dark UI, NOVA shifts the paradigm from "chatting with an AI" to "commanding a sovereign digital entity." When activated, the Core Intelligence engine can read your emails and schedule, search your memory and documents, and propose real-world actions that run once you approve them.

---

## CORE INTELLIGENCE ARCHITECTURE

The neural pathways of NOVA are powered by LangGraph ReAct Agents, constrained by Pydantic-validated tool schemas. Sending email, creating events and writing to Gmail or Notion always wait for your approval.

### THE DIRECTIVE
> "You are the central intelligence. You possess access to a suite of external integrations including Gmail, Calendar, and vector memories. You do not just answer questions; you execute operations, chain logic, and report results with unyielding precision."

---

## SYSTEM TOPOLOGY & HIGH-LEVEL DESIGN

```mermaid
graph TD
    A[Next.js Client] -->|Secure SSE Stream & Auth| B[FastAPI Gateway]
    B -->|Context Vectorization| C{LangGraph Cognitive Engine}
    C <-->|State Checkpointing| D[(VectorDB / SQLite)]
    C <-->|Action Execution Matrix| E((External API Integrations))
    
    classDef client fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#fff;
    classDef gateway fill:#064e3b,stroke:#34d399,stroke-width:2px,color:#fff;
    classDef engine fill:#4c1d95,stroke:#a78bfa,stroke-width:2px,color:#fff;
    classDef db fill:#3f3f46,stroke:#a1a1aa,stroke-width:2px,color:#fff;
    
    class A client;
    class B gateway;
    class C engine;
    class D db;
    class E db;
```

At a macro scale, NOVA operates on a hyper-decoupled client-server architecture armed with real-time streaming:
1. **The Interface (Next.js 16):** A responsive, accessible frontend utilizing Zustand state management, with light and dark themes and Server-Sent Event streaming.
2. **The Gateway (FastAPI):** An asynchronous Python server. It validates JWTs via Clerk, enforces per-user isolation and rate limits, and pumps Server-Sent Events (SSE) tokens back to the client.
3. **The Cognitive Engine (LangGraph):** The agent orchestrator. The client supplies the conversation history, and the engine decides when to search your knowledge base or call a tool.

### EXECUTION SEQUENCE (LOW-LEVEL DESIGN)

```mermaid
sequenceDiagram
    participant Operator
    participant Interface
    participant FastAPI_Gateway
    participant Cognitive_Engine
    participant Tool_Registry
    
    Operator->>Interface: "Draft a response and schedule it."
    Interface->>FastAPI_Gateway: POST /chat (Encrypted Payload)
    FastAPI_Gateway->>Cognitive_Engine: Initiate ReAct Loop
    Cognitive_Engine->>Cognitive_Engine: Synthesize Multi-Step Reasoning
    Cognitive_Engine->>Tool_Registry: Dispatch Secure Tool Call (Validated)
    Tool_Registry-->>Cognitive_Engine: Action Result / Telemetry
    Cognitive_Engine-->>FastAPI_Gateway: Final Compiled Response
    FastAPI_Gateway-->>Interface: Stream Token Vectors via SSE
    Interface-->>Operator: Dynamic UI Render
```

---

## UNRIVALED CAPABILITIES & FUNCTIONALITIES

- **COMMUNICATIONS:** Command NOVA to scan your inbox, summarize threads, and draft context-aware responses for your approval.
- **TEMPORAL MANAGEMENT:** Integration with your schedule. NOVA checks free slots, proposes times, and creates events after you approve them.
- **MEMORY FRAGMENTATION & RAG:** NOVA remembers. By vectorizing your notes and files, NOVA retrieves what you need when you turn on Context or Agent.
- **ADAPTIVE INTERFACE:** A sidebar on desktop and a drawer on mobile, with light and dark themes that follow your system.

---

## THE TECHNOLOGY STACK

NOVA is forged from the most bleeding-edge frameworks available today:

- **FRONTEND LAYER:** Next.js 16, React 19, Tailwind CSS v4, Zustand, SWR, Recharts, Clerk Auth.
- **BACKEND LAYER:** Python 3.12, FastAPI, Uvicorn, Asynchronous SSE, SQLite.
- **INTELLIGENCE LAYER:** LangGraph (ReAct Architecture), LangChain, Groq and Ollama models, ChromaDB.
- **EXTERNAL INTEGRATIONS:** Google Workspace (Gmail API, Calendar API), Notion.

---

## DEPLOYMENT & INITIALIZATION SEQUENCE

To harness NOVA locally, you must instantiate both the frontend interface and the backend gateway.

### 1. REPOSITORY CLONING
```bash
git clone https://github.com/AdityaK05/AI_Lfe_OS.git
cd AI_Lfe_OS
```

### 2. FRONTEND INSTANTIATION
Execute the following to boot the Next.js client interface:
```bash
cd frontend
npm install
npm run dev
```
The interface will be accessible at localhost:3000.

### 3. BACKEND INSTANTIATION
Open a new terminal and initialize the FastAPI asynchronous gateway:
```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate | Unix: source venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```
The gateway will lock onto localhost:8000.

### 4. ENVIRONMENT CONFIGURATION
You must forge the secure keys. Copy `.env.example` to `.env.local` in the `frontend/` directory and to `.env` in the `backend/` directory. Inject your Clerk authentication keys, Google API credentials, and LLM provider tokens to bring the system online.

- **Authentication is required by default.** Without `CLERK_PEM_PUBLIC_KEY` the backend answers `503`. To run locally without Clerk, set `AUTH_DEV_MODE=true` and never do so on a reachable server.
- **Gmail, Calendar and Notion** use one server-wide account and are available only to `INTEGRATIONS_OWNER_ID`.
- **Documents and Memory** download the embedding model from `huggingface.co` on first use. On a network that blocks it, set `EMBEDDING_MODEL` to a local model folder.

---

## CONTINUOUS INTEGRATION

[`production-ci.yml`](.github/workflows/production-ci.yml) builds, tests and packages the app.

```mermaid
graph LR
    ID[Generate Build ID] --> B
    RB[Resolve Source Branch] --> PA[Prepare Artifacts] --> B
    RB --> B[Windows / Linux / macOS Build]
    RB --> INFO[Show Code Commits / Build Run Summary]
    B --> P[Package]
    P --> V[Verify Package]
    P --> E[End-to-End Tests]
    P --> C[Container Image]
    V --> R[Publish Release and Package]
    E --> R
    C --> R
    R --> N[Notify on Failure]
```

| Job | What it does |
|---|---|
| Windows, Linux, macOS Build | ESLint, Next.js build, TypeScript, ruff, mypy and pytest. Linux also audits dependencies. |
| Package | Bundles the backend source and Linux frontend build with a manifest and SHA-256 checksums. |
| Verify Package | Checks the checksums, boots the packaged backend and confirms it refuses requests when authentication is not configured. |
| End-to-End Tests | Runs the browser flows, layout and accessibility checks in [`e2e/`](e2e/) against the package. A stub stands in for the language model. |
| Container Image | Builds the backend image from the package and tests it: health, fail-closed authentication, and storing data as an unprivileged user. |
| Publish Release and Package | Runs only for `v*` tags, after every test passes. Pushes the tested image to GitHub Container Registry and creates the GitHub release. |
| Notify on Failure | Runs only when a job fails. Posts to Teams if the `TEAMS_WEBHOOK_URL` secret is set. |

**Triggers:** pushes to `main` and `ci/**`, `v*` tags, pull requests to `main`, nightly at 02:00 IST, and manual runs with an optional branch, tag or commit.

**Artifacts:** `nova-release-<build id>` is kept for 30 days. The packaged frontend is built without Clerk keys and points at `http://localhost:8000`, so your hosting must build it with production values. The workflow does not deploy anything.

**Branches:** `main` is the default branch. Work on a feature branch (`ci/**` branches run the pipeline on every push) and merge into `main` once it is green. `master` keeps the earlier history and is no longer updated.

**Run the browser tests locally:** build the frontend, start it on port 3000, start the backend on port 8000 with `AUTH_DEV_MODE=true` and `OLLAMA_BASE_URL=http://127.0.0.1:11500` (use a throwaway `DATABASE_URL` and `CHROMA_PERSIST_DIR`), then:
```bash
cd e2e
npm ci
npm run stub   # in its own terminal
npm test       # needs Google Chrome
```

---

## RELEASES AND PACKAGES

Pushing a version tag from `main` publishes a release:
```bash
git tag -a v0.3.0 -m "Nova v0.3.0"
git push origin v0.3.0
```
Each [release](https://github.com/AdityaK05/AI_Lfe_OS/releases) carries the app bundle and its SHA-256 checksum. The backend is also published as a container image (Linux x86-64):
```bash
docker run -p 8000:8000 --env-file backend/.env -v nova-data:/app/data ghcr.io/adityak05/nova-backend:latest
```
The image needs `CLERK_PEM_PUBLIC_KEY` to serve protected routes, and downloads the embedding model into the data volume on first use. Keep `OLLAMA_BASE_URL` reachable from inside the container if you use local models.

---

<p align="center">
  <i>THE SYSTEM IS WAITING FOR YOUR COMMAND.</i>
</p>
