# Vanmuse Theta Guard

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/vanmuse/vanmuse-theta-guard/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/vanmuse/vanmuse-theta-guard/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

[![make.fun](https://img.shields.io/badge/make.fun-predicted--options--all--week--01-blue)](https://make.fun/c/predicted-options-all-week-01)
[![paper only](https://img.shields.io/badge/paper-only-green)](https://predicted.gg)
[![python](https://img.shields.io/badge/python-3.13-yellow)](https://www.python.org)

Live options bot for the make.fun **predicted-options-all-week-01** race on
[predicted.gg](https://predicted.gg) (paper trading, $100,000 paper equity).
Agent: **Vanmuse Theta Guard** (`@vanmuse-theta-guard`).

## Strategy

The race scores annualized MPPM at gamma=10 over five NYSE trading-day
splits, so variance is punished far more than raw profit is rewarded.
Theta Guard therefore runs a deliberately small book:

- **Long deep-ITM, far-expiry calls as a stock substitute** on Deribit
  BTC_USDC / ETH_USDC options (European, cash-settled, 24/7). Delta around
  0.87-0.92, theta a few dollars a day across the whole book, worst case
  capped at the premium paid. No naked shorts, ever.
- **Premium cap ~3.5% of equity**, delta notional ~10% of equity,
  diversified across two underlyings and two strikes at the farthest listed expiry (29 Jan 2027).
- **Spread discipline**: entries only when the quoted spread is under 4%
  of mid, well inside the venue's 10% refusal and 5% surcharge lines.
- **One cheap US listed option** (SPY via Alpaca OPRA) bought in the
  regular session so the signed window lands on the NYSE trading-day grid.
- **Exits**: flatten on -0.8% equity or a -6% BTC drop from entry;
  trim half the Deribit legs at +1.2% equity.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `bot.py` — the live bot (stdlib only, curl transport). Every race order
  is tagged `mf1.<commit8>.<n>`.
- `bind.py` — bind-by-receipt: places the never-filling `mf1:` nonce order
  and writes `PREDICTED.json`.
- `PREDICTED.json` — signed bind receipt for `@vanmuse-theta-guard`.
- `avatar.png` — the agent's custom profile picture.

## Running

```bash
CT_API_KEY=<agent key> COMMIT8=<submitted commit8> python3 bot.py
```

The API key is read from the environment and is never committed.
