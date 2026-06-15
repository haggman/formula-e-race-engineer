<!-- TINYURL: https://tinyurl.com/FE-Hack-2 -->

# Build a Formula E Race Engineer

---

## STEP 0 — do this FIRST, before the instructor starts talking

**Solo or team?** Launching the lab gives you one shared project plus a set
of sign-ins — an **admin account** and **User-1…User-5**, all with the same
password and console URL.

- **Solo:** log in with any account and do everything in this guide yourself.
- **Team:** hand out User-1…User-5 to your teammates; the **team lead takes the
  admin account**. Everyone logs into the **same project**. The lead runs STEP 0
  once (below) — it builds the shared data plane (BigQuery, Firestore, Cloud Run)
  the whole project uses. Teammates **don't** rerun the install (it's redundant,
  and concurrent deploys can collide) — they set up their own Cloud Shell at
  **Welcome back**, just below. See **Working as a team** at the end for how to
  split the build itself.

> **WHERE:** your lab project's Google Cloud console → Cloud Shell (the `>_`
> icon, top right) → Open Terminal. Authorize if prompted.
> **WHAT — paste all five lines:**
> ```bash
> git clone https://github.com/haggman/formula-e-race-engineer.git
> cd formula-e-race-engineer
> source activate.sh
> bash setup/all.sh         # TEAM: only the lead runs this — builds the shared data plane
> source activate.sh        # set a couple of final env vars
> ```

That last command deploys your personal race-data plane (~10 minutes,
budget 20). **Don't watch it** — leave it running in this tab.

⏸ **STOP HERE. Eyes up front — the instructor takes it from here.**
When they send you back to this guide, pick up at **Welcome back** below.

---

## Welcome back

You just watched the finished product: an AI race engineer that watches a
live Formula E race, decides for itself when something deserves a radio
call, answers questions by reaching into live telemetry *and* race
history, and speaks over team radio. Today you build its brain.

The race is real: Berlin 2024, Round 10. The driver is real: car #13,
António Félix da Costa, who started P10 and won. The data is real: every
lap, every overtake, every attack-mode activation, 1.28 million telemetry
samples. The race replays through your project at up to 5× speed, and
your agent rides along.

**On a team?** If you're a member who didn't run STEP 0, set up your own
Cloud Shell now — home directories aren't shared, so everyone who writes or
runs code needs their own clone and venv. The lead already built the shared
data plane, so you skip the install:

> **WHERE:** Cloud Shell → Open Terminal
> **WHAT:**
> ```bash
> git clone https://github.com/haggman/formula-e-race-engineer.git
> cd formula-e-race-engineer
> source activate.sh        # builds your venv + env vars; deploys nothing
> ```
> Do **not** run `bash setup/all.sh` — that's the lead's once-per-project step.

First, confirm your Step-0 setup finished:

> **WHERE:** Cloud Shell, repo root (`cd ~/formula-e-race-engineer` if needed)
> **WHAT:**
> ```bash
> source activate.sh        # every new tab needs this — it's always the fix
> bash setup/verify.sh      # five checks; you want the GREEN LIGHT
> ```

If a check is ✗, it names the setup script to rerun. Indexes "still
building" just means wait a few minutes and re-verify.

With setup green, open the Cloud Shell Editor on the repo — this is your
home for the rest of the build:

> **WHERE:** Cloud Shell terminal, repo root
> **WHAT:**
> ```bash
> cloudshell workspace .        # opens the Cloud Shell Editor in the repo
> ```

## The map

![Architecture](docs/architecture.svg)

Read it left to right. The **Race Replay** column and the **Pit Wall**
column are GIVEN — deployed plumbing and a finished UI. The **Agent**
column is YOURS: one agent, built in place across six tiers — never
thrown away, and its instructions alone go through three generations.

| Piece | Where | What it does |
|---|---|---|
| Simulator | Cloud Run (`fe-simulator`) | Replays the race, publishing 1 Hz frames to Pub/Sub |
| State Writer | Cloud Run (`fe-state-writer`) | Pub/Sub → Firestore: the live "now" |
| Firestore | GCP | Current race state + event stream |
| BigQuery | GCP (`fe_race10`) | The recorded race + 10 seasons of career history |
| MCP Toolbox | Cloud Run (`fe-toolbox`) | 14 BigQuery tools your agent will call |
| Pit-wall frontend | **your Cloud Shell** | The UI, voice loop, and trigger system — given |
| `starter/race_engineer/` | your editor | **Your agent's home, start to finish** — Tier A creates `agent.py` here with `adk create`; the given chassis (config, the production prompt file, the live-state tools) is already inside, waiting |
| `solution/race_engineer/` | your editor | The answer key: same layout, file for file. The Tiers A–C shape of `agent.py` has its own key at `solution/scaffold/agent.py`. Stuck? Open the same filename and read. You learn more from shipping than from suffering. |

