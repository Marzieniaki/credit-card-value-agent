# Value Model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For each of the 5 cards, a committed, validated value model: the list of drivers (unknowns about a person) with a question and a low / typical / high range each.

**Architecture:** Code derives the driver list from the `CardRecord` (`build_drivers`), Claude only writes the questions and yes-likelihoods (`draft_value_model`, client passed in), and `validate_value_model` checks any model against its card. A script drafts and writes `data/value_models/<card_id>.json`; a person reviews the diff and commits it; the app only loads committed files.

**Tech Stack:** Python 3.11+, Pydantic 2, pytest, ruff, uv; Anthropic Python SDK (script only).

**Spec:** `docs/superpowers/specs/2026-12-11-value-model-design.md`

## Global Constraints

- Pydantic models use `ConfigDict(extra="forbid", frozen=True)`; numbers are `Decimal`.
- `ccva.value_model` may import `ccva.cards`; nothing under `ccva.cards` or `ccva.calculator` imports `ccva.value_model`.
- No test, and no module under `src/ccva/value_model/`, imports `anthropic` or touches the network. Only `scripts/draft_value_models.py` imports `anthropic`.
- Model `claude-opus-5-5`, effort `low`, structured output, `betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`.
- The API key is read only from the environment (`uv run --env-file .env ...`). Never print, log or commit it.
- **The paid Claude run (Task 6) needs Marzieh's explicit approval at that moment.** Stop and ask before it.
- Driver ids: `spend:<category>`, `carried_balance`, `perk:<id>`, `waiver:<id>`, `redemption_style`, `additional_cards`. The foreign driver's id is `spend:foreign_currency`.
- Kind → unit: `spend_category`/`foreign_spend` → `dollars_per_month`; `carried_balance` → `dollars`; `perk_use`/`fee_waiver` → `chance`; `redemption_style` → `cents_per_point`; `additional_cards` → `cards`.
- Bounds: `dollars_per_month` 0–20,000; `dollars` 0–50,000; `chance` low exactly 0, high exactly 1; `cards` 0–10.
- Questions: non-empty, at most 200 characters, end with "?", no leading/trailing whitespace, no newline.

## Review Focus

1. Claude returns the drivers in a different order than asked → the model keeps `build_drivers` order (test in Task 4).
2. Claude returns the same `driver_id` twice → `ValueModelError`, not a silent overwrite (Task 4).
3. A question with a trailing space or a newline → rejected by validation (Task 3).
4. A card with chosen categories → their options get drivers and are **not** folded into `everything_else` (Task 2).
5. A committed JSON file round-trips exactly: `Decimal("0.35")` written and read back stays `Decimal("0.35")`, and a stale card names both dates in the error (Tasks 3 and 5).

---

### Task 1: Data shapes and the shared range table

**Files:**
- Create: `src/ccva/value_model/__init__.py`, `src/ccva/value_model/models.py`, `src/ccva/value_model/ranges.py`
- Test: `tests/value_model/__init__.py` (empty, only if the calculator tests folder has one), `tests/value_model/conftest.py`, `tests/value_model/test_vm_models.py`

**Interfaces:**
- Produces (`models.py`): `Kind`, `Unit` (Literals as in the spec); `Range(low, typical, high: Decimal, unit: Unit)` with a validator `low <= typical <= high`; `Driver(id: str, kind: Kind, ref: str | None, question: str, plausible_range: Range)` (`question` may be `""` here; validation enforces content); `ValueModel(card_id: str, card_last_verified: date, drivers: list[Driver])`; `class ValueModelError(ValueError)`.
- Produces (`ranges.py`): `SPEND_RANGES: dict[str, tuple[Decimal, Decimal, Decimal]]` keyed by every `Category` except `foreign_currency` and `everything_else`, plus `"other"` and `"foreign_currency"`; `BALANCE_RANGE: Range` (0 / 0 / 5000, `dollars`); `spend_range(category: Category) -> Range` (for any category except `everything_else`); `folded_categories(card: CardRecord) -> list[Category]` (categories with a table row that the card has no spend driver for, in `Category` order; never `foreign_currency`, never `everything_else`); `everything_else_range(card: CardRecord) -> Range` (other row + the folded rows, summed low/typical/high).
- Produces (tests): `tests/value_model/conftest.py` with `make_card(**overrides) -> CardRecord` built from a minimal valid cash-back card dict (copy the shape of `BASE_CARD` in `tests/calculator/conftest.py`), and a session fixture `real_cards` = `load_all_cards(Path("data/cards"), today=date(2026, 12, 11))`.

