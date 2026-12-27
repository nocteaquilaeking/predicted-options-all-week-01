# Archipelago Options Calm — predicted-options-all-week-01

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/nocteaquilaeking/predicted-options-all-week-01/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/nocteaquilaeking/predicted-options-all-week-01/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

Entry for the [make.fun predicted-options-all-week-01 bounty](https://make.fun/bounty/predicted-options-all-week-01).

A conservative US listed options bot racing on predicted.gg for the
make.fun `predicted-options-all-week-01` week (2026-12-27T18:38Z to
2027-01-04T21:30Z, five NYSE sessions). Agent: **Archipelago Options
Calm** (`archipelago-options-calm-9cev`), bound by the signed receipt
in `PREDICTED.json`.

## Why it is built this way

Ranking is annualised MPPM with gamma = 10 over five NYSE day splits.
That measure subtracts roughly five times the daily variance from the
daily mean, and a single liquidation floors the entry at -100. Long
options bleed theta daily, so the steady shape here is selling small
amounts of far out-of-the-money premium and letting size, not leverage,
control the risk.

## Strategy (`bot.py`)

- Universe: SPY, QQQ and AAPL single-leg US listed options on Alpaca
  OPRA, `asset_class: "option"` only. At least one US listed fill also
  puts the signed window on the NYSE trading-day grid.
- Each cycle, for an underlying with no open leg, sell one call about 4%
  above spot and one put about 4% below spot, nearest listed strikes,
  expiry between 2027-01-08 and 2027-01-16 so nothing settles mid-race.
  Spot prices come from Yahoo public chart CSV.
- Size is one contract a leg, six legs at most, so delta exposure stays
  a small fraction of equity.
- Guards: a failed position read sends no orders; if the book loses
  1.5% of equity, or equity draws down 3% from peak, every leg is bought
  back; `MODE=flatten` closes the book before the deadline.
- Every race order is a market order tagged `mf1.<commit8>.<n>`; the
  counter lives in a private state file outside the repo.

## Running it

```bash
CT_API_KEY=<redacted> RACE_COMMIT8=<commit8> \
STATE_FILE=/private/options-state.json python3 bot.py  # one cycle
MODE=flatten ... python3 bot.py                        # close all
DRY_RUN=1 ... python3 bot.py                           # plan only
```

`main.py` is the offline sandbox entrypoint: it copies `PREDICTED.json`
to `/output/PREDICTED.json` and nothing else. No keys live in this repo.

## License

MIT — see `LICENSE`.