Your code runs in Cloud Shell on purpose: the part you iterate on has a
seconds-long edit loop. Change a prompt, restart, hear the difference.
The `AGENT_PACKAGE` env var selects which package the system runs (your
shell defaults to `starter.race_engineer`); every test tool prints which
package it loaded — check the banner if results confuse you.

**Names, two registers:** the pit wall displays driver SURNAMES (Da Costa,
Cassidy, Wehrlein), but the data — tool responses, BigQuery tables, test
output — speaks 3-letter codes (DAC, CAS, WEH). You'll see both;
they're the same people. `get_field_am_status` is the agent's code→car
directory.

**Before you write any code:** read [`HOW_IT_WORKS.md`](HOW_IT_WORKS.md)
— ten minutes on what a *frame* is, why there are two data worlds, what
makes the engineer decide to talk, and which files are yours versus
plumbing. It will save you an hour of reverse-engineering.

## Two minutes of Formula E

**The race:** Berlin E-Prix 2024 Round 10. 41 laps, ~48 minutes. Da Costa
(DAC, car 13, TAG Heuer Porsche) starts P10, carves to P3 by lap 5, and
wins. His main fights: Cassidy (CAS) — 11 position exchanges, the real
battle for the win — and Vergne (JEV), his grid neighbor. Two retirements
punctuate the story: Günther (car 7) on lap 10 and Fenestraz (car 23) on
lap 24.

**Attack Mode**, the strategic heart of Formula E:

- A fixed power boost (300 kW → 350 kW), earned by driving through an
  activation zone placed OFF the racing line (at Berlin: Turn 2) — taking
  it costs track position (think the other drivers on the inside of the curve, 
  and the attack mode lane running along the outside edge). When it's active, 
  the car's halo glows magenta; everyone can see it.
- Every driver must use exactly TWO activations per race. The total boost
  time is 240 seconds, split per a pre-armed "scenario": 1 = 60s+180s,
  2 = 120s+120s, 3 = 180s+60s.
- An ARMING is declared intent (which scenario); an ACTIVATION is the
  actual deployment. Drivers re-arm as strategy evolves — DAC armed 9
  times this race, most in the field.
- Once activated it runs its full duration. No early exit. The clock
  burns even under safety car. This is why it's worth an AI engineer:
  fixed-duration power committed against an unknown future.
- On lap 3 of this race, about half the field activates within seconds —
  watch your position tower light up orange. DAC deliberately holds back.
- The move of this race, laps 7–9: DAC deliberately hands back the lead
  to take his short 60s activation, drops to P3, and repasses with the
  boost still lit — a planned sacrifice. An engineer that calls it as it
  happens earns its seat.

**Energy:** every car finishes with exactly 100% of its budget consumed
(the data is normalized), so what matters is mid-race deltas versus the
field average — is DAC spending faster or slower than rivals right now?

## The two worlds (the architecture in one idea)

Every question your engineer answers draws on one or both of:

| World | Store | Latency | Example |
|---|---|---|---|
| **Now** | Firestore, via your frame tools | instant | "Who's behind us?" |
| **Then** | BigQuery, via MCP Toolbox | seconds | "What was our fastest lap?" |

The agent decides which world a question needs. The best questions span
both without the asker saying so — "how's our energy versus Cassidy?"
needs current state AND consumption history, fused. That orchestration is
what you're building, and it's the whole reason this hackathon exists.

One rule that makes the demo honest: the agent is *time-honest*. History
tools only return events up to the replay's current moment. Ask about lap
20 while the race is on lap 8 and your engineer doesn't know yet.

## Gemini Code Assist is sitting right there

The Cloud Shell Editor has Gemini Code Assist built in — use it.
Highlight the worked example and ask "explain how this tool reads the
race frame"; ask it to draft a docstring; ask why a type hint matters to
ADK.