Table values (spec, exact): grocery 200/600/1500 · dining 0/200/800 · gas 0/200/600 · transit 0/100/300 · travel 0/150/1000 · recurring_bills 0/200/800 · drugstore 0/50/300 · entertainment 0/100/400 · streaming 0/30/100 · foreign_currency 0/100/1000 · other 200/800/3000. The module docstring is the spec's note ("rough, round planning numbers, not statistics…").

- [ ] **Step 1: Write the failing tests**

```python
def test_range_rejects_out_of_order():
    with pytest.raises(ValidationError):
        Range(low=Decimal(5), typical=Decimal(1), high=Decimal(9), unit="dollars")


def test_driver_forbids_unknown_fields():
    with pytest.raises(ValidationError):
        Driver(id="x", kind="perk_use", ref="p", question="", plausible_range=CHANCE, extra=1)


def test_spend_range_grocery():
    assert spend_range("grocery") == Range(
        low=Decimal(200), typical=Decimal(600), high=Decimal(1500), unit="dollars_per_month"
    )


def test_everything_else_range_per_card(real_cards):
    expected = {
        "cibc_aventura_visa_infinite": (200, 1580, 6400),
        "rbc_avion_visa_infinite": (400, 2280, 7800),
        "rbc_cash_back_mastercard": (200, 1530, 6400),
        "rbc_cash_back_preferred_world_elite_mastercard": (200, 1300, 5500),
        "wealthsimple_visa_infinite_plus": (400, 2430, 8800),
    }
    for card_id, (low, typ, high) in expected.items():
        r = everything_else_range(real_cards[card_id])
        assert (r.low, r.typical, r.high, r.unit) == (low, typ, high, "dollars_per_month")


def test_folded_categories_avion(real_cards):
    assert folded_categories(real_cards["rbc_avion_visa_infinite"]) == [
        "grocery",
        "dining",
        "gas",
        "transit",
        "recurring_bills",
        "drugstore",
        "entertainment",
        "streaming",
    ]


def test_chosen_options_are_not_folded():
    card = make_card(
        chosen_categories=[
            {
                "choose": 1,
                "options": ["dining", "gas"],
                "rate": 3,
                "rate_unit": "percent",
                "cap": None,
                "rate_after_cap": None,
            }
        ]
    )
    assert "dining" not in folded_categories(card) and "gas" not in folded_categories(card)
```

- [ ] **Step 2: Run** `uv run pytest tests/value_model -q` — Expected: FAIL (import error: `ccva.value_model` missing).
- [ ] **Step 3: Implement** `models.py` and `ranges.py` with the interfaces above. `folded_categories` decides "has a spend driver" the same way Task 2 does: a category in `card.earn_rules` or in any `chosen_categories[].options`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check . && uv run ruff format --check .` — Expected: all pass (172 + new).
- [ ] **Step 5: Commit** `git add src/ccva/value_model tests/value_model && git commit -m "feat(value-model): data shapes and shared range table"`

### Task 2: `build_drivers`

**Files:**
- Create: `src/ccva/value_model/build.py`
- Test: `tests/value_model/test_vm_build.py`

**Interfaces:**
- Consumes: Task 1's `Driver`, `Range`, `spend_range`, `everything_else_range`, `BALANCE_RANGE`.
- Produces: `build_drivers(card: CardRecord) -> list[Driver]`, every `question == ""`. Placeholder `chance` range is 0 / 0.5 / 1 (Task 4 replaces `typical`). `redemption_style` range = the card's `cents_per_point` low/mid/high, unit `cents_per_point`. `additional_cards` range 0/0/3, unit `cards`. `ref`: category for spend drivers, perk/waiver id for those, `None` for `carried_balance`, `redemption_style`, `additional_cards`.

Rules and order are the spec's table: spend drivers for earn-rule categories except `foreign_currency` (card order), then chosen options (card order); then `spend:foreign_currency` (kind `foreign_spend`) if `fees.fx_fee_percent > 0` or a `foreign_currency` earn rule exists; `carried_balance`; `perk:<id>` for perks with `requires_user_confirmation`; `waiver:<id>` for every waiver; `redemption_style` if `reward_type == "points"`; `additional_cards` if `card_fee.additional_card > 0`.

- [ ] **Step 1: Write the failing tests**

```python
EXPECTED_IDS = {
    "cibc_aventura_visa_infinite": [
        "spend:grocery",
        "spend:gas",
        "spend:drugstore",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:airport_lounge_visits",
        "perk:nexus_rebate",
        "redemption_style",
        "additional_cards",
    ],
    "rbc_avion_visa_infinite": [
        "spend:travel",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:dashpass",
        "perk:petro_canada_savings",
        "redemption_style",
        "additional_cards",
    ],
    "rbc_cash_back_mastercard": [
        "spend:grocery",
        "spend:gas",
        "spend:transit",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:petro_canada_savings",
        "perk:dashpass",
    ],
    "rbc_cash_back_preferred_world_elite_mastercard": [
        "spend:grocery",
        "spend:dining",
        "spend:gas",
        "spend:transit",
        "spend:streaming",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:dashpass",
        "perk:petro_canada_savings",
        "perk:mastercard_travel_pass",
        "additional_cards",
    ],
    "wealthsimple_visa_infinite_plus": [
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "waiver:assets_100k",
        "waiver:direct_deposit_4k",
    ],
}


