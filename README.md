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

## Running on the physical STAR

Verified on a 54-track Microlab STAR (8 channels, iSWAP, CoRe 96 head, autoload),
driven from the Hamilton PC that runs Venus.

### Why WSL on the Hamilton PC

On a Venus PC the STAR (USB `08af:8000`) is bound to Hamilton's own driver, which
PyLabRobot's libusb backend cannot see; that is the `USB device not found` error.
Rather than replacing the driver (which stops Venus from working),
[usbipd-win](https://github.com/dorssel/usbipd-win) lends the robot to a WSL2
Linux environment while you use it and returns it afterwards. Hamilton's driver
is never removed, and unplugging the USB cable always gives the robot back to
Windows.

Only one program can drive the robot at a time: **close Venus before attaching,
and detach before using Venus again.**

On a Mac or Linux machine wired straight to the robot none of this is needed:
install `pylabrobot[usb]` (below) and, on Linux, add the udev rule.

### One-time setup

In an **administrator** Command Prompt on the Hamilton PC (needs virtualization
enabled and a reboot):

```
wsl --install -d Ubuntu
winget install --exact dorssel.usbipd-win
usbipd list                      :: note the BUSID of 08af:8000 "Microlab STAR"
usbipd bind --busid <BUSID>
```

Bind only the STAR; leave other Hamilton devices (e.g. a heater shaker,
`08af:8002`) alone. If `usbipd` warns about an unknown USB filter (endpoint
security software), the plain `bind` above may still work, as it did here; ask
IT before reaching for `bind --force`.

Then in Ubuntu, clone into the Linux home folder (not under `/mnt/c`, which is
slow and mangles line endings) and install with the USB extras:

```bash
cd ~
git clone https://github.com/eipm/star-sim.git && cd star-sim
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt "pylabrobot[usb]"
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="08af", MODE="0666"' | sudo tee /etc/udev/rules.d/99-hamilton.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
cp .env.example .env             # then add an API key and set ROBOT_MODEL=STAR
```

`ROBOT_MODEL` must match the robot. Hardware mode checks it against the size the
firmware reports and refuses to start, before anything moves, if they differ.

### Each session

```
usbipd attach --wsl --busid <BUSID>     :: admin Command Prompt, Venus closed
```

```bash
cd ~/star-sim
.venv/bin/python scripts/star_check.py probe     # reads robot state; nothing moves
.venv/bin/python scripts/star_check.py connect   # initialises: channels lift, arms park
.venv/bin/python scripts/star_check.py align     # channels hover over tips, then each plate
.venv/bin/python app.py                          # open http://localhost:8000 on Windows
```

Run the checks in that order the first time on a machine, or after anything on
the deck changes. `align` holds all 8 channels at their highest position over
column 1 of the tip rack, then the source plate, then the destination plate, and
waits for Enter at each: if they sit centred over every column, the deck model
matches the physical deck. It never lowers a channel or picks up a tip.

In the app, click the **Simulation** badge to switch to **Hardware**. Nothing
moves until you confirm a step the agent proposes. When done:

```
usbipd detach --busid <BUSID>
```

### Deck the app expects

With `ROBOT_MODEL=STAR` the app uses the lab STAR's Venus deck layout. Positions
use Venus numbering, where position 1 is at the back of the carrier:

| Track | Carrier | Position | Labware (Venus name) |
| --- | --- | --- | --- |
| 48 | `TIP_CAR_480_A00` | 5 (front) | Hamilton 1000 µL filtered tips (`HTF_L`) |
| 39 | `PLT_CAR_L5AC_A00` | 1 (back) | source: Nalgene 96-position reservoir (`Nal_96_Res`) |
| 39 | `PLT_CAR_L5AC_A00` | 5 (front) | destination: 96-well PCR plate (`Epind_96_PCR`) |

The two plates are built from the numbers in their Venus `.rck` and `.ctr` files
(`star_sim/labware.py`), and their positions and heights match the Venus deck
layout. The PCR plate holds 103 µL per well. With `ROBOT_MODEL=STARLET` the app uses a generic demo
deck instead (tips on track 1, two 2 mL deep-well plates on track 10).

The robot goes exactly where this table says. If the real deck differs, change
the `DeckPlan` in `star_sim/deck.py` to match, then run `align`, before running
anything on hardware.

### Safety

- Know how to stop the robot before it moves. With no emergency-stop button,
  that is the main power switch; the robot needs a full initialisation afterwards.
- Ctrl+C only stops Python sending further commands. A command the robot is
  already executing, such as initialisation, runs to completion.
- Connecting lifts the channels and the 96 head and parks the iSWAP and
  autoload. The app refuses to connect to a robot that is not initialised (e.g.
  just powered on): initialise it in Venus first. PyLabRobot's own homing sends
  the 96 head to a default waste position that does not match every deck.

## Layout

```
star_sim/
  deck.py         build_deck(model) -> deck + named resource handles; DeckPlan per model
  labware.py      plates defined from Venus .rck files (Nal_96_Res, Epind_96_PCR)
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
scripts/      star_check.py: probe / connect / align checks for the physical STAR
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