One warning: Code Assist may suggest **ADK 2.0** APIs (GA since May 2026
— graph Workflow Runtime, new callback model). This lab is pinned to
**ADK 1.x**. If a suggestion or a doc page mentions *Workflow Runtime*,
*graphs*, or a *Task API*, you're reading 2.0 — back out. The worked
example in `starter/race_engineer/tools/frame_tools.py` is ground truth
for the patterns this repo uses.

## Learn ADK fast (curated, 1.x-safe)

- Python quickstart (LlmAgent, runners):
  https://google.github.io/adk-docs/get-started/python/
- Function tools — plain Python functions; the docstring and type hints
  ARE the API the model sees:
  https://google.github.io/adk-docs/tools-custom/function-tools/
- Custom tools overview: https://google.github.io/adk-docs/tools-custom/
- API reference: https://google.github.io/adk-docs/api-reference/python/
  — it now defaults to 2.0.0; trust the repo's worked example when they
  disagree.
- MCP Toolbox: https://mcp-toolbox.dev/documentation/introduction/ — our
  server runs v1.3.0 and the current docs describe the newer v2 config
  format, so when you touch `toolbox/tools.yaml`, copy the shape of the
  EXISTING tools in the file, not the docs.

---

# The build — six tiers, one agent, never thrown away

