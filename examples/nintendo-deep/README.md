# Nintendo Switch 2, hold the price or cut it: a sample of deep mode

In September 2026 the U.S. price of the Switch 2 rose from $449.99 to $499.99. This deck asks whether Nintendo should
hold that price until March 2028 or cut it. It takes the question apart into seven claims, tests each one, and builds
the answer from what held. It was made on 23 December 2026 from figures already recorded for the
[Nintendo Switch example](../nintendo-switch), with no new research.

> This is a sample analysis. It is not investment advice, and it is not affiliated with or endorsed by Nintendo. Company
> and product names belong to their owners.

| File | What it is |
|---|---|
| [out/nintendo-deep.pptx](out/nintendo-deep.pptx) | The deck |
| [out/nintendo-deep-sources.xlsx](out/nintendo-deep-sources.xlsx) | Every number, with its source and its quote or formula |
| [out/storyline.md](out/storyline.md) | The deck as titles only |
| [out/contact_sheet.png](out/contact_sheet.png) | All the slides on one sheet; `out/qa/` holds one picture per slide |
| [spec](spec) | What the scripts drew it from |

In the deck, FY27 means the year to March 2027, and winter means October to March.

## What to look at

- **Page 6** shows the question, the branches, and how each claim is tested. **Page 17** shows the same tree with the
  verdicts: two claims hold, two hold in part, two fail and one is still open.
- **A failed claim shaped the answer.** The forecast needs more consoles this winter than last winter sold. So the deck
  does not promise the price until March 2028: it says to hold it for now, check the winter sales, and test a cut if
  they fall short.
- **The open claim stays open.** Published sales end one month after the U.S. rise, and Nintendo describes the effect in
  words only. So the deck does not guess how buyers took it.

## How it was made

Claude Code made it with this skill, following the guide of deep mode. The scripts check that a number is right, not
that a verdict is. Reviews after the first draft changed one verdict, from holding in part to failing, and the rules for
when to test a cut and when to make it.

To build it again, from the top folder of the repository, with a Python that has the skill's packages:

```
python3 -I skills/ultimate-consulting-deck/scripts/build.py examples/nintendo-deep/spec --out nintendo-deep.pptx
```

## What to know before you rely on it

- The sources are public pages and files. They are not copied here, so no script looked up the quotes again when this
  version was built. The workbook gives the address and the place of each one.
- What a price cut must bring in is an estimate. It takes it that Nintendo earns nothing on a console and that all game
  sales are profit; neither is published. It leaves out memberships, add-ons and download-only games. Counting five
  years of games, a cut needs 28% more consoles; counting the rest too, about 19%. The workbook states what each
  estimate assumes.
- The price rise is the U.S. one. The estimates apply it to every region, which is a simplification.
- 9 numbers were read from pictures.
- Some facts are in words only, so the workbook does not list them. Page 10 of the November 2026 results material says
  that the yearly forecast has not changed since May. In the Q&A summary of the same month, answer 2 tells how sales
  went after the price rises, and answer 5 says that prices of memory are rising. The file with sales by region gives
  the date Switch 2 went on sale, 5 June 2025.
- Company figures change. The latest here are from November 2026.

## References

Nintendo Co., Ltd. (2024, May 7). *Financial results explanatory material: Fiscal year ended March 2024*.
https://www.nintendo.co.jp/ir/pdf/2024/240507_3e.pdf

Nintendo Co., Ltd. (2025, November 4). *Financial results explanatory material: 2nd quarter of fiscal year ending March
2026*. https://www.nintendo.co.jp/ir/pdf/2025/251104_4e.pdf

Nintendo Co., Ltd. (2026a). *Consolidated sales transition by region* [Data set].
https://www.nintendo.co.jp/ir/finance/historical_data/xls/consolidated_sales_e2603.xlsx

Nintendo Co., Ltd. (2026b). *IR information: Sales data: Dedicated video game sales units*. Retrieved December 22, 2026,
from https://www.nintendo.co.jp/ir/en/finance/hard_soft/index.html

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

Tomatis, I. (2026, March 27). *New price changes for PS5, PS5 Pro, and PlayStation Portal remote player*.
PlayStation.Blog.
https://blog.playstation.com/2026/03/27/new-price-changes-for-ps5-ps5-pro-and-playstation-portal-remote-player/
