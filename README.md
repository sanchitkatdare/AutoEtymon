# AutoEtymon

A word-origin atlas that an agent harness grows by 7 words each week. Every timeline step, tag and date carries a verbatim quote from a pinned Wiktionary revision.

## Run
Needs Python 3.13+. The site needs nothing else.

```bash
make serve
```

Open http://localhost:8123.

Adding words is paused while the project moves to a free model. Claude calls stop unless `AUTOETYMON_ALLOW_CLAUDE=1` is set.

## Review a lesson
The Coach proposes a lesson after each weekly run. Read it in `harness/proposals/`, then run `python3 -m autoetymon accept <run>` or `reject <run>`.

## Known limits
- The harness checks fidelity to one source. It does not prove that the source is right.
- The Skeptic and the Etymologist use the same model. The calibration set is small and its cases are clear.
- The Guard finds only four-digit and three-digit years and ordinal centuries in prose.

The current entries were written by Claude Opus 5.5.

Code: [MIT](LICENSE). Entries and source text (`data/`, `evals/`, `site/data.json`): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), adapted from English Wiktionary.
