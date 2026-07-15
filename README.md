# 🤖 Data Quality Agent

An AI-powered, local-first Data Quality Agent that enables users to assess MySQL database quality through both a visual dashboard and natural language commands. Users can connect to a database, run automated quality checks, generate quality scores, and interact with an AI agent that performs end-to-end data quality workflows autonomously.

## ✨ Features

### 🤖 AI Workflow Agent
- Run complete data quality workflows using natural language.
- Automatically selects the database connection, discovers tables, loads quality rules, runs scans, and displays results.
- Supports conversational follow-up commands like:
  - "Run critical quality checks on the Employees table."
  - "Run another scan."
  - "Perform a recursive scan."
  - "Generate the final report."
- Automatically performs recursive scans until the desired quality threshold is reached or the maximum scan limit is met.

### 📊 Data Quality Analysis
- Null value detection
- Duplicate detection
- Primary key validation
- Foreign key integrity checks
- Invalid email and phone validation
- Negative value detection
- Date and status validation
- Outlier detection
- Custom quality rules
- Severity-based quality scoring

### 📈 Dashboard
- Database connection management
- Schema and table discovery
- Quality score visualization
- Scan history
- Detailed reports
- AI-generated recommendations

### 🔒 Security
- JWT Authentication
- Role-Based Access Control
- Encrypted database credentials
- Read-only SQL validation
- Audit logging

### ⚡ Background Processing
- Asynchronous scan execution using Celery
- Redis task queue
- Live scan progress updates

---

## 🛠 Tech Stack

### Frontend
- Next.js
- React
- TypeScript
- Tailwind CSS
- TanStack Query
- Apache ECharts

### Backend
- FastAPI
- SQLAlchemy
- Pydantic

### Database
- MySQL 8

### Background Jobs
- Celery
- Redis

### AI
- Ollama (Local LLM)

### Deployment
- Docker & Docker Compose

---

## 🚀 How It Works

### Manual Workflow
```
Connect Database
        ↓
Discover Tables
        ↓
Select Table
        ↓
Choose Quality Rules
        ↓
Run Scan
        ↓
View Results
```

### AI Agent Workflow
```
User Prompt
      ↓
Understand Intent
      ↓
Select Database Connection
      ↓
Discover Tables
      ↓
Choose Requested Table
      ↓
Load Quality Rules
      ↓
Run Quality Scan
      ↓
Analyze Results
      ↓
Recursive Scan (if required)
      ↓
Generate Final Report
```

---

## 💬 Example Prompts

- Run critical quality checks on the Employees table.
- Scan the HR database and generate a quality report.
- Run another scan.
- Perform a recursive scan until the quality score reaches 80.
- Check for duplicate records and invalid email addresses.
- Analyze the Orders table and summarize the critical issues.

---

## 📁 Project Architecture

```
                Next.js Frontend
                        │
                        ▼
                 FastAPI Backend
                        │
        ┌───────────────┼────────────────┐
        │               │                │
     MySQL DB      Celery Worker      Ollama
        │               │          (Optional AI)
        └──────── Redis Queue ───────────┘
```

---

## 🔄 End-to-End Workflow

1. Connect to a MySQL database.
2. Discover available schemas and tables.
3. Generate or load quality rules.
4. Execute automated quality checks.
5. Calculate an overall quality score.
6. Generate reports and recommendations.
7. Allow the AI agent to perform additional recursive scans when required.
8. Display the final quality report.

---

## 🎯 Key Highlights

- AI-powered workflow automation through natural language.
- End-to-end autonomous data quality analysis.
- Intelligent recursive scanning based on quality thresholds.
- Local-first architecture with optional local LLM integration.
- Secure database connectivity with encrypted credentials.
- Modern full-stack architecture with asynchronous background processing.

---
