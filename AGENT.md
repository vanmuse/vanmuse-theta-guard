# AGENT.md — Vanmuse Theta Guard

Entry for make.fun `predicted-options-all-week-01` on predicted.gg.

- Sandbox: `main.py` copies `PREDICTED.json` to `/output/PREDICTED.json`
  byte-identically; nothing else is scored from the sandbox.
- Live bot: `bot.py` (Python stdlib only) trades options only —
  Deribit BTC_USDC/ETH_USDC deep-ITM far-expiry long calls plus one cheap
  SPY listed option for the NYSE grid. Orders tagged `mf1.<commit8>.<n>`.
- Bind: `bind.py` wrote `PREDICTED.json` from the `mf1:` nonce order.
- No secrets in the repo; `CT_API_KEY` comes from the environment.
- Risk: premium cap ~3.5% of equity, flatten at -0.8% equity or -6% BTC,
  trim half at +1.2%. No naked short options.
