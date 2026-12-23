# Nintendo Switch: a sample analysis

Why the Nintendo Switch is popular, and what Nintendo should do next. The deck was made on 22 December 2026 from public
sources, to show what the skill produces from a topic and no case.

> This is a sample analysis. It is not investment advice, and it is not affiliated with or endorsed by Nintendo. Company
> and product names belong to their owners.

| File | What it is |
|---|---|
| [out/nintendo-switch.pptx](out/nintendo-switch.pptx) | The deck |
| [out/nintendo-switch-sources.xlsx](out/nintendo-switch-sources.xlsx) | Every number, with its source and its quote or formula |
| [out/storyline.md](out/storyline.md) | The deck as titles only |
| [out/answers.md](out/answers.md) | One short answer per question |
| [out/contact_sheet.png](out/contact_sheet.png) | All the slides on one sheet; `out/qa/` holds one picture per slide |
| [spec](spec) | What the scripts drew it from |

In the deck, FY26 means the year to March 2026.

## How it was made

Claude Code made a first version with this skill, from one request. A review then compared it with its sources, and the
spec here is the corrected version. One correction shows what the scripts cannot catch: the first version
divided the games sold in one year by the players counted in a different twelve months. Each number was right on its
own, so every check passed, but the early years looked too high.

To build it again, from the top folder of the repository, with a Python that has the skill's packages:

```
python3 -I skills/ultimate-consulting-deck/scripts/build.py examples/nintendo-switch/spec --out nintendo-switch.pptx
```

## What to know before you rely on it

- The sources are public pages and files. They are not copied here, so no script looked up the quotes again when this
  version was built. The workbook gives the address and the place of each one.
- 14 numbers were read from pictures.
- The extra sales, and the cost or gain of a price change, are estimates. The workbook states what each one assumes.
- The ratings of options and risks are judgments.
- Company figures change. The latest here are from November 2026.

## References

Nintendo Co., Ltd. (2024, May 7). *Financial results explanatory material: Fiscal year ended March 2024*.
https://www.nintendo.co.jp/ir/pdf/2024/240507_3e.pdf

Nintendo Co., Ltd. (2025, November 4). *Financial results explanatory material: 2nd quarter of fiscal year ending March
2026*. https://www.nintendo.co.jp/ir/pdf/2025/251104_4e.pdf

Nintendo Co., Ltd. (2026a). *Consolidated sales transition by region* [Data set].
https://www.nintendo.co.jp/ir/finance/historical_data/xls/consolidated_sales_e2603.xlsx

Nintendo Co., Ltd. (2026b). *Consolidated statements of income transition* [Data set].
https://www.nintendo.co.jp/ir/finance/historical_data/xls/consolidated_pl_e2603.xls

Nintendo Co., Ltd. (2026c). *IR information: Sales data: Dedicated video game sales units*. Retrieved December 22, 2026,
from https://www.nintendo.co.jp/ir/en/finance/hard_soft/index.html

Nintendo Co., Ltd. (2026d). *IR information: Sales data: Top selling title sales units: Nintendo Switch software*.
Retrieved December 22, 2026, from https://www.nintendo.co.jp/ir/en/finance/software/switch.html

Nintendo Co., Ltd. (2026e, May 8). *Financial results explanatory material: Fiscal year ended March 2026*.
https://www.nintendo.co.jp/ir/pdf/2026/260508_4e.pdf

Nintendo Co., Ltd. (2026f, May 8). *Notice regarding price revisions for Nintendo products and services*.
https://www.nintendo.co.jp/corporate/release/en/2026/260508.html

Nintendo Co., Ltd. (2026g, May 11). *2026年3月期 決算説明会（オンライン） 質疑応答（要旨）* [Financial results briefing for the
fiscal year ended March 2026: Q&A summary]. https://www.nintendo.co.jp/ir/pdf/2026/260511.pdf (Read only as a search
excerpt. No number in the deck comes from it.)

Nintendo Co., Ltd. (2026h, November 5). *Financial results explanatory material: 2nd quarter of fiscal year ending March
2027*. https://www.nintendo.co.jp/ir/pdf/2026/261105_3e.pdf

Nintendo Co., Ltd. (2026i, November 6). *Second quarter financial results and corporate management policy briefing for
fiscal year ending March 2027*. https://www.nintendo.co.jp/ir/pdf/2026/261106e.pdf

Nintendo Co., Ltd. (2026j, November). *Six months financial results briefing/Corporate management policy briefing for
fiscal year ending March 2027: Q&A summary*. https://www.nintendo.co.jp/ir/pdf/2026/261106_2e.pdf

Sony Group Corporation. (2026, November 5). *Supplemental information for the consolidated financial results for the
second quarter ended September 30, 2026*. https://www.sony.com/en/SonyInfo/IR/library/er/pdf/26q2_supplement.pdf

Tomatis, I. (2026, March 27). *New price changes for PS5, PS5 Pro, and PlayStation Portal remote player*.
PlayStation.Blog.
https://blog.playstation.com/2026/03/27/new-price-changes-for-ps5-ps5-pro-and-playstation-portal-remote-player/
