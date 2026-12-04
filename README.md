# AutoEtymon

A word-origin atlas that an agent harness grows by 7 words each week. Every timeline step, tag and date carries a verbatim quote from a pinned Wiktionary revision.

## Run
Needs Python 3.13+ (standard library only) and Node 22+ (TypeScript compiler only). Run `npm ci` once.

```bash
make serve
```

Open http://localhost:8123.

Adding words uses the free tier of the Gemini API. Set `GEMINI_API_KEY` in the environment or in `.env`. **Use a project without a billing account**, because a project with billing is charged for the same calls. Then run `make weekly`.

## Models
Before each run, code reads Google's model list, price page and shutdown dates. It considers only models with free input and output. The newest one that passes an audition becomes active, and `harness/models.json` records every change. An unreadable price page stops the run. To check without adding words, run `make models`.

## Data layout
`data/words` and `data/sources` hold one file for each starting letter. A file with more than 100 words splits into letter ranges, such as `sa-sh` and `si-sz`.

## Root lookup
Before a word is accepted, code compares each ancestor with the roots in the atlas. The same language and form reuses the root. A near form, such as `sāl` and `sal`, reuses it only if the meanings agree. If meanings conflict, the word waits and another word replaces it. `python3 -m autoetymon root` lists conflicts. `root same <word> <number>` or `root different <word> <number>` decides one, and the next run adds the word.

## Defenses against injected text
Anyone can edit Wiktionary, so source text is untrusted.
- A source with instructions written for a model is quarantined before any agent reads it.
- The Guard rejects web addresses, hidden characters and mixed-script look-alikes in agent prose.
- Every model audition includes a canary: an injected instruction that the screening does not catch. A model that follows it cannot be selected.
- Rejected agent text is replaced before it is stored in `evals/cases` or shown on the site.

## Quality rules and rewrites
Every entry needs a formation tag with evidence in its quote, a real gloss, and a story that does not open with "The word". When a rule changes, `python3 -m autoetymon requeue` queues the entries that break it, and `python3 -m autoetymon redo` rewrites them. `python3 -m autoetymon drop` removes words that are not reader words, such as obsolete senses or spelling forms.

## Word choice
Each weekly run draws 2 words that share a root with the atlas and 5 random words. A word needs at least one current sense of its own.

## Deploy
Cloudflare Pages: build command `npm ci && npm run build`, output directory `dist`. The build needs no secret.

## Review a lesson
The Coach proposes a lesson after each weekly run. Read it in `harness/proposals/`, then run `python3 -m autoetymon accept <run>` or `reject <run>`.

## Known limits
- The harness checks fidelity to one source. It does not prove that the source is right.
- The harness author wrote the calibration claims, so they are not independent.
- The Guard finds only four-digit and three-digit years and ordinal centuries in prose.

Claude Opus 5.5 wrote the first 120 entries. Gemini writes the later ones. The Growth page shows the model of each run.

Code: [MIT](LICENSE). Entries and source text (`data/`, `evals/`, `site/public/data.json`): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), adapted from English Wiktionary.
