# Usage

Read billed usage and cost across every Environment with `client.billing.usage()`.

```python
from datetime import date

from whitecircle import WhiteCircle

client = WhiteCircle()

last_week = client.billing.usage(period=7)  # trailing days (1-365, default 30)
print(last_week.total_micros, last_week.message.count, last_week.tool.count)

window = client.billing.usage(from_date=date(2026, 6, 1), to_date=date(2026, 6, 7))
print(window.from_, window.to, window.artifact.image.cost_micros)
```

- Pass either `period` or both `from_date` and `to_date` (an inclusive UTC date range), not both.
- Costs (`total_micros`, `*.cost_micros`) are integers in millionths of one USD.
- `artifact.video` and `artifact.website` are counted, not billed.
