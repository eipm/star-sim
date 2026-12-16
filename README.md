# star-sim — Hamilton STAR digital twin

A simulated Hamilton STARlet or STAR built on [PyLabRobot](https://docs.pylabrobot.org).
Set `ROBOT_MODEL=STAR` in `.env` for a full-size STAR; the default is STARLET.
The same protocol can run against a **simulated** robot (ChatterBox backend +
browser visualizer) or the **physical** Hamilton STAR.
Built as a safe testbed for AI-directed liquid-handling experiments.

## Why

- Develop and validate protocols with **no robot and no risk** — overfills, missing tips, and empty-well aspirations surface in software, not on hardware.
  - For example, final volumes and concentrations are automatically calculated (not guess-timated by an LLM), enabling the validation of procedural results.
- Natural language interface for developing a sequence of experimental operations.
- Deploys directly to simulation backend or physical Hamilton at the press of a button.

## Install

Requires Python 3.11+ (tested on 3.14). Install into a virtualenv:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

If your system Python is older (macOS ships 3.9), let [uv](https://docs.astral.sh/uv/)
fetch a newer one:

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Then create a `.env` at the repo root with an API key for the model provider
you'll use (`cp .env.example .env` gives you a template to fill in). The default
model is Nemotron via OpenRouter:

```bash
OPENROUTER_API_KEY=...
# or ANTHROPIC_API_KEY / GROQ_API_KEY / MOONSHOT_API_KEY / OPENAI_API_KEY
```

To use an OpenAI-compatible gateway (e.g. a LiteLLM proxy), set all three of these
and choose **LLM gateway** in the model picker:

```bash
LLM_GATEWAY_BASE_URL=https://your-gateway.example.org
LLM_GATEWAY_API_KEY=...
LLM_GATEWAY_MODEL=...   # a model name the gateway offers; it must support tool calling
```

## Run

```bash
# Launches the app on port 8000 and opens a browser
.venv/bin/python app.py
```

## Test

```bash
.venv/bin/python -m pytest
```

## Layout

```
star_sim/
  deck.py         build_deck(model) -> deck + named resource handles
  lab.py          make_liquid_handler(use_hardware) -> sim or STAR backend
  env.py          observe() -> current machine state, useful for agent entry points
  channels.py     well selectors + schedule() -> the 8-channel head's geometry rules
  primitives.py   transfer() and mix(), the two operations the agent composes
  plate_map.py    PlateMap -> tracks compounds and concentrations
  tip_manager.py  TipManager -> per-tip allocation from the rack
agent.py      Tool schemas, system prompt, dispatch, and wrappers for the
              Anthropic and OpenAI-compatible APIs
app.py        Uvicorn app, provides browser-based interface
render.py     Deck geometry, per-step frame capture, and HTML rendering
tests/        pytest suite
_samples/     real Hamilton Venus method exports, for reference only
```

Wells are addressed directly: `"B3"`, a range `"A1:H1"`, or a list. Because the
8 channels sit on a fixed pitch, a transfer stays within its row and one movement
covers one column — `star_sim/channels.py` turns any well list into the sequence
of movements the machine would really make. See `CLAUDE.md` for the details.

## TODO
- Branching experimental designs
- Dynamic and easily configurable deck layouts (potential interop with existing Hamilton software tools?)
- Full documentation
- Advanced LLM model picker and configuration
- Long-term planning
- Multi-agent experimental validation
- Facile deployment onto in-unit Hamilton PC
- Worklist export (Venus-readable CSV/xlsx) — see `CLAUDE.md`
- HARD BENCHMARK FOR GOOD HAMILTON EXPERIMENTS

### Issues
- propose_prime can sometimes suggest "0 ul/well" volumes in anticipation of future liquid movement
- deck mouse hover info doesn't indicate cell density
- combining compounds results in a very white coloring scheme due to the math
- putting something into media causes the media tag to disappear..? including even media+media
- agent.py contains terminal-based deadcode
- weaker models such as gpt-oss:120b may produce tool calls with zero explanation