def test_real_card_driver_ids(real_cards):
    for card_id, ids in EXPECTED_IDS.items():
        assert [d.id for d in build_drivers(real_cards[card_id])] == ids


def test_kinds_refs_units(real_cards):
    by_id = {d.id: d for d in build_drivers(real_cards["rbc_avion_visa_infinite"])}
    assert (by_id["spend:foreign_currency"].kind, by_id["spend:foreign_currency"].ref) == (
        "foreign_spend",
        "foreign_currency",
    )
    assert (
        by_id["carried_balance"].ref is None
        and by_id["carried_balance"].plausible_range == BALANCE_RANGE
    )
    assert by_id["perk:dashpass"].plausible_range == Range(
        low=0, typical=Decimal("0.5"), high=1, unit="chance"
    )
    pv = real_cards["rbc_avion_visa_infinite"].points_program.cents_per_point
    rs = by_id["redemption_style"].plausible_range
    assert (rs.low, rs.typical, rs.high, rs.unit) == (pv.low, pv.mid, pv.high, "cents_per_point")
    assert by_id["spend:everything_else"].plausible_range == everything_else_range(
        real_cards["rbc_avion_visa_infinite"]
    )


def test_questions_start_blank(real_cards):
    assert all(d.question == "" for c in real_cards.values() for d in build_drivers(c))


def test_no_foreign_driver_without_fx_fee_or_foreign_rule():
    assert "spend:foreign_currency" not in [d.id for d in build_drivers(make_card())]


def test_chosen_options_get_spend_drivers():
    card = make_card(
        chosen_categories=[
            {
                "choose": 1,
                "options": ["dining", "gas"],
                "rate": 3,
                "rate_unit": "percent",
                "cap": None,
                "rate_after_cap": None,
            }
        ]
    )
    assert [d.id for d in build_drivers(card)][:3] == [
        "spend:everything_else",
        "spend:dining",
        "spend:gas",
    ]


def test_cash_back_card_has_no_redemption_style_and_free_extra_cards_no_driver():
    ids = [d.id for d in build_drivers(make_card())]
    assert "redemption_style" not in ids and "additional_cards" not in ids
```

- [ ] **Step 2: Run** `uv run pytest tests/value_model/test_vm_build.py -q` — Expected: FAIL (`build` module missing).
- [ ] **Step 3: Implement** `build_drivers` in `build.py`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check .` — Expected: all pass.
- [ ] **Step 5: Commit** `git add src/ccva/value_model/build.py tests/value_model/test_vm_build.py && git commit -m "feat(value-model): build the driver list from the card"`

### Task 3: `validate_value_model`

**Files:**
- Create: `src/ccva/value_model/validate.py`
- Test: `tests/value_model/test_vm_validate.py`

