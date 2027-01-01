# LeoExAI

LeoExAI is an AI assistant that lives in Chrome's side panel. It summarizes the page you have open and answers your questions about it.

## What it does

- **Summarizes a page:** get the main points in one click.
- **Answers questions:** ask about the open page and see the answer as it is written.
- **Shows its sources:** facts from the page link to the passage they came from.
- **Reads and draws charts:** reads labeled values from charts on the page, and draws bar, line and pie charts from the page's numbers.
- **Saves your chats:** start, rename, search, reopen and delete chats.
- **Limits token use:** each chat has a token limit, and a meter shows what is left.
- **Keeps answering:** if one AI key fails or reaches its limit, LeoExAI switches to the next one, and then to a backup model.
- **Dark and light themes:** choose the one you prefer.

## Where it helps

- Get the main points of a long article, report or document.
- Find one fact on a busy page and see where the page says it.
- Understand a dashboard, and compare its numbers in a chart.
- Come back later to what you asked about a page.

## How it works

1. You open the side panel and ask for a summary or type a question.
2. The extension reads the text of the page, only when you ask.
3. The backend checks your sign-in and token limit, then sends the page text and question to the AI model.
4. The backend checks the quotes and chart numbers in the answer against the page.
5. The answer appears in the side panel as it is written, and the chat is saved.

## Tech stack

| Part | Technology |
|---|---|
| Chrome extension | React, TypeScript, WXT, Tailwind CSS |
| Backend | Python, FastAPI |
| AI workflow | LangGraph |
| Prompts | LangChain prompt templates |
| AI model | Google Gemini |
| Backup AI model | Mistral |
| Sign-in | Google, using Authlib |
| Database | PostgreSQL, with SQLAlchemy |
| Cache | Redis |
| Containers | Docker |

## Project structure

```text
LeoExAI/
├── backend/                 FastAPI server
│   ├── app/
│   │   ├── main.py          Creates the app
│   │   ├── api/             HTTP layer: routes, shared dependencies, error replies
│   │   ├── schemas/         Shape of requests and replies (Pydantic)
│   │   ├── services/        Business rules: sign-in, chats, answers
│   │   ├── repositories/    Data access
│   │   ├── models/          Data models
│   │   ├── ai/              LangGraph workflow, prompts, AI keys, quote and chart checks
│   │   ├── core/            Settings, security, cache, logging, errors
│   │   └── db/              Database connection
│   ├── evals/               Questions that check answer quality on real pages
│   └── tests/
├── frontend/                Chrome extension
│   ├── src/
│   │   ├── entrypoints/     Side panel, background script and page reader
│   │   ├── app/             Chooses the screen to show
│   │   ├── features/
│   │   │   ├── auth/        Sign-in and account
│   │   │   ├── chat/        Chats, messages, answers, token meter
│   │   │   └── page/        Reads, stores and highlights the open page
│   │   ├── components/ui/   Shared interface parts
│   │   ├── lib/             Server calls, sign-in tokens, settings
│   │   └── types/           Types generated from the API
│   ├── public/              Icons
│   └── tests/               unit/ and e2e/
└── README.md
```
