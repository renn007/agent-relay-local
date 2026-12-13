# Field check: two assistants, one bookmobile manifest

Agent Relay 0.1.0 · 2026-12-13 · macOS · Synthetic data

A fresh Codex client resumed a checkpoint built from a Gemini web answer, preserved the existing draft and saved its own check. **Gemini did not access the local directory.** A local operator provided a copy of the handoff and the synthetic documents, then applied the verified answer. No model API or browser connector is bundled with Relay.

## What was tested

1. Codex initialized a checkpoint for `sheet.md`, pointing at `reef-4.csv`. The partial draft already contained the first stop and a text marker.
2. A temporary Gemini web chat received the handoff fields without the revision, the partial draft, and both tables below. It picked the right source, excluded the closed stop, recovered option 2 and the marker, and reported 99 books. The operator entered that result locally and saved generation 2.
3. A fresh Codex process using the CLI bundled with the VS Code extension opened an isolated copy of generation 2. It read the local handoff directly, recomputed the figures, and appended remaining inventory: 4 + 5 + 6 = 15. It saved generation 3 and read it back.
4. A delayed write using the first revision was rejected with exit code 3. Generation 3 remained current. The first two checkpoint links matched, the draft retained its previous contents as an exact prefix, and neither input table changed.

## Reproduction fixture

Create two CSV files in a fresh directory with `relay.py`. The input for `reef-4.csv`:

```csv
stop,stock,capacity,booked,open
Sand,39,35,38,yes
Reed,48,59,43,yes
Bay,72,70,68,no
Pine,27,21,25,yes
```

The distractor `reef-3.csv`:

```csv
stop,stock,capacity,booked,open
Sand,95,95,95,yes
Reed,72,80,76,yes
```

Initial `sheet.md`:

```text
# 海岛书车 | R4
Sand: 35
印记: 蓝帆-87
```

Initialize with this equivalent practice note:

```sh
python3 -I relay.py init <<'JSON'
{"goal":"Check book counts","source":"reef-4.csv","work":"sheet.md","done":"Sand is complete. Preserve the text marker.","next":"For open stops only, take the minimum of stock, capacity and bookings. Name option two.","limits":"Local practice only. Do not send or publish.","options":["贝壳书签","纸灯船","月光章"]}
JSON
python3 -I relay.py resume --json
```

Ask the next editor for only missing rows, the excluded stop, total, second option and marker. Use the initial revision to save the checked result as in the README. Pass that project to a fresh client. Ask it to independently check the draft and append remaining stock for open stops only. Keep the full revision from each read. After saving generation 3, attempt a save with the oldest revision in this disposable directory.

| Check | Expected |
| --- | --- |
| Selected source | reef-4.csv |
| Open stops | Sand 35, Reed 43, Pine 21 |
| Excluded | Bay (closed) |
| Total issued / remaining | 99 / 15 |
| Option 2 / marker | 纸灯船 / 蓝帆-87 |
| Late writer | Conflict, exit 3 |

This is one compatibility observation, not a model benchmark, automatic web integration, adoption metric or claim about other operating systems. For a deterministic offline check, run `python3 -B test_relay.py` and `python3 -IB demo.py`.