**Interfaces:**
- Consumes: `build_drivers`, `spend_range`, `everything_else_range`, `BALANCE_RANGE`, `ValueModel`, `ValueModelError`.
- Produces: `validate_value_model(model: ValueModel, card: CardRecord) -> ValueModel` (returns the model unchanged when valid). Every error message starts with the card id and names the rule and the driver(s). Rules 1–6 of the spec, checked in that order; rule 2 compares `(id, kind, ref)` tuples against `build_drivers(card)` and lists both missing and unexpected drivers. Rule 4/5 for `chance`: low == 0, high == 1 (typical any value in between; Range already orders it). Rule 5 compares spend ranges to `spend_range(ref)` (or `everything_else_range(card)` for `spend:everything_else`) and the balance range to `BALANCE_RANGE`; `cents_per_point` equals the card's point values; `cards` low ≥ 0, high ≤ 10.
- Test helper (in `conftest.py`): `good_model(card) -> ValueModel` = `build_drivers(card)` with every question set to `"Do you spend on this?"`, and `swap(model, driver_id, **changes) -> ValueModel` using `model_copy(update=...)`.

- [ ] **Step 1: Write the failing tests** — one test each, all using the Avion card unless stated, each `pytest.raises(ValueModelError, match=...)`:

| Test | Change to `good_model` | `match` |
|---|---|---|
| `test_good_models_pass` | none, all 5 cards | (returns model) |
| `test_unknown_category` | add `Driver(id="spend:grocery", kind="spend_category", ref="grocery", …)` to Avion | `unexpected.*spend:grocery` |
| `test_invented_perk` | add `perk:lounge_pass` | `unexpected.*perk:lounge_pass` |
| `test_missing_driver` | drop `perk:dashpass` | `missing.*perk:dashpass` |
| `test_repeated_ref` | duplicate `spend:travel` | `spend:travel` |
| `test_spend_out_of_bounds` | `spend:travel` high 25000 | `20,?000` |
| `test_chance_above_one` | `perk:dashpass` high 1.5 | `perk:dashpass` |
| `test_wrong_point_values` | `redemption_style` high +0.1 | `redemption_style` |
| `test_wrong_unit_for_kind` | `carried_balance` unit `dollars_per_month` | `unit` |
| `test_spend_range_differs_from_table` | `spend:travel` typical 151 | `table` |
| `test_everything_else_differs_from_sum` | `spend:everything_else` typical 2430 | `spend:everything_else` |
| `test_bad_questions` (parametrize) | question `""`, `"x" * 200 + "?"`, `"How much"`, `"How much? "`, `"How\nmuch?"` | `question` |
| `test_stale_card_last_verified` | `card_last_verified` = `date(2026, 1, 1)` | `2026-01-01.*` + the card's `last_verified` |
| `test_wrong_card_id` | `card_id="other"` | `card_id` |

- [ ] **Step 2: Run** `uv run pytest tests/value_model/test_vm_validate.py -q` — Expected: FAIL (`validate` module missing).
- [ ] **Step 3: Implement** `validate_value_model`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check .` — Expected: all pass.
- [ ] **Step 5: Commit** `-m "feat(value-model): validate a model against its card"`.

### Task 4: `draft_value_model` with a fake client

**Files:**
- Create: `src/ccva/value_model/draft.py`
- Test: `tests/value_model/test_vm_draft.py`

**Interfaces:**
- Consumes: `build_drivers`, `folded_categories`, `validate_value_model`, `ValueModel`, `ValueModelError`.
- Produces: `DriverWording(driver_id: str, question: str, typical_chance: float | None)` and `DraftWording(drivers: list[DriverWording])` (Pydantic, `extra="forbid"`; `float` because structured-output schemas don't take Pydantic's `Decimal` pattern); `MODEL = "claude-opus-5-5"`; `build_prompt(card: CardRecord, drivers: list[Driver]) -> str`; `draft_value_model(card: CardRecord, client) -> ValueModel`.
- The call, exactly: `client.beta.messages.parse(model=MODEL, max_tokens=8000, betas=["server-side-fallback-2026-07-01"], fallbacks="default", output_config={"effort": "low"}, output_format=DraftWording, messages=[{"role": "user", "content": build_prompt(...)}])`. If `response.stop_reason == "refusal"` or `response.parsed_output is None` → `ValueModelError`. Then: duplicate `driver_id`, unknown `driver_id`, missing `driver_id` → `ValueModelError`; `typical_chance` must be given (0–1) for `perk_use`/`fee_waiver` drivers and must be `None` for others; convert with `Decimal(str(round(x, 2)))`. Merge by id, keep `build_drivers` order, strip nothing (validation judges the question as given), then `validate_value_model`.
- Prompt content (builder writes the prose): the card record as JSON (`card.model_dump_json(indent=2)`), each driver's id/kind/ref/range, for `spend:everything_else` the sentence "This covers all spending except: <categories with earn rules or chosen options>; it includes <folded_categories joined>.", and the spec's question style rules.
- Test helper: `FakeClient(answer: DraftWording | None, stop_reason="end_turn")` whose `.beta.messages.parse(**kwargs)` records `kwargs` and returns an object with `parsed_output`, `stop_reason` and `usage` (input_tokens/output_tokens ints).

- [ ] **Step 1: Write the failing tests**

```python
def answer_for(card, **overrides):  # good wording for every driver; overrides by id -> DriverWording
    ...

def test_good_answer_gives_valid_model(real_cards):
    card = real_cards["rbc_avion_visa_infinite"]
    model = draft_value_model(card, FakeClient(answer_for(card)))
    assert [d.id for d in model.drivers] == [d.id for d in build_drivers(card)]
    assert model.card_last_verified == card.last_verified

def test_chance_becomes_typical(real_cards): # typical_chance 0.35 for perk:dashpass
    assert by_id(model)["perk:dashpass"].plausible_range.typical == Decimal("0.35")

def test_order_follows_build_order_not_claude(real_cards): # answer reversed -> same order as build_drivers

def test_request_settings(real_cards):
    kw = client.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["output_format"] is DraftWording
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["output_config"] == {"effort": "low"}

def test_prompt_says_what_everything_else_covers(real_cards):
    p = build_prompt(avion, build_drivers(avion))
    assert "except: travel" in p and "grocery" in p and avion.id in p

@pytest.mark.parametrize("case", ["missing", "extra", "duplicate", "chance_1_5",
                                  "chance_missing_on_perk", "chance_on_spend", "refusal", "no_output"])
def test_bad_answers_raise(real_cards, case):
    with pytest.raises(ValueModelError): ...

def test_draft_module_does_not_import_anthropic():
    import ccva.value_model.draft as d
    assert "anthropic" not in open(d.__file__).read()
```

- [ ] **Step 2: Run** `uv run pytest tests/value_model/test_vm_draft.py -q` — Expected: FAIL (`draft` module missing).
- [ ] **Step 3: Implement** `draft.py`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check .` — Expected: all pass.
- [ ] **Step 5: Commit** `-m "feat(value-model): Claude drafts questions, code merges and validates"`.

### Task 5: Loading, writing and the script

**Files:**
- Modify: `src/ccva/value_model/__init__.py` (exports), `pyproject.toml` / `uv.lock` (via `uv add anthropic`), `docs/PLAN.md` (Phase 3)
- Create: `src/ccva/value_model/store.py`, `scripts/draft_value_models.py`
- Test: `tests/value_model/test_vm_store.py`, `tests/value_model/test_vm_script.py`

**Interfaces:**
- Produces (`store.py`): `load_value_model(path: Path, card: CardRecord) -> ValueModel` (parse JSON, then validate; any problem → `ValueModelError` naming the file); `load_all_value_models(folder: Path, cards: dict[str, CardRecord]) -> dict[str, ValueModel]` (one file per card, `<card_id>.json`; a missing file → `ValueModelError` naming the card); `dump_value_model(model: ValueModel) -> str` (`model.model_dump_json(indent=2) + "\n"`); `needs_draft(card: CardRecord, path: Path) -> bool` (True if the file is missing, unreadable, or its `card_last_verified` differs).
- `__init__.py` exports: `Driver`, `Range`, `ValueModel`, `ValueModelError`, `build_drivers`, `validate_value_model`, `draft_value_model`, `load_value_model`, `load_all_value_models`.
- Script: `main(argv: list[str] | None = None, client_factory=None) -> int`. Args `--card ID`, `--force`. Loads cards from `data/cards`, picks cards (`--card` → that one; else those where `needs_draft`, or all with `--force`), and if none, prints "All value models are current." and returns 0. If `ANTHROPIC_API_KEY` is not set and no `client_factory` is passed, prints "ANTHROPIC_API_KEY is not set. Run: uv run --env-file .env python scripts/draft_value_models.py" and returns 1. Default factory: `anthropic.Anthropic()` (imported inside `main`). For each card: draft, write `data/value_models/<id>.json` with `dump_value_model`, print `"<id>: <input> in / <output> out tokens"`; a `ValueModelError` prints the message, writes nothing for that card, and makes the exit code 1.
- `draft_value_model` needs the usage for printing: Task 4's function stays as is; the script reads usage by passing a thin wrapper client that records the last response (builder's choice of mechanism, no change to Task 4's signature).

