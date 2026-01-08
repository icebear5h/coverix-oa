# Coverix Onboarding Chatbot

## Overview
Conversational chatbot that gathers insurance onboarding information in a specific flow.

---

## Data Collection Flow

### 1. Basic Info
- Zip Code
- Full Name
- Email Address

### 2. Vehicles (1 or more)
For each vehicle:
- **Identification**: VIN OR (Year + Make + Body Type)
- **Vehicle Use**: commuting | commercial | farming | business
- **Blind Spot Warning**: yes | no
- **If commuting**:
  - Days per week
  - One-way miles to work/school
- **If commercial/farming/business**:
  - Annual mileage

### 3. License Info
- **US License Type**: foreign | personal | commercial
- **If personal or commercial**:
  - License Status: valid | suspended

---

## External APIs

| API | Purpose | Method |
|-----|---------|--------|
| [NHTSA VPIC](https://vpic.nhtsa.dot.gov/api/) | Validate vehicle (VIN or Year/Make) | GET |
| [ZenQuotes](https://zenquotes.io/api/quotes) | Frustrated user response | GET |

---

## Architecture

```
┌──────────────────┐         ┌──────────────────────────────────────────────┐
│                  │  HTTP   │                 FastAPI                      │
│   Next.js 14     │────────▶│  ┌──────────────────────────────────────┐   │
│   (App Router)   │◀────────│  │            LangGraph                 │   │
│                  │  JSON   │  │  ┌─────┐   ┌─────┐   ┌─────┐        │   │
└──────────────────┘         │  │  │ ZIP │──▶│NAME │──▶│EMAIL│──▶...  │   │
                             │  │  └─────┘   └─────┘   └─────┘        │   │
                             │  │       ▲         State Checkpointer  │   │
                             │  └───────┼─────────────────────────────┘   │
                             └──────────┼─────────────────────────────────┘
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                   ▼                   ▼
              ┌──────────┐       ┌──────────┐        ┌──────────┐
              │   Groq   │       │  NHTSA   │        │ Supabase │
              │ Llama 3.1│       │   API    │        │ Postgres │
              └──────────┘       └──────────┘        └──────────┘
```

---

## Stack

| Layer | Choice | Why |
|-------|--------|-----|
| Frontend | Next.js 14 (App Router) | Fast, modern, easy deployment |
| Auth | NextAuth.js v5 | Session management, JWT, easy Next.js integration |
| Backend | FastAPI | Required (Python), async, fast |
| Database | Supabase PostgreSQL | Hosted, real-time subscriptions, free tier |
| LLM | Groq (llama-3.1-70b-versatile) | Insanely fast (~100ms), free tier, OpenAI-compatible API |

---

## Database Schema

```sql
-- Conversation sessions (linked to authenticated user)
CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_email VARCHAR(255) NOT NULL,  -- from Google OAuth
    state VARCHAR(50) NOT NULL DEFAULT 'start',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Index for fetching user's sessions
CREATE INDEX idx_sessions_user ON sessions(user_email, created_at DESC);

-- Collected user data
CREATE TABLE user_data (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES sessions(id) ON DELETE CASCADE,
    zip_code VARCHAR(10),
    full_name VARCHAR(255),
    email VARCHAR(255),
    license_type VARCHAR(20),
    license_status VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Vehicles (one-to-many with user_data)
CREATE TABLE vehicles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_data_id UUID REFERENCES user_data(id) ON DELETE CASCADE,
    vin VARCHAR(17),
    year INT,
    make VARCHAR(100),
    body_type VARCHAR(100),
    vehicle_use VARCHAR(20),
    blind_spot_warning BOOLEAN,
    commute_days_per_week INT,
    commute_one_way_miles FLOAT,
    annual_mileage INT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Chat messages (live transcript)
CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES sessions(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL, -- 'user' or 'assistant'
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Index for fast transcript queries
CREATE INDEX idx_messages_session ON messages(session_id, created_at);
```

---

## LangGraph Flow

```
                              LangGraph Nodes & Edges
    ┌─────────────────────────────────────────────────────────────────────────┐
    │                                                                         │
    │   ┌───────────┐     ┌───────────┐     ┌───────────┐     ┌───────────┐  │
    │   │   START   │────▶│  zip_code │────▶│   name    │────▶│   email   │  │
    │   └───────────┘     └───────────┘     └───────────┘     └─────┬─────┘  │
    │                                                               │        │
    │   ┌───────────────────────────────────────────────────────────┘        │
    │   │                                                                    │
    │   │  ┌─────────────────────────────────────────────────────────────┐   │
    │   │  │                    VEHICLE LOOP                             │   │
    │   │  │                                                             │   │
    │   ▼  ▼                                                             │   │
    │ ┌───────────┐     ┌───────────┐                                    │   │
    │ │vehicle_id │────▶│vehicle_use│                                    │   │
    │ └─────┬─────┘     └─────┬─────┘                                    │   │
    │       │                 │                                          │   │
    │       │ NHTSA           │ conditional_edge                         │   │
    │       │ invalid?        │                                          │   │
    │       │    │      ┌─────┴─────┐                                    │   │
    │       │    │      ▼           ▼                                    │   │
    │       │    │ ┌─────────┐ ┌──────────┐                              │   │
    │       │    │ │commute_ │ │ annual_  │                              │   │
    │       │    │ │details  │ │ mileage  │                              │   │
    │       │    │ └────┬────┘ └────┬─────┘                              │   │
    │       │    │      │           │                                    │   │
    │       ▼    │      └─────┬─────┘                                    │   │
    │   ┌────────┴─┐          ▼                                          │   │
    │   │ vehicle  │    ┌───────────┐                                    │   │
    │   │ _invalid │    │blind_spot │                                    │   │
    │   └──────────┘    └─────┬─────┘                                    │   │
    │       │                 ▼                                          │   │
    │       │           ┌───────────┐     YES                            │   │
    │       └──────────▶│add_another│─────────────────────────────────────   │
    │                   └─────┬─────┘                                        │
    │                         │ NO                                           │
    │   ┌─────────────────────┘                                              │
    │   │                                                                    │
    │   │  └─────────────────────────────────────────────────────────────┘   │
    │   │                                                                    │
    │   ▼                                                                    │
    │ ┌───────────┐                                                          │
    │ │license_   │                                                          │
    │ │type       │                                                          │
    │ └─────┬─────┘                                                          │
    │       │ conditional_edge                                               │
    │       │                                                                │
    │ ┌─────┴─────┐                                                          │
    │ ▼           ▼                                                          │
    │ FOREIGN   PERSONAL/COMMERCIAL                                          │
    │ │           │                                                          │
    │ │     ┌─────▼─────┐                                                    │
    │ │     │license_   │                                                    │
    │ │     │status     │                                                    │
    │ │     └─────┬─────┘                                                    │
    │ │           │                                                          │
    │ └─────┬─────┘                                                          │
    │       ▼                                                                │
    │ ┌───────────┐                                                          │
    │ │  END      │                                                          │
    │ └───────────┘                                                          │
    │                                                                        │
    └────────────────────────────────────────────────────────────────────────┘

    Special Nodes (can interrupt any flow):
    ┌─────────────────┐
    │ frustration_    │  Triggered by keyword detection
    │ handler         │  Calls ZenQuotes, then returns to current node
    └─────────────────┘
```

**Node Types:**
| Node | Purpose | Extraction | Validation |
|------|---------|------------|------------|
| zip_code | Collect zip | Regex `\d{5}` | Format only |
| name | Collect full name | LLM extraction | Non-empty |
| email | Collect email | Regex email pattern | Format |
| vehicle_id | VIN or Year/Make/Body | LLM extraction | NHTSA API |
| vehicle_use | commuting/commercial/etc | LLM classification | Enum match |
| commute_details | Days + miles | LLM extraction | Numeric |
| annual_mileage | Yearly miles | LLM extraction | Numeric |
| blind_spot | Yes/No | LLM classification | Boolean |
| add_another | Yes/No | LLM classification | Boolean |
| license_type | foreign/personal/commercial | LLM classification | Enum match |
| license_status | valid/suspended | LLM classification | Enum match |

---

## API Design

### Endpoints

```
POST /api/chat
  Request:  { session_id?: string, message: string }
  Response: { session_id: string, message: string, state: string, is_complete: bool }

GET /api/session/{session_id}
  Response: { session: Session, user_data: UserData, messages: Message[] }

GET /api/session/{session_id}/transcript
  Response: { messages: Message[] }  (for real-time polling or SSE)
```

### OpenAI Integration Strategy

**Option D: LangGraph Orchestrator (selected)**

Using LangChain's LangGraph for node-based conversation flow:

```
                    ┌─────────────────────────────────────────────────────────┐
                    │                      LangGraph                          │
                    │  ┌─────────┐    ┌─────────┐    ┌─────────┐             │
                    │  │  Node   │───▶│  Node   │───▶│  Node   │             │
                    │  │ZIP_CODE │    │  NAME   │    │  EMAIL  │             │
                    │  └─────────┘    └─────────┘    └─────────┘             │
                    │       │              │              │                   │
                    │       ▼              ▼              ▼                   │
                    │  ┌─────────────────────────────────────────┐           │
                    │  │         Shared State (TypedDict)        │           │
                    │  │  - user_data, vehicles, current_state   │           │
                    │  └─────────────────────────────────────────┘           │
                    └─────────────────────────────────────────────────────────┘
```

**Why LangGraph:**
- Nodes = conversation states (zip_code, name, vehicle_id, etc.)
- Edges = conditional transitions based on extracted data
- Each node uses LLM for natural response + structured extraction
- Built-in state persistence (checkpointer) - perfect for DB sync
- Conditional routing (commute vs commercial path)
- Easy to visualize and debug

**Node Structure:**
```python
class ConversationState(TypedDict):
    messages: list[BaseMessage]
    user_data: dict
    vehicles: list[dict]
    current_vehicle: dict
    extracted_value: str | None
    validation_error: str | None

def zip_code_node(state: ConversationState) -> ConversationState:
    # 1. Extract zip from last user message (LLM or regex)
    # 2. Validate format
    # 3. Generate response asking for next field
    # 4. Return updated state
    ...

def vehicle_id_node(state: ConversationState) -> ConversationState:
    # 1. Extract VIN or Year/Make/Body
    # 2. Call NHTSA API to validate
    # 3. If invalid, set validation_error and loop back
    # 4. If valid, proceed to vehicle_use
    ...
```

**Conditional Edges:**
```python
def route_after_vehicle_use(state: ConversationState) -> str:
    use = state["current_vehicle"].get("vehicle_use")
    if use == "commuting":
        return "commute_details"
    else:
        return "annual_mileage"

graph.add_conditional_edges(
    "vehicle_use",
    route_after_vehicle_use,
    {"commute_details": "commute_details", "annual_mileage": "annual_mileage"}
)
```

---

## Frustration Detection

Simple keyword matching + optional sentiment:
```python
FRUSTRATION_KEYWORDS = [
    "frustrated", "annoying", "hate", "stupid", "human",
    "agent", "representative", "help me", "this sucks",
    "speak to someone", "real person"
]
```

When detected -> call ZenQuotes API, return calming message, but stay on track.

---

## Frontend Structure

```
/app
  /api/auth/[...nextauth]
    /route.ts         # NextAuth route handler
  /page.tsx           # Landing / login
  /chat
    /page.tsx         # Main chat interface (protected)
/components
  /ChatWindow.tsx     # Message list + input
  /Message.tsx        # Single message bubble
  /TypingIndicator.tsx
/lib
  /auth.ts            # NextAuth config
  /supabase.ts        # Supabase client
```

**Auth Flow (Google OAuth):**
1. User lands on `/` -> "Sign in with Google" button
2. Google OAuth -> NextAuth creates JWT session with user email
3. Session token passed to FastAPI with each request (Authorization header)
4. FastAPI validates JWT, ties conversation to user email
5. User can resume previous conversations on return

---

## Open Questions

1. **Streaming responses?** - SSE from FastAPI for typewriter effect?
2. **Session persistence?** - How long to keep sessions? 24h? Forever?
3. **Error handling** - What if NHTSA is down? Fallback?
4. **Mobile-first?** - Any specific UI requirements?

---

## Local Dev Setup

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL (local or Supabase)
- Google Cloud Console project (for OAuth)
- Groq API key

### 1. Database Setup

Option A: **Supabase (Recommended)**
1. Create a project at [supabase.com](https://supabase.com)
2. Get the connection string from Settings > Database

Option B: **Local PostgreSQL**
```bash
createdb coverix
```

### 2. Frontend Setup

```bash
cd frontend
npm install
cp .env.example .env.local
# Edit .env.local with your values

# Push Prisma schema to database
npx prisma db push

# Generate Prisma client
npx prisma generate
```

### 3. Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your values
```

### 4. Run

```bash
# Terminal 1 - Backend
cd backend && source venv/bin/activate
uvicorn app.main:app --reload --port 8000

# Terminal 2 - Frontend
cd frontend
npm run dev
```

Open http://localhost:3000

---

## Environment Variables

```bash
# backend/.env
GROQ_API_KEY=gsk_...
DATABASE_URL=postgresql://user:password@localhost:5432/coverix

# frontend/.env.local
NEXT_PUBLIC_API_URL=http://localhost:8000
DATABASE_URL=postgresql://user:password@localhost:5432/coverix
DIRECT_URL=postgresql://user:password@localhost:5432/coverix
NEXTAUTH_URL=http://localhost:3000
NEXTAUTH_SECRET=your_secret_here  # openssl rand -base64 32
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret
```

### Getting Google OAuth Credentials
1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a new project
3. Enable Google+ API
4. Create OAuth 2.0 credentials
5. Add authorized redirect URI: `http://localhost:3000/api/auth/callback/google`
