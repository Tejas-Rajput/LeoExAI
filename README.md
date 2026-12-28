# LeoExAI

LeoEx is an AI assistant that lives in Chrome's side panel. It summarizes the page you have open and answers your questions about it, so you don't have to copy text into a separate chat app.

## What it does

- **Summarizes a page:** get the main points in one click.
- **Answers questions:** ask about the open page and see the answer as it is written.
- **Shows its sources:** facts from the page link to the passage they came from.
- **Saves your chats:** start, rename, search, reopen and delete chats.
- **Limits token use:** each chat has a limit covering both input and output, and a meter shows what is left.
- **Keeps accounts separate:** sign in with Google to see only your own chats.

## How it works

1. You open the side panel and ask for a summary or type a question.
2. The extension reads the text of the page.
3. The backend checks your sign-in and token limit, then sends the page text and question to the AI model.
4. The answer appears in the side panel, and the chat is saved.

## Tech stack

| Part | Technology |
|---|---|
| Chrome extension | React, TypeScript, WXT, Tailwind CSS |
| Backend | Python, FastAPI |
| AI workflow | LangGraph |
| AI model | Google Gemini |
| Sign-in | Google, using Authlib |
| Database | PostgreSQL |
| Local setup | Docker |

## Project structure

```text
leoex/
├── backend/            API, sign-in, AI workflow and database
├── frontend/           Chrome extension
├── docker-compose.yml  Runs the backend and database
├── .env.example        List of required settings
└── README.md
```

## Privacy and security

- LeoEx reads a page only when you ask it to.
- Page text is sent to the AI provider to answer your question. The LeoEx server does not store it.
- Chat messages and quoted passages are saved in the database until you delete them.
- AI keys stay on the backend and are never included in the extension.
- LeoEx only reads pages. It does not click, type or submit forms.

## Current limits

- Works in Chrome only.
- Each chat covers one page.
- PDFs, images and videos are not supported.
- Chrome's own pages, such as `chrome://settings`, cannot be read.