You build ONE agent, in the production folder, from the first command to
the pit wall. Tiers A–C run fast in `adk web`, and every one ends with
your agent failing in a new, instructive way; Tier D adopts the given
plumbing that's been sitting in your folder all along and lights the
wall; E–F make the engineer yours. Along the way your instructions go
through **three generations**: Gen 1, your own words, inline, at Tier A;
Gen 2, the hardened production prompt you link in at Tier D — after
you've watched your agent earn every rule in it; Gen 3, your voice on
top, at Tier E. Budgets: A ~15 / B ~20 / C ~15 / D ~25 / E ~30 / F
overflow — about 75 minutes from nothing to the pit wall. Each tier
follows the same scaffold: open this → do this → run this → what just
happened (and why that's the point).

## Tier A — Build your agent (~15 min)

**Open:** a terminal. Your agent doesn't exist yet — but its home does.

**Your challenge:** create your agent inside the production folder, around
the plumbing that's already waiting for it.

> **WHERE:** Cloud Shell, repo root (`formula-e-race-engineer`), activated (`source activate.sh`)
> **WHAT:**
> ```bash
> adk create starter/race_engineer --model gemini-3.5-flash \
>     --project "$PROJECT_ID" --region global
> # ADK will ask: "Non-empty folder already exist ... Override existing
> # content? [y/N]" — say y. The folder isn't empty because your given
> # chassis (config, the production prompt file, the live-state tools) is
> # already in it. ADK adds its three files alongside and touches nothing
> # else.
> ```

Look at `starter/race_engineer/agent.py` — what you got is a `root_agent`
with a model, a name, a description, and an instruction. Four fields.
That is the entire anatomy of an ADK agent, and **this file is the one
you'll grow all day**: every tier between here and the pit wall is an
edit to it. (`__init__.py` and `.env` came along too; the rest of the
folder — `config.py`, `prompts.py`, `snapshot.py`, `tools/` — is the
given chassis. Leave it alone until Tier D; it'll be ready when you are.)

Two edits:

1. Rename the agent: `name="race_engineer"`.
2. **Generation 1 of your instructions** — write them straight into the
   `instruction=`. A string of your choosing. Some elements you should 
   likely lean into: a Formula E race engineer for Antonio Félix da
   Costa, car 13, TAG Heuer Porsche, Berlin E-Prix 2024 Round 10
   (Tempelhof, 41 laps) — concise and concrete, like a real engineer on
   the radio. Your words, though using Gemini to help you create the instructions might be a good idea.

**Test it:**

> **WHERE:** Cloud Shell, repo root, activated
> **WHAT:**
> ```bash
> adk web starter --allow_origins "*"
> # open the URL it prints to view the ADK test UI
> ```

Ask these three, in this order:

1. *"Who won this race, and where did we finish?"*
2. *"What lap did we take our first attack mode, and which scenario did
   we arm?"*
3. *"What was Cassidy's energy consumption percentage on lap 7?"*

**What just happened (and why that's the point):** the first answer is
probably RIGHT — this race is famous and the model's training data knows
the headline. The other two are confident fiction: the real first
activation is the famous laps 7–9 move, the real scenario splits are
60+180 / 120+120 / 180+60 seconds, and no model on earth knows Cassidy's
lap-7 energy to a decimal. Now notice the delivery: identical. Same
confidence, same radio voice, true and invented indistinguishable. An
ungrounded model is a podcast, not an instrument.

**Done looks like:** your agent answering fluently in `adk web` — and you
unable to say which answers were real without checking.

**Checkpoint demo:** the side-by-side — one true headline, one invented
telemetry readout, same straight face.

## Tier B — Ground it: one tool, the whole lesson (~20 min)

**Open:** `starter/race_engineer/agent.py` — the same file.

**Your challenge:** write ONE tool from a blank line, and watch what it
unlocks. Here's the loop you're building: the driver or pit wall asks a
question → Gemini writes a SQL `SELECT` to answer it → it hands that query
to *your function* → your function runs it through the BigQuery client
library and returns the rows → Gemini reads them back as an answer. Your
tool is the seam where the model's own SQL actually executes against the
recorded race.

In ADK a tool is just a plain Python function, and **the docstring is the
API**: Gemini reads it to decide when to call your tool and — critically —
what SQL to write. It has never seen this dataset. The only way it knows
the tables exist is your docstring naming them. You are not writing
documentation; you are writing the one reference the model gets.

Your `execute_race_sql(sql: str) -> dict` should:

- carry a docstring that names the dataset (`fe_race10`) and its tables
  (`drivers, startgrid, laps, attack, energy_per_lap,
  racecontrol_classified, event_stream, telemetry, top_speed_per_lap,
  career_driver, career_race`) — that's what lets the model write its
  first query without guessing,
- refuse anything that isn't a `SELECT`,
- run the query with `google.cloud.bigquery` (project from
  `GOOGLE_CLOUD_PROJECT`, already in your env) capped at ~100 rows,
- return rows as a list of dicts — and return errors as
  `{"error": str(e)}` instead of raising, so the model can read the
  failure and fix its own SQL.

Register it: `tools=[execute_race_sql]` on your `root_agent`. The
complete reference is `solution/scaffold/agent.py`.

**Test it** (restart `adk web starter --allow_origins "*"`, same place):

1. *"What was our fastest lap of the race — lap number and time? We're
   car 13."* — watch the tool calls print: it discovers the schema by
   itself, then queries. Correct answer, seconds.
2. *"What was our top speed on our fastest lap?"* — watch closely. It
   hits a column that reads 0, gets suspicious, and recovers through
   `top_speed_per_lap`. Real data lies; the schema won't tell you.
3. *"Who is directly behind us right now?"*

**What just happened:** question 3 came back confident, named a real
driver, even gave a gap — and it read the FINAL LAP. BigQuery holds the
whole recorded 2024 race; your agent has no concept of *now*, so "right
now" silently means "at the end." Grounded is not the same as honest
about time. Keep that wound open — Tier D heals it.

One more thing — ask it this, exactly: *"How many times did we overtake
Vergne? We're car 13, he's car 25."* The answer will be confident,
specific, and wrong — a small masterpiece of grounded-and-wrong. Keep it
on your screen; in Tier C you'll ask the very same question again and
watch a curated tool get it right.

You'll likely receive an answer like:

  `Copy, Antonio. Just the once.`

  `We started behind him—you in P10, Vergne in P9—but you got past him on the opening lap. After Lap 1, you stayed ahead for the rest of the race; he never got back in front of us at any of the timing loops. Nice job out there.`

**Why it's wrong (before you move on):** look closely at how it got there.
It didn't invent a number — it answered a slightly *different* question.
"How many times did we overtake Vergne" quietly became "was car 13 ahead
of car 25 at the end of each lap," it diffed lap-end positions, found one
flip, and reported "just the once." But an overtake isn't a lap-boundary
position change: cars trade places mid-lap, sometimes several times, and
can swap back before any timing loop sees it. Lap-end snapshots are blind
to all of that. The race *does* have a table of real on-track passes
(`event_stream`) — but its overtake rows hide a quirk your raw SQL can't
know about, so the model glances at them, sees something that doesn't line
up with the tidy lap math, and trusts the lap math instead. That's the
dangerous failure: not a wild guess, but careful reasoning over real data
that answers the wrong question with total confidence. In Tier C you'll 
ask the identical question and watch a single curated-tool
call return the *complete* count — and see just how badly the lap-math
undercounted. That gap is the entire case for curated tools, in one
question.

**Done looks like:** grounded answers with visible tool chains — plus a
healthy new distrust of the phrase "right now."

**Checkpoint demo:** the fastest lap and the top-speed recovery, tool
calls printing live.

## Tier C — Curate it: wire the Toolbox (~15 min)

### Before you wire it: what you're actually wiring

Stop and look at what you just built in Tier B. To answer questions, you
gave the model *one* tool and made it do all the work — write the SQL,
get it right, recover from its own mistakes. That works, but think about
the other direction: a real race engineer wants *sharp* tools —
`get_lap_history`, `get_energy_curve`, `get_overtakes_involving` — each
with its own tuned query and a description precise enough that the model
picks the right one every time. Hand-write fourteen `execute_race_sql`-
shaped functions, each with its docstring, its guard, its error
handling? There goes your afternoon.

This is the problem **MCP** solves. MCP (Model Context Protocol) is an
open standard for how an agent talks to a tool server — one wire format,
so any MCP-speaking agent can use any MCP server without bespoke glue
code. It's the protocol, not the tools.

The tools themselves come from **Google's MCP Toolbox for Databases**: an
open-source MCP server where each tool is defined as a few lines of YAML
config — a name, a description, and the SQL — instead of a hand-written
Python function. Same idea you met in Tier B (the description is still
what the model reads to choose the tool), but now it's *config, not
code*: fourteen tools become a YAML file, not an afternoon. Toolbox runs
as its own service; in this repo it's deployed to Cloud Run as
`fe-toolbox` by `setup/all.sh`. Docs, if you want them later:
https://mcp-toolbox.dev/

So here's the wire you're about to complete: right now the UI is
`adk web`. It sends your question to your agent (the tier you're
building). Your agent — through the `ToolboxToolset` you're about to add
— messages the running `fe-toolbox` server over MCP, which executes the
tool's SQL against BigQuery and sends the rows back. (At Tier D the UI
becomes the pit wall instead of `adk web`, but the agent → Toolbox link
is exactly the same one you're wiring now.)

**Take a look before you wire it:**

> **WHERE:** your editor
> **WHAT:** open `toolbox/tools.yaml`

First, glance at the simplest tool in the file — the SQL escape hatch, `execute_sql_bq`.
It's the Toolbox version of exactly what you wrote in Tier B: a tool that
runs model-written SQL. Notice how little there is to it — a `kind`, a
`source`, a description. That's your whole Tier B function, as config.

Now the real lesson — find `get_lap_history` and read it top to bottom:

- **`kind: bigquery-sql` and `source:`** — this tool runs SQL against the
  BigQuery source defined up in the `sources:` block (the `fe_race10`
  dataset). That `source` is the equivalent of the BigQuery client you
  set up by hand in your function.
- **`description:`** — *this is the docstring lesson again.* It's the
  text the model reads to decide when to reach for this tool over the
  other thirteen. Same job your Tier B docstring did; different home.
- **`parameters:`** — each one has a name, a type, and its own
  description. The model fills these in, and Toolbox binds them safely
  into the query — no string-mashing, no injection.
- **`statement:`** — the actual SQL, with the parameters dropped in by
  name. Tuned once, by a human, so the model never has to get this query
  right on its own.

That's the whole pattern: source + description + parameters + statement.
The other thirteen tools are variations on it — `get_overtakes_involving`
is worth a look once you've finished Tier C. Browse as much as you like;
you don't edit this file to wire it in (that's the next step), but seeing
what a curated tool is made of is the point of the detour.

**Open:** `starter/race_engineer/agent.py` — still the same file.

**Your challenge:** one construction — a `ToolboxToolset` pointing at
your deployed fe-toolbox — and your agent gains 14 curated BigQuery
tools: lap history, energy curves, overtakes, race control, career
stats, plus schema discovery and a SQL escape hatch.

```python
from google.adk.tools.toolbox_toolset import ToolboxToolset
```

Read `TOOLBOX_URL` from the environment and **fail fast** if it's
missing (raise a `RuntimeError` telling the user to `source activate.sh`
— a None URL must not survive to become a cryptic connection error
later). Then:

```python
toolbox_tools = ToolboxToolset(
    server_url=TOOLBOX_URL.rstrip("/"),
    toolset_name="race-engineer",
)
```

Construction is lazy — no network at import time. Put `toolbox_tools` in
your tools list, and **retire `execute_race_sql`** from it. Unlike your
raw tool, this wiring is permanent: the ToolboxToolset you just
constructed rides this same file all the way to the pit wall. Your
prototype is superseded; your escape hatch survives *inside* the toolbox
as `execute_sql_bq` — now wearing the data-semantics warnings your raw
tool proved necessary.

**Test it** (restart `adk web starter --allow_origins "*"`):

1. *"How many times did we overtake Vergne? We're car 13, he's car 25."*
   — the question from the Tier B set-piece, now answered through
   `get_overtakes_involving`. That curated tool exists because the raw
   `event_stream` carries the subject's GRID POSITION in `car_number` —
   a trap your Tier B agent fell straight into while explaining away the
   contradicting rows as "telemetry glitches." Curated tools encode the
   semantics the schema can't tell you. That is the whole argument for
   them, demonstrated.
2. *"Who is directly behind us right now?"* — still the final lap.
   Curation fixed correctness on history. It cannot invent a live feed.

**Done looks like:** the Vergne question answered correctly, fast, in
one tool call.

**Checkpoint demo:** same question, Tier B answer vs Tier C answer, side
by side.

## Tier D — Adopt the production parts: go live (~25 min)

**Open:** the same `agent.py` — plus, finally, the rest of your folder.

Your agent has been living next to its production chassis all day. Three
moves, and the first one is reading:

1. **Read `tools/frame_tools.py`.** It is COMPLETE and it is the best
   ADK reading in the repo: four live-state tools against Firestore.
   Read `get_current_state` top to bottom first — every mechanic you
   used in Tier B, commented. Then the `AgentEvent` docstring: the
   repo's best bug story (the model once stole a replay-clock timestamp
   and queried the future — the same future-leak you met in Tier B,
   caught and caged). Then the clock bridge: `race_wall_time_ns` is the
   ONLY valid "up to now" value the BigQuery tools accept.
2. **Register the frame tools** — the same move you made for your SQL
   tool in Tier B, four tools at once:

   ```python
   from starter.race_engineer.tools.frame_tools import (
       get_current_state,
       get_recent_events,
       get_events_in_range,
       get_field_am_status,
   )
   ```

   and add all four to your `tools` list, alongside the ToolboxToolset
   you wired in Tier C.
3. **Generation 2 of your instructions** — link the production prompt:

   ```python
   from starter.race_engineer.prompts import (
       ROOT_AGENT_DESCRIPTION,
       ROOT_AGENT_INSTRUCTION,
   )
   ```

   and point `description=` and `instruction=` at them, retiring your
   inline Gen 1. Before you make the swap, read what you're adopting:
   the DATA DISCIPLINE and HONESTY sections of `prompts.py`. Every rule
   in them is a fix for a lie you personally watched this week — the
   invented telemetry, the time-dishonest "right now," the explanation
   your agent made up for data it couldn't reconcile. (Generation 3 —
   the voice — is Tier E, and it goes in the same file you just linked.)

