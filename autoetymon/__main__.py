import argparse
import datetime as dt
import re
import subprocess
import sys

from . import agents, examiner, models, publish, roots, run, scout, store


def check():
    problems = examiner.examine(store.entries(store.WORDS), store.entries(store.SOURCES))
    problems += examiner.replay(store.read_all(store.CASES))
    # Privacy scan of everything that can become public.
    private = re.compile(r"/Users/|/home/\w|/private/tmp|[\w.+-]+@[\w-]+\.[a-z]{2,}|sk-ant-|AIza[\w-]{20}|AQ\.[\w-]{20}|GEMINI_API_KEY=\w|session_id\W{1,6}[0-9a-f]{8}-|-----BEGIN")
    done = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=store.ROOT, capture_output=True, text=True)
    if done.returncode:
        problems.append("privacy scan did not run: git failed")
    env = store.ROOT / ".env"
    secrets = [x.split("=", 1)[1].strip().strip("\"'") for x in env.read_text().splitlines() if "=" in x] if env.exists() else []
    for name in done.stdout.splitlines():
        path = store.ROOT / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(len(x) >= 8 and x in text for x in secrets):
            problems.append(f"privacy: {name} contains a value from .env")
        for match in private.finditer("" if name == "autoetymon/__main__.py" else text):
            if match[0].startswith("git@github.com") or match[0] == "git@github.com":
                continue
            problems.append(f"privacy: {name}: {match[0][:40]}")
    return problems


def weekly(force, commit):
    year, week, _ = dt.date.today().isocalendar()
    run_id = f"{year}-W{week:02d}"
    done = [r for r in store.read_all(store.RUNS) if r == run_id or r.startswith(run_id + "-")]
    promoted = [r for r in done if store.read(store.RUNS / f"{r}.json")["promoted"]]
    if promoted and not force:
        sys.exit(f"{run_id} already ran. Use --force to run again.")
    if done:
        run_id += f"-{len(done) + 1}"
    record = run.execute(run_id, "weekly", 7)
    if record["promoted"]:
        run.propose_lesson(record)
    publish.build()
    problems = check()
    print(record["score"], *record["problems"], *problems, sep="\n")
    if not record["promoted"] or problems:
        sys.exit(1)
    if commit:
        subprocess.run(["git", "add", "data", "evals", "harness", "site"], cwd=store.ROOT, check=True)
        subprocess.run(["git", "commit", "-m", f"{run_id}: add 7 words"], cwd=store.ROOT, check=True)


def decide(name, accept):
    if not re.fullmatch(r"[\w-]{1,40}", name) or not (store.PROPOSALS / f"{name}.json").is_file():
        sys.exit("No such proposal. Its name is the run id, such as 2026-W48-2.")
    path = store.PROPOSALS / f"{name}.json"
    proposal = store.read(path)
    if proposal["status"] != "pending":
        sys.exit("This proposal already has a decision.")
    if accept:
        if len(agents._lessons().splitlines()) >= 12:
            sys.exit("12 lessons exist. Retire one first.")
        text = store.LESSONS.read_text(encoding="utf-8") if store.LESSONS.exists() else "# Accepted lessons\n\n"
        store.LESSONS.write_text(text + f"- {proposal['lesson']}\n", encoding="utf-8")
    store.write(path, {**proposal, "status": "accepted" if accept else "rejected"})


def drop_words():
    """Remove atlas words that no longer qualify as reader words, and record why."""
    words, sources = store.entries(store.WORDS), store.entries(store.SOURCES)
    gone = {w: "no current sense, or a spelling form" for w in words if not scout.qualifies(sources[w]["etymology"], sources[w]["senses"])}
    if gone:
        keep = {w: e for w, e in words.items() if w not in gone}
        for path in store.WORDS.glob("*.json"):
            path.unlink()
        store.put(store.WORDS, keep)
        store.write(store.DROPPED, {**scout.dropped(), **gone})
        store.write(store.ROOTS, {k: v for k, v in roots.load().items() if k.split("|")[0] not in gone})
        if store.REDO.exists():
            store.write(store.REDO, [w for w in store.read(store.REDO) if w not in gone])
    print("dropped:", ", ".join(sorted(gone)) or "none")
    publish.build()


def root(args):
    reviews = store.read_all(store.REVIEWS)
    if args.decision:
        if not (store.WORD_NAME.fullmatch(args.word or "") and args.word in reviews):
            sys.exit("No such review.")
        review = reviews[args.word]
        if not 1 <= args.number <= len(review["conflicts"]):
            sys.exit("No such conflict number.")
        store.write(store.ROOTS, {**roots.load(), **roots.decide(review, args.number - 1, args.decision == "same")})
    book = roots.load()
    for word, review in reviews.items():
        for i, c in enumerate(review["conflicts"], 1):
            state = book.get(f"{word}|{c['id']}", "open")
            print(f"{word} {i}: {c['id']} ({c['meaning']})\n  {c['match']} match: {c['root']} ({'; '.join(c['root_meanings'])}), "
                  f"used by {', '.join(c['root_words'])}\n  decision: {state}")
    if not reviews:
        print("No root conflicts.")


def main():
    parser = argparse.ArgumentParser(prog="autoetymon")
    sub = parser.add_subparsers(dest="command", required=True)
    boot = sub.add_parser("bootstrap")
    boot.add_argument("--count", type=int, default=200)
    week = sub.add_parser("weekly")
    week.add_argument("--force", action="store_true")
    week.add_argument("--commit", action="store_true")
    for name in ("pool", "site", "check", "models", "requeue"):
        sub.add_parser(name)
    for name in ("accept", "reject"):
        sub.add_parser(name).add_argument("proposal")
    redo = sub.add_parser("redo", help="rewrite queued words")
    redo.add_argument("--limit", type=int, default=16)
    drop = sub.add_parser("drop", help="remove words that no longer qualify")
    review = sub.add_parser("root", help="list root conflicts, or decide one")
    review.add_argument("decision", nargs="?", choices=["same", "different"])
    review.add_argument("word", nargs="?")
    review.add_argument("number", nargs="?", type=int, default=1)
    args = parser.parse_args()
    if args.command == "bootstrap":
        while need := args.count - len(store.entries(store.WORDS)):
            # Each chunk promotes on its own, so a crash keeps earlier words.
            number = len([r for r in store.read_all(store.RUNS) if r.startswith("bootstrap")]) + 1
            record = run.execute(f"bootstrap-{number:02d}", "bootstrap", min(need, 40))
            if not record["promoted"] or record["deferred"]:
                break
        publish.build()
    elif args.command == "weekly":
        weekly(args.force, args.commit)
    elif args.command == "pool":
        print(len(scout.build_pool()), "candidates")
    elif args.command == "site":
        print(len(publish.build()["words"]), "words")
    elif args.command == "check":
        problems = check()
        print(*problems or ["OK"], sep="\n")
        sys.exit(bool(problems))
    elif args.command == "root":
        root(args)
    elif args.command == "redo":
        words = store.read(store.REDO)[:args.limit] if store.REDO.exists() else []
        if words:
            number = len([r for r in store.read_all(store.RUNS) if r.startswith("redo")]) + 1
            record = run.execute(f"redo-{number:02d}", "redo", len(words), redo=words)
            print(record["score"], *record["problems"], sep="\n")
        publish.build()
    elif args.command == "drop":
        drop_words()
    elif args.command == "requeue":
        print(len(examiner.requeue(store.entries(store.WORDS), store.entries(store.SOURCES))), "words wait for a rewrite")
    elif args.command == "models":
        print(models.select())
    else:
        decide(args.proposal, args.command == "accept")


main()
