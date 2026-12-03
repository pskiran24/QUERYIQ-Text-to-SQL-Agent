# QUERYIQ — Text-to-SQL Analytics Agent

An AI-powered analytics application that converts natural-language business questions into validated, read-only SQL queries and executes them against Microsoft SQL Server.

QUERYIQ helps users explore business data without needing to write SQL manually.

## Key Features

- **Natural-language querying:** Ask business questions in plain English.
- **Multiple LLM providers:** Gemini and Ollama support.
- **SQL generation:** Generates Microsoft SQL Server-compatible T-SQL.
- **SQL validation:** Structural and semantic validation before execution.
- **Read-only execution:** Restricts the agent to approved analytical tables and SELECT queries.
- **Query correction:** Attempts to correct invalid generated SQL.
- **API authentication:** API-key authentication using `X-API-Key`.
- **Rate limiting:** Maximum 20 authenticated query requests per rolling 60-second window.
- **Execution controls:** Configurable row limits and query timeouts.
- **Interactive dashboard:** Streamlit interface with charts, generated SQL, data exploration, and CSV export.
- **Automated testing:** 152 passing unit and integration tests.
<img width="1882" height="693" alt="Screenshot 2026-12-03 211534" src="https://github.com/user-attachments/assets/99f3687a-fc38-4194-b135-2ef983b91f5c" />
<img width="1767" height="790" alt="Screenshot 2026-12-03 211607" src="https://github.com/user-attachments/assets/1acc12df-36af-480d-8ac2-7942b929dd34" />
<img width="1742" height="497" alt="Screenshot 2026-12-03 211616" src="https://github.com/user-attachments/assets/e7fa126e-c6be-41e7-a77b-9418313dca00" />


## Architecture

```mermaid
flowchart TD
    A[User] --> B[Streamlit Dashboard]
    B --> C[Docker Container]
    C --> D[FastAPI Backend]
    D --> E[API Key Authentication]
    E --> F[Rate Limiter]
    F --> G[LangGraph Query Agent]
    G --> H[LLM Provider]
    H --> I[SQL Generation]
    I --> J[Structural Validator]
    J --> K[Semantic Validator]
    K --> L[SQL Executor]
    L --> M[(Microsoft SQL Server)]
    M --> N[Query Results]
    N --> B
```

### Deployment architecture

The frontend runs in Docker, while FastAPI runs natively on Windows under a dedicated restricted Windows account.

This hybrid architecture preserves Windows Authentication for SQL Server without requiring SQL Server authentication-mode changes.

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python 3.13 |
| LLM providers | Google Gemini, Ollama |
| Agent orchestration | LangGraph |
| Backend | FastAPI |
| Frontend | Streamlit |
| Database | Microsoft SQL Server |
| Database connectivity | SQLAlchemy, pyodbc |
| SQL parsing and validation | SQLGlot |
| Data visualization | Plotly |
| Data processing | Pandas |
| Containerization | Docker |
| Testing | Pytest |

## Database

The project uses the `FashionRetailDB` database.

The agent's approved analytical schema contains five tables:

| Table | Purpose |
|---|---|
| DimCustomer | Customer information |
| DimDate | Calendar and date dimensions |
| DimProduct | Product information |
| FactOrders | Order-level information |
| FactOrderItems | Product-level order transactions |

The agent uses explicitly defined relationships and business rules to generate analytical queries.

Raw and staging tables are excluded from the agent's default schema context.

## Example Questions

- What is the monthly revenue trend for 2025?
- How many orders were placed in each order status?
- Show the top 10 brands by delivered-order revenue.
- Which month had the highest recorded revenue?
- What is the average order value?

Revenue calculations distinguish total recorded order-item revenue from revenue associated with delivered orders.

## Project Structure

```text
text-to-sql-analytics-agent/
│
├── backend/
│   ├── agent/
│   ├── api/
│   ├── database/
│   ├── llm/
│   └── sql/
│
├── frontend/
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
│
├── config/
│   ├── schema_metadata.json
│   ├── schema_context.json
│   └── business_glossary.json
│
├── tests/
│   ├── integration/
│   └── unit/
│
├── .env.example
├── .gitignore
├── .dockerignore
├── docker-compose.yml
├── pytest.ini
├── requirements.txt
└── README.md
```

## Setup

### 1. Clone the repository

```powershell
git clone <YOUR_REPOSITORY_URL>
cd text-to-sql-analytics-agent
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Copy `.env.example` to `.env` and configure the database and LLM settings.

Keep `.env` private. Never commit API keys or credentials.

### 5. Start the backend

Run the backend under the restricted Windows account configured for database access.

```powershell
python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000
```

### 6. Start the Docker frontend

```powershell
docker compose up -d --build
```

Open the dashboard:

http://localhost:8501

API documentation:

http://localhost:8000/docs

Health endpoint:

http://localhost:8000/api/health

## Testing

Run the complete test suite:

```powershell
python -m pytest -q
```

Latest verified result:

**152 tests passed.**

Test coverage includes:

- API authentication and request validation
- Agent orchestration
- SQL generation and correction
- Structural SQL validation
- Semantic validation
- SQL execution
- Rate limiting

## Security Design

- API requests require a configured API key.
- Key comparisons use constant-time comparison.
- Query requests are rate-limited.
- Only approved analytical tables are accessible to the database account.
- Database permissions are granted explicitly rather than through broad reader or owner roles.
- SQL validation rejects disallowed operations before execution.
- Query execution has configurable row and timeout limits.
- Environment secrets are excluded from Git and the Docker build context.

**Deployment note:** The in-memory rate limiter is intended for the current single-process deployment. A multi-worker or distributed deployment would require shared rate-limit storage. Application-level SQL validation is an additional safeguard, not a replacement for database permissions.

## Future Improvements

- Conversation-aware analytical querying
- Query-result caching
- More comprehensive semantic validation
- Distributed rate limiting
- Query observability and audit logging
- Role-based access control
- Cloud deployment

## Author

Kiran P S

M.Tech — Data Science

**QUERYIQ — Natural Language to SQL Analytics**
