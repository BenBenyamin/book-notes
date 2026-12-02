# book-notes

Learn a book one point at a time with Claude Code. It keeps a notes file, a phone-friendly page and (optionally) narration in sync as you go.

## Setup

```
git clone <this repo> book-notes
cd book-notes
./setup.sh
```

Needs [uv](https://docs.astral.sh/uv/). Audio is optional and needs the narrator repo installed.

## Use

Open Claude Code in this folder and say "start a new book" (have the epub/pdf ready) or "continue".

Your books, notes and audio live in `books/`, which is never committed. The method is in `CLAUDE.md`.
