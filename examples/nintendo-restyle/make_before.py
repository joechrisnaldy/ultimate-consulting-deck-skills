"""Write before.pptx, the plain deck that the restyle sample starts from.

    python -I examples/nintendo-restyle/make_before.py

The company that plans its production here is made up. Every figure about Nintendo or PlayStation is read from the spec
of the Nintendo Switch example, whose sources are public, so none is typed here. The look is PowerPoint's own default.
"""
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE.parent / "nintendo-switch" / "spec" / "data.json").read_text(encoding="utf-8"))
V = {point["id"]: point["value"] for point in DATA["data_points"]}
RESULTS = "Source: Nintendo, results material, November 2026"


def add(deck, layout, title, lines=()):
    slide = deck.slides.add_slide(deck.slide_layouts[layout])
    slide.shapes.title.text = title
    if lines:
        slide.placeholders[1].text = "\n".join(lines)
    return slide


def note(slide, text, top, size=16):
    box = slide.shapes.add_textbox(Inches(0.5), Inches(top), Inches(9), Inches(0.4))
    box.text_frame.word_wrap = True
    for k, line in enumerate(text.split("\n")):
        paragraph = box.text_frame.paragraphs[0] if k == 0 else box.text_frame.add_paragraph()
        paragraph.text = line
        paragraph.runs[0].font.size = Pt(size)


def table(slide, rows, top):
    grid = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.5), Inches(top), Inches(9),
                                  Inches(0.45 * len(rows))).table
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            grid.cell(r, c).text = text


def grown(before, now):
    return "+%.1f%%" % ((V[now] / V[before] - 1) * 100)


def digital_picture():
    """A chart pasted as a picture, as old decks often have."""
    image = Image.new("RGB", (1200, 700), "white")
    draw, font = ImageDraw.Draw(image), ImageFont.load_default(34)
    draw.text((270, 20), "Digital sales, first half (billion yen)", fill="black", font=font)
    draw.line((150, 620, 1050, 620), fill="gray", width=3)
    for x, name, value in ((300, "2025", V["dig_h1p"]), (700, "2026", V["dig_h1"])):
        height = value * 2
        draw.rectangle((x, 620 - height, x + 200, 620), fill=(79, 129, 189))
        draw.text((x + 65, 570 - height), "%.1f" % value, fill="black", font=font)
        draw.text((x + 65, 640), name, fill="black", font=font)
    held = io.BytesIO()
    image.save(held, "PNG")
    held.seek(0)
    return held


