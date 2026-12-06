# grok-bot-fleet

An owner-run team of single-job [Grok Bot](https://x.ai) agents for a household and a family real estate business. About 25 bots. One Chief of Staff coordinates them.

Grok Bot is xAI's product. Each bot has a job, its own chat, and a profile of lasting rules. A skill is how to do a task. A routine runs that skill on a schedule, or when an event arrives. In this fleet the primary bot is the Chief of Staff.

The people are the owner, the partner (a real estate agent), and the kids. Rows marked example are fake. Keep real names, addresses, numbers, and logins out of any copy of these files.

## How the lanes fit

```mermaid
flowchart TD
  owner["the owner"] --> cos["Chief of Staff"]

  subgraph re_lane ["Real estate"]
    lead["lead-desk"]
    literature["literature"]
    listing["listing-site"]
    gbp["business-profile"]
    mail["work-mail"]
    cma["comparables"]
    staging["virtual-staging"]
    sqc["staging-qc"]
  end

  subgraph hh_lane ["Household"]
    books["books"]
    coverage["coverage"]
    returns["returns"]
    learning["learning-lab"]
    story["storyteller"]
    storyplan["story-plan"]
    optout["opt-out"]
    phone["phone-bill"]
    spam["spam-scrub"]
    deals["deal-hunter"]
    video["family-video"]
    genrec["genealogy-records"]
    gennar["genealogy-notes"]
    tree["family-tree-site"]
  end

  subgraph pe_lane ["Personal"]
    msg_a["calm-message-a"]
    msg_b["calm-message-b"]
  end

  cos --> lead
  cos --> literature
  cos --> listing
  cos --> gbp
  cos --> mail
  cos --> cma
  cos --> staging
  cos --> sqc
  cos --> books
  cos --> coverage
  cos --> returns
  cos --> learning
  cos --> story
  cos --> storyplan
  cos --> optout
  cos --> phone
  cos --> spam
  cos --> deals
  cos --> video
  cos --> genrec
  cos --> gennar
  cos --> tree
  cos --> msg_a
  cos --> msg_b
```

Jobs are in `roster.md`. The Chief of Staff delegates, checks every handoff, and owns deploys and the roster.

## Why one job per bot

One bot that does the books, the leads, and the bedtime story has one memory and one conversation. A lead rule leaks into a family task. The chat fills up with the bot re-explaining itself. When a run fails, it is hard to see which job failed.

One job per bot keeps the work separable:

- The profile stays short. A correction written today is still the rule on the next run.
- A routine touches one job. A bad run stays inside that job.
- Usage is visible per bot and per routine. The Sunday audit can see a routine that runs too often.
- The Chief of Staff checks the handoff. The bot that wrote the draft does not pass that draft on its own.
- Skills are shared. The QC gate is one skill. The job still has one owner.

The bots share a computer. One owner for deploys stops two bots from writing the same site.

## Use this as a template

1. Create one bot per row in `roster.md`. In the first message, give it that one job and the rules in `house-rules.md`, and ask it to remember them.
2. Make the Chief of Staff the primary bot. It delegates, checks every handoff, and owns deploys and the roster.
3. Paste one prompt from `routines/` into the bot that owns that job. Set the schedule or the event in the owner's local zone. Run Test with the example data in the prompt.
4. Save `skills/qc-gate-template.md` as a private skill. The producing bot runs it, then the Chief of Staff runs it again, before delivery.
5. Copy `scripts/` to the machine that keeps the logs. Point the watcher at a filled-in copy of `schedule.example.yaml`. Leave real names and account details out of the files.

## Layout

- `roster.md` — the bots and their jobs
- `house-rules.md` — standing rules
- `routines/` — four example routine prompts
- `skills/qc-gate-template.md` — pre-delivery check
- `toolbox.md` — recommended free command-line tools
- `lessons.md` — failures that became rules
- `scripts/` — heartbeat log, watcher, and ledger check

## Scripts

Python 3. The scripts use the standard library, plus PyYAML for the schedule file. pytest runs the tests.

```bash
pip install -r requirements.txt
pytest
python3 scripts/ledger_check.py scripts/ledger.example.json
python3 scripts/heartbeat_watch.py --log scripts/heartbeats.example.log --schedule scripts/schedule.example.yaml --now 2026-12-07T20:00:00-05:00
```

Both example commands print `ok`. The example offset `-05:00` stands in for the owner's local offset. It is not a place.