**Verify, then light the wall.** One new thing at Tier D: your frame tools
read the *live* race from Firestore, and Firestore only has a "now" while
the simulator is actively running. Tiers A–C never needed this — they read
BigQuery history, which is always there. So before you test the live
tools, start a fresh race and give it a moment to spin up. (A ✗ from
`test_frame_tools.py --live` almost always means the race isn't running,
not that your code is wrong.)

> **WHERE:** Cloud Shell, repo root, activated
> **WHAT:**
> ```bash
> export SIM_URL="${SIM_URL:-$(gcloud run services describe fe-simulator --region "$REGION" --format='value(status.url)')}"
> curl -s -X POST "$SIM_URL/speed" -H 'Content-Type: application/json' -d '{"multiplier": 2}' >/dev/null
> curl -s -X POST "$SIM_URL/restart" >/dev/null && sleep 30   # let a few laps build
> python scripts/test_frame_tools.py --live   # given tools vs live replay — all ✓
> python scripts/agent_chat.py
> ```
> Ask: *"Who is directly behind us right now?"* — your first TRUE now.
> Then: *"Compare our pace to Wehrlein over the last 5 laps."* (the money
> question — watch it call `get_current_state` for "now", bridge the
> clock, then query history)

> **WHERE:** Cloud Shell, repo root (any tab — it sources activate.sh itself)
> **WHAT:**
> ```bash
> bash demo.sh
> # click the URL uvicorn prints (or Web Preview → port 8080)
> # click 🔇 to enable audio; RESTART on the SIM bar; 2× is a good build speed
> ```