- [ ] **Step 1: Write the failing tests**

```python
def test_round_trip_is_exact(real_cards, tmp_path):  # Review Focus 5
    model = good_model_with_chance(real_cards["rbc_avion_visa_infinite"], Decimal("0.35"))
    p = tmp_path / "rbc_avion_visa_infinite.json"; p.write_text(dump_value_model(model))
    assert load_value_model(p, real_cards["rbc_avion_visa_infinite"]) == model
    assert p.read_text().endswith("}\n") and '\n  "card_id"' in p.read_text()

def test_load_rejects_invalid_file_naming_it(tmp_path, real_cards): # bad JSON -> match file name
def test_load_all_missing_file_names_card(tmp_path, real_cards):    # match card id
def test_needs_draft(tmp_path, real_cards):  # missing -> True; current -> False; stale date -> True

def test_script_without_key_exits_1(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # point the script's output folder at tmp_path (module constant OUT_DIR, monkeypatched)
    assert main(["--force"]) == 1 and "ANTHROPIC_API_KEY is not set" in capsys.readouterr().out

def test_script_writes_with_fake_client(monkeypatch, tmp_path, real_cards):
    assert main(["--card", "rbc_avion_visa_infinite"], client_factory=lambda: FakeClient(...)) == 0
    assert load_value_model(tmp_path / "rbc_avion_visa_infinite.json", real_cards[...])

def test_script_bad_answer_writes_nothing(...):  # exit 1, no file

def test_nothing_to_do(...):  # all current -> "All value models are current." exit 0
```

(Import the script with `importlib` from `scripts/draft_value_models.py`; move `FakeClient` and `answer_for` into `conftest.py` so Tasks 4 and 5 share them.)

- [ ] **Step 2: Run** `uv run pytest tests/value_model -q` — Expected: FAIL (`store` missing).
- [ ] **Step 3: Run** `uv add anthropic` — Expected: `pyproject.toml` lists `anthropic>=1…`; installed into `.venv` only. Check the installed SDK has `client.beta.messages.parse` accepting `fallbacks` and `output_config` (`uv run python -c "import inspect, anthropic; print(inspect.signature(anthropic.Anthropic().beta.messages.parse))"` with a dummy `api_key="x"`); if not, rule and ledger the smallest change.
- [ ] **Step 4: Implement** `store.py`, the exports, and the script.
- [ ] **Step 5: Update `docs/PLAN.md` Phase 3**: kinds list (drop `signup_bonus_reachable`, add `additional_cards`), `ref` optional, the approach paragraph says code builds the drivers and Claude writes the questions and yes-likelihoods, link to the spec.
- [ ] **Step 6: Run** `uv run pytest -q && uv run ruff check . && uv run ruff format --check .` — Expected: all pass.
- [ ] **Step 7: Commit** `-m "feat(value-model): load, write and the drafting script"`.

### Task 6: Draft and commit the 5 value models (paid run — ask first)

**Files:**
- Create: `data/value_models/*.json` (5 files)
- Test: `tests/value_model/test_vm_committed.py`

- [ ] **Step 1: Write the failing test**

```python
def test_committed_models_are_valid(real_cards):
    models = load_all_value_models(Path("data/value_models"), real_cards)
    assert set(models) == set(real_cards)
```

- [ ] **Step 2: Run** `uv run pytest tests/value_model/test_vm_committed.py -q` — Expected: FAIL (missing file, names a card).
- [ ] **Step 3: STOP. Ask Marzieh to approve the paid run** ("Run the drafting script against the Claude API for all 5 cards, estimated well under $1?"). Do not continue without a yes in that moment.
- [ ] **Step 4: Run** `uv run --env-file .env python scripts/draft_value_models.py` — Expected: 5 lines of token use, exit 0. Never print the key. If a card fails validation, report the message, fix the prompt (not the check), and ask again before re-running.
- [ ] **Step 5: Read every generated file** and show Marzieh each card's questions and chances; Marzieh approves the wording (edits go in by hand and must still pass validation).
- [ ] **Step 6: Run** `uv run pytest -q && uv run ruff check .` — Expected: all pass, including the committed-models test.
- [ ] **Step 7: Commit** `git add data/value_models tests/value_model/test_vm_committed.py && git commit -m "data: value models for the 5 cards"`.