def main():
    deck = Presentation()
    add(deck, 0, "Switch 2 accessories: production plan 2027", ["Planning team, December 2026", "Sample deck, made-up company"])
    add(deck, 1, "Agenda", ["Console sales", "Prices", "Game sales", "Digital sales", "Forecast", "Risks", "Next steps"])
    add(deck, 1, "Summary", [
        "Switch 2 console sales fell %.1f%% in the first half" % V["hw_drop"],
        "Switch 2 game sales rose, so owners seem to keep playing",
        "Nintendo expects %.2f million Switch 2 consoles this fiscal year" % V["fc_hw"],
        "Recommendation: keep 2027 output at the 2026 level until holiday sales are known"])
    slide = add(deck, 5, "Console sales")
    data = CategoryChartData(number_format="0.00")
    data.categories = ["Apr-Sep 2025", "Apr-Sep 2026"]
    data.add_series("Switch 2 consoles (million)", (V["hw_h1_26"], V["hw_h1_27"]))
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1.5), Inches(8), Inches(4), data).chart
    chart.plots[0].has_data_labels = True
    note(slide, "Down %.1f%% on last year, which had the launch in June 2025" % V["hw_drop"], 5.7)
    note(slide, RESULTS, 6.8, 11)
    slide = add(deck, 5, "Prices")
    table(slide, [["Console (U.S. list price)", "Before", "Now"],
                  ["Switch 2", "$%.2f" % V["price_old"], "$%.2f" % V["price_new"]],
                  ["PS5 Digital Edition", "", "$%.2f" % V["ps5_dig"]],
                  ["PS5 with disc drive", "", "$%.2f" % V["ps5"]]], 1.8)
    note(slide, "New Switch 2 price from September 2026\nThe Switch 2 is still cheaper than either PS5", 4.4)
    note(slide, "Source: Nintendo price notice, May 2026; PlayStation Blog, March 2026", 6.8, 11)
    slide = add(deck, 5, "Game sales")
    table(slide, [["Games sold (million)", "Apr-Sep 2025", "Apr-Sep 2026", "Change"],
                  ["Switch 2", "%.2f" % V["s2soft_h1p"], "%.2f" % V["s2soft_h1"], grown("s2soft_h1p", "s2soft_h1")],
                  ["Switch", "%.2f" % V["s1soft_h1p"], "%.2f" % V["s1soft_h1"], grown("s1soft_h1p", "s1soft_h1")]], 1.8)
    note(slide, "Switch 2 games include %.2f million sold in console bundles in 2025, and only %.2f million in 2026"
         % (V["bun2_h1p"], V["bun2_h1"]), 4.2)
    note(slide, RESULTS + " and November 2025", 6.8, 11)
    slide = add(deck, 5, "Digital sales")
    slide.shapes.add_picture(digital_picture(), Inches(1.5), Inches(1.4), Inches(7))
    note(slide, "Digital was %.1f%% of game sales in value, up from %.1f%%\nFewer boxed games may mean fewer shop visits, "
         "where most of our accessories are sold\nDigital includes add-on content and Nintendo Switch Online"
         % (V["digsh_h1"], V["digsh_h1p"]), 5.5)
    note(slide, RESULTS + " and May 2026", 6.8, 11)
    slide = add(deck, 5, "Forecast")
    second = (V["hw26"] - V["hw_h1_26"], V["fc_hw"] - V["hw_h1_27"])
    table(slide, [["Switch 2 consoles (million)", "Year to March 2026", "Year to March 2027 (forecast)"],
                  ["First half", "%.2f" % V["hw_h1_26"], "%.2f" % V["hw_h1_27"]],
                  ["Second half", "%.2f" % second[0], "%.2f" % second[1]],
                  ["Full year", "%.2f" % V["hw26"], "%.2f" % V["fc_hw"]]], 1.8)
    note(slide, "The forecast only works if the second half beats last year", 4.4)
    note(slide, RESULTS + "; own calculation", 6.8, 11)
    slide = add(deck, 1, "Risks", [
        "Holiday sales disappoint (high): October to December 2025 brought %.2f million Switch 2 consoles"
        % V["hw_q3"],
        "Another price rise (medium): Nintendo's forecast already carries about %.0f billion yen for component prices "
        "and tariffs" % V["comp_cost"],
        "Shoppers move online (medium): we sell mostly in shops"])
    note(slide, RESULTS + "; ratings by the planning team", 6.8, 11)
    slide = add(deck, 5, "Next steps")
    for k, text in enumerate(("January 2027\nCount holiday sales in our own shops", "February 2027\nCompare with Nintendo's "
                              "third-quarter results", "March 2027\nDecide on 2027 output")):
        shape = slide.shapes.add_shape(MSO_SHAPE.PENTAGON, Inches(0.4 + 3.1 * k), Inches(2.5), Inches(3), Inches(1.8))
        shape.text_frame.text = text
        for paragraph in shape.text_frame.paragraphs:
            paragraph.runs[0].font.size = Pt(16)
    slide.notes_slide.notes_text_frame.text = "Output for January to March 2027 is already ordered."
    add(deck, 0, "Thank you", ["Questions?"])
    deck.core_properties.title, deck.core_properties.last_modified_by = "Switch 2 accessories: production plan 2027", ""
    deck.save(str(HERE / "before.pptx"))


if __name__ == "__main__":
    main()