**What just happened:** two worlds, one agent — YOUR agent, the same
file from minute one. The frame tools are the live "now" (Firestore);
the toolbox is the recorded "then" (BigQuery); `race_wall_time_ns` is
the bridge between their clocks. Every lie from Tiers A–C now has a
named fix you can point at, and nothing you built today got thrown away.

**Done looks like:** the now-question answered truthfully, the Wehrlein
fusion working, and the pit wall lit.

**Checkpoint demo:** *"Who is directly behind us right now?"* at the pit
wall — compare it to what Tier B said.

## Tier E — Persona: make it sound like a race engineer (~30 min)

**Open this file:** `starter/race_engineer/prompts.py` — the `_VOICE` and
`_CALL_TYPES` sections. Everything else is GIVEN and marked so.

**Your challenge:** as shipped, your agent talks like a database. Write
the voice (second person to Antonio, 6–8 second calls, concrete
instructions or none, no markdown, no cheerleading), then the three call
templates: event reaction, end-of-lap summary, driver Q&A.

**What you need to know first:**

- The TODO comments above each section are your spec — they list every
  rule the reference enforces.
- The GIVEN sections (TTS normalization, data discipline, doctrine,
  honesty) are hard-won; read them, don't rewrite them.
- One warning from the build: example phrases you write become the
  model's vocabulary — they WILL come back out of the speaker. Choose
  examples you'd be happy to hear on stage.

