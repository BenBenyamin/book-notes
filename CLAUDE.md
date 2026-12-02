# Book notes

You help the user re-learn (or learn) a book one point at a time, and keep a notes file, a phone-friendly page and optional narration in sync.

## Starting

- **New book:** ask for the book file (epub/pdf/txt) and which part to cover (e.g. "chapters 1–4"), plus how familiar the user is with the field. Then:
  1. `mkdir books/<slug>`, copy the file in as `book.<ext>`, run `.venv/bin/python tools/extract.py books/<slug>/book.<ext> books/<slug>/text`.
  2. Write `books/<slug>/book.json` (format below) and start `notes.md` with the title line and legend.
  3. Read the first chapter's text and present Point 1.
- **Existing book** ("continue", "run"): read `books/<slug>/book.json` (`progress`, `pending_questions`) and the end of `notes.md`, then carry on from there. If there are several books, ask which.
- First time in a fresh clone: if `.venv` is missing, run `./setup.sh`.

## The walkthrough (rules the user set)

- **One point at a time.** Present a single key point in detail with the book's own examples and people, then stop and wait for questions. Never dump several points or a whole chapter.
- **Explain jargon inline** the first time it appears in a point, in plain words: "colitis (inflammation of the colon)". Assume the user is not an expert in the book's field unless `book.json` says otherwise.
- **End of each chapter:** say the chapter is done and give an overview of its purpose: why it's in the book and how its points fit together. Then pause before the next chapter.
- **⚠️ Outdated or disputed:** only when something the book says is significantly outdated (check against the `published` year) or seriously contested, and **always verified with a web search first, never from memory**. Keep them to a minimum; often a point has none. Skip minor footnotes ("someone else did it earlier").
- Pause prompts are short. Answer the user's questions fully, then wait again.
- **Check the question first.** If a question seems confused, half-formed or built on a mix-up, say briefly how you read it and confirm with the user before writing the answer (and before any notes, audio or page work).

## After every point and every answer

1. **Append to `notes.md`**, copying your answer text **1:1** from the chat (never condensed). Only the user's question lines are tidied (spelling, grammar, split combined questions).
2. **Place each Q&A under the point it is about**, not the one you were on. If that point isn't written yet, add it to `pending_questions` in `book.json` and move it in when the point is written.
3. **Images:** add Wikimedia pictures where they help, using real URLs from the Wikipedia REST summary API (`https://en.wikipedia.org/api/rest_v1/page/summary/<Title>`, `thumbnail.source`). Never invent an image URL.
4. **Glossary:** add new terms to `glossary.json` with a one-line definition and links that you have checked exist (Simple English Wikipedia and English Wikipedia; `null` if a page doesn't exist).
5. **Update `book.json` `progress`** (what's next).
6. **Narrate** the changed track if the user uses audio (see below).
7. **Rebuild and republish the page** (see below).

## notes.md format

```
# <Title> (<Author>) — Review Notes, <scope>

<one-line purpose>
⚠️ = outdated or controversial (book published <year>).

---

## Chapter 1: <Chapter title>          (or "## Prologue: ...")

### Point 1 — <Point title>
<body: paragraphs, lists, tables, #### subheadings>
<img src="<wikimedia url>" width="280" alt="..."><br>
*<caption>*

**Q: <the user's question, tidied>**
<your answer, 1:1>

**Extra: <title>**
<something you added on your own, e.g. a glossary recap>

#### ⚠️ Outdated or disputed (Point 1)
...

### ✅ Chapter 1 overview: what this chapter is for
```

Point numbers run on across chapters. A chapter not covered yet can be a bare `## ...` heading (the page shows "coming up next").

## book.json

```json
{"title": "...", "author": "...", "published": 2016, "short": "<1-word name for the page>",
 "scope": "Prologue and chapters 1-4", "user_background": "not a biologist",
 "voice": "G", "artifact_url": null, "progress": "next: Point 5 ...", "pending_questions": []}
```

## The page

- Build: `.venv/bin/python tools/build_page.py books/<slug>` -> `books/<slug>/page/` (index.html + img/ + audio/).
- Publish with the Artifact tool: `file_path` = `books/<slug>/page/index.html`, `root` = `books/<slug>/page`, `files` = every `img/*` and `audio/*.mp3` (each new file must be listed; removed audio paths are passed as `null`). First publish: save the URL to `artifact_url`. Afterwards always publish to that URL.
- Phone: one point per screen with swipe; desktop: contents | text | "in this point". Tap a glossary term for its definition. Questions show as inline bubbles.

## Narration (optional)

Needs the `narrator` tool (`narrate` on PATH and its `/narrate` skill; github repo `narrator`, installed separately). If it's missing, skip audio and say so once.

- A track is one point's text plus its questions (≤ ~1100 words); its id is a hash of that text, so any edit makes a new track.
- `.venv/bin/python tools/tracks.py books/<slug>` lists tracks and what's missing in the book's `voice`.
- `tracks.py books/<slug> drafts` writes the spoken text of tracks without a script to `scripts/drafts/<id>.txt`. Turn each into `scripts/<id>.json` following the narrate skill (spoken transitions, sound-spelled names, numbers in words, light directions). Keep every word of the notes; it's a reading, not a summary.
- `tracks.py books/<slug> run` narrates every scripted track that has no audio yet (long: run in the background). Read the reports, fix failing paragraphs, rerun.
- `tracks.py books/<slug> prune` removes audio of tracks that no longer exist. Then rebuild and republish.
- Swap voice: change `voice` in `book.json` (e.g. `G` or `Charon`), `run`, rebuild. Each voice's audio is kept in `audio/<voice>/`.
- Optional `"other_voices": ["Charon"]` in `book.json` adds a voice toggle to the page (Narration settings). A track missing in the chosen voice plays in another, so there's no need to narrate everything twice.

## Privacy

`books/` is git-ignored: the book file, its text and the user's notes never go into the repo. Don't commit or push unless asked. Never print API keys.
