# Nintendo Switch 2: a sample product strategy

What the Switch 2 should do for the people who still play on a Switch. The deck was made on 23 December 2026 in strategy
mode, from figures already recorded for the [Nintendo Switch example](../nintendo-switch), with no new research.

> This is a sample analysis. It is not investment advice, and it is not affiliated with or endorsed by Nintendo. Company
> and product names belong to their owners.

| File | What it is |
|---|---|
| [out/nintendo-strategy.pptx](out/nintendo-strategy.pptx) | The deck |
| [out/nintendo-strategy-sources.xlsx](out/nintendo-strategy-sources.xlsx) | Every number, with its source and its quote or formula |
| [out/storyline.md](out/storyline.md) | The deck as titles only |
| [out/contact_sheet.png](out/contact_sheet.png) | All the slides on one sheet; `out/qa/` holds one picture per slide |
| [spec](spec) | What the scripts drew it from |

In the deck, FY27 means the year to March 2027.

## How it was made

Claude Code made it with this skill, starting from the `product-strategy` storyline. A separate pass then tried to
disprove every sentence. All the calculations held, but the wording did not always: one title compared six months and
read as if it covered a year, and one warning sign would have gone off on good news. The spec here is the corrected
version. The scripts check that a number is right, not that a sentence says what the number means.

To build it again, from the top folder of the repository, with a Python that has the skill's packages:

```
python3 -I skills/ultimate-consulting-deck/scripts/build.py examples/nintendo-strategy/spec --out nintendo-strategy.pptx
```

## What to know before you rely on it

- The sources are public pages and files. They are not copied here, so no script looked up the quotes again when this
  version was built. The workbook gives the address and the place of each one.
- The figures for October 2026 to March 2027 are Nintendo's yearly forecast less the first half. Nintendo gives no
  forecast for those six months.
- That most players have not moved to the Switch 2 is an inference, and the cost of the store credit is not estimated.
- The cost of a price cut and the consoles needed in FY28 are estimates. The workbook states what each one assumes.
- 4 numbers were read from pictures.
- Three facts are in words only, so the workbook does not list them. In the November 2026 results material, page 10 says
  the yearly forecast has not changed since May, and page 17 lists the two free titles for the original Switch. In the
  Q&A summary of the same month, answer 5 says that prices of memory are rising.
- Company figures change. The latest here are from November 2026.

## References

Nintendo Co., Ltd. (2025, November 4). *Financial results explanatory material: 2nd quarter of fiscal year ending March
2026*. https://www.nintendo.co.jp/ir/pdf/2025/251104_4e.pdf

Nintendo Co., Ltd. (2026a). *IR information: Sales data: Dedicated video game sales units*. Retrieved December 22, 2026,
from https://www.nintendo.co.jp/ir/en/finance/hard_soft/index.html

Nintendo Co., Ltd. (2026b). *IR information: Sales data: Top selling title sales units: Nintendo Switch software*.
Retrieved December 22, 2026, from https://www.nintendo.co.jp/ir/en/finance/software/switch.html

Nintendo Co., Ltd. (2026c, May 8). *Financial results explanatory material: Fiscal year ended March 2026*.
https://www.nintendo.co.jp/ir/pdf/2026/260508_4e.pdf

Nintendo Co., Ltd. (2026d, May 8). *Notice regarding price revisions for Nintendo products and services*.
https://www.nintendo.co.jp/corporate/release/en/2026/260508.html

Nintendo Co., Ltd. (2026e, November 5). *Financial results explanatory material: 2nd quarter of fiscal year ending March
2027*. https://www.nintendo.co.jp/ir/pdf/2026/261105_3e.pdf

Nintendo Co., Ltd. (2026f, November 6). *Second quarter financial results and corporate management policy briefing for
fiscal year ending March 2027*. https://www.nintendo.co.jp/ir/pdf/2026/261106e.pdf

Nintendo Co., Ltd. (2026g, November). *Six months financial results briefing/Corporate management policy briefing for
fiscal year ending March 2027: Q&A summary*. https://www.nintendo.co.jp/ir/pdf/2026/261106_2e.pdf

Sony Group Corporation. (2026, November 5). *Supplemental information for the consolidated financial results for the
second quarter ended September 30, 2026*. https://www.sony.com/en/SonyInfo/IR/library/er/pdf/26q2_supplement.pdf