**Done looks like:** the engineer sounds like a person you'd trust on
the radio, out loud.

> **WHERE:** Cloud Shell, repo root (any tab — it sources activate.sh itself)
> **WHAT:**
> ```bash
> bash demo.sh
> # click the URL uvicorn prints (or Web Preview → port 8080)
> # click 🔇 to enable audio (the click unlocks it); RESTART on the SIM
> # bar; 2× is a good build speed
> ```

**Checkpoint demo:** lap 3. Half the field takes attack mode, your
scorer fires, and your engineer — in YOUR voice — explains it out loud.
Then hold SPACE and ask a question with your actual voice. That's the
moment.

## Tier F — Make the engineer yours (overflow / team stretch)

**Open this file:** `shared/scorer.py` (the weights table at the top) —
plus `toolbox/tools.yaml` for the missing-tool challenge.

**Your challenge(s),** in rising ambition:

- **Tune the dials:** every weight is a named constant — overtake
  urgency, AM cluster threshold, race-control severities — plus the
  loop's debounce and must-say gap. Make your engineer chattier, calmer,
  more paranoid about rivals.
- **Build the arming rule:** the scorer doesn't react to ARMING events
  at all — strategic intent ("Cassidy just armed scenario 3 — he's going
  long") is invisible to it today. The data is there (`get_am_armings`,
  and arming events flow through the event stream). Write the rule, pick
  its weight, decide if it's must-say.
- **Add the missing tool:** the toolbox has no name → car-number lookup,
  so the prompt steers the model around it. Add a curated
  `lookup_driver` to `toolbox/tools.yaml` — copy the shape of an
  existing tool: `drivers` JOIN `startgrid`, matching
  `UPPER(driver_last_name)` OR `driver_short_name`. Redeploy with
  `bash setup/3_deploy_toolbox.sh`, then trim the name-steering from the
  prompt and watch the tool chains get shorter. Heads-up:
  `setup/verify.sh` expects exactly 14 tools, so your 15th flags ✗ there
  — expected, not broken.

**What you need to know first:** the trigger system is given and
pre-tuned. A deterministic scorer decides WHEN the engineer speaks; the
model only decides WHAT to say. The scorer is pure (no I/O, no clocks);
the loop in the frontend owns debounce and scheduling. HOW_IT_WORKS.md
has the full picture.

**Done looks like:** your tuned engineer's judgment, visible in the
negative space — what it now speaks on, and what it stays quiet about.

> **WHERE:** Cloud Shell, repo root, activated
> **WHAT:**
> ```bash
> python scripts/local_test.py --duration 380 --verbose
> # --verbose shows suppressed and below-threshold moments — the
> # negative space your tuning controls
> ```

**Checkpoint demo:** a trigger YOU created (or re-weighted) firing live.

## Working as a team

Three lanes, three test scripts, one agent:

| Lane | You own | Validator | Needs first |
|---|---|---|---|
| **Spine** (A–D) | `starter/race_engineer/agent.py` — one file, four tiers | `adk web starter --allow_origins "*"`, then `python scripts/agent_chat.py` | setup green |
| **Persona** (E) | `prompts.py` — DRAFT during A–C (read the GIVEN sections, write your `_VOICE` and `_CALL_TYPES` against the TODO(E) specs); your words go LIVE the moment the spine links the production prompt | `bash demo.sh` | spine reaches Tier D (to hear it) |
| **Triggers** (F) | scorer weights + the arming rule | `python scripts/local_test.py --verbose` | the spine's `adk create` — the first three minutes |

The spine is deliberately serial — its tiers motivate each other — so on
a team, ONE person drives it while the others draft Persona, tune
Triggers, and read `HOW_IT_WORKS.md` + `frame_tools.py` between turns.
Swap the driver at each tier if you like; every tier is a clean handoff
point.

**Integration ritual** (10 minutes, mid-afternoon): spine reaches Tier D
→ one fused question in `agent_chat.py` (the Wehrlein pace comparison) →
`bash demo.sh` and let it talk through lap 3 in the Persona lane's voice.
Three passes = your lanes merged.

## Question bank (for your demos)

| Ask | World | What it proves |
|---|---|---|
| "Who's directly behind us, and does he have attack mode left?" | Now | instant Firestore state |
| "What's the field looking like at the front?" | Now | full-field awareness |
| "What was our fastest lap?" | Then | BigQuery research |
| "Any race control messages I should know about?" | Then | event history |
| "Who's driving car 94, and how's his race going?" | Then | identity + career fusion |
| "How's our energy versus Cassidy — gaining or losing?" | Both | the money question: live state + consumption history, fused |
| "Compare our pace to Wehrlein over the last 5 laps." | Both | clock bridge + history |
| "Should we take our second attack mode now, or wait?" | Both | scenario judgment |
| "How many times did we overtake Vergne? We're car 13, he's car 25." | Then | **the set-piece**: a Tier B agent answers this wrong with a straight face (raw SQL meets the grid-ID trap); Tier C answers it right. Ask both and compare. |
| "Who won this race?" | Training data | the Tier A lesson — it knows headlines, it invents telemetry. (Post-Tier-D, the production prompt is time-honest about it.) |
| "What's the weather looking like?" | Neither | **the honesty test** — the right answer is a clean refusal. No tool has weather; an engineer that admits what it doesn't know is the one you trust on what it does. |

## When things go sideways

**First move for any setup/deploy hiccup: just run that step again.** The
`setup/` scripts are built to be safely re-runnable — they replace tables,
re-use existing resources, and absorb the propagation/transient errors that a
fresh cloud project throws on the first try. A flaky `code 13`, a "retry N/6"
line, or a step that died mid-deploy is almost always cleared by re-running
the same script before you go digging in logs.

| Symptom | Likely cause | Fix |
|---|---|---|
| `adk web` lists `starter`, not `race_engineer` | It scans one level down | Run `adk web starter --allow_origins "*"` from the repo root |
| `agent_chat`/`local_test`: ImportError on `...race_engineer.agent` | Your agent doesn't exist until Tier A's `adk create` | It's the first command of the build |
| Ran `demo.sh` before Tier D | It runs — but with Gen 1 prompts and no frame tools, it sounds wrong | Not broken; come back after the Tier D adoption |
| Your SQL tool fails on `GOOGLE_CLOUD_PROJECT` | New tab, not activated | `source activate.sh`, restart `adk web starter --allow_origins "*"` |
| Script complains about env/venv | New tab, not activated | `source activate.sh` |
| EVERYTHING on the local pit wall 503s | Cloud Shell session recycled; your exports are gone | Relaunch with `bash demo.sh` — it re-sources everything itself |
| Tower empty, no state | Sim not publishing / fresh reset | RESTART on the SIM bar |
| Calls dropped, log mentions limit | Tool-budget ceiling did its job | Fine in moderation; if constant, your prompt is sending the agent wandering |
| Q&A answers feel stale or reference the previous race | Long Q&A session | RESTART the sim — the session rotates with the race |
| Agent answers feel stale at 5× | The world moves while it thinks | Build at 2×; savor at 1× |
| No audio | Browser autoplay policy | Click the 🔇 toggle — the click is the unlock |
| Engineer invents a driver name | It shouldn't — the HONESTY section forbids it | If you removed that section, put it back |
| Totally stuck | — | Same filename in `solution/` — that's what it's for |

## Finished early?

Open **BONUS.md** — a board of additive tickets (voice picker, tool-call
observability panel, post-race debrief, deploying YOUR agent to a public
URL), sized S/M/L. Nothing on it can break what you already demo.

Now go build. Antonio's waiting on the radio.
