"""The comparison used by the real Docling tests (``reading_order.py``) fails on every fault it is there to
find: passages in another order, a passage twice, a passage missing, a block on a wrong page. Runs without
Docling."""

import pytest

from open_intelligence.documents.extract import Block
from reading_order import carried_in_order, reading_faults

PAGES = ["Report 1 – 1 – Example\nBudget Report\nThe committee may approve plans for compel­\nling reasons.\n"
         "The services were repre-\nsented by their presidents and the minister answered the questions of",
         "Example – 2 – Report 1\nthe members in detail.\nFindings\nName Share\nAlpha 40 %\nBeta 60 %\n"
         "The audit office found no objections."]
HEADS = {1: "Report 1 – 1 – Example", 2: "Example – 2 – Report 1"}


def blocks():
    return [Block("heading", "Budget Report", level=1, page=1),
            Block("paragraph", "The committee may approve plans for compelling reasons.", page=1),
            Block("paragraph", "The services were represented by their presidents and the minister answered the "
                               "questions of the members in detail.", page=1),   # ends on page 2
            Block("heading", "Findings", level=1, page=2),
            Block("table", "Name | Share\nAlpha | 40 %\nBeta | 60 %", page=2,
                  rows=(("Name", "Share"), ("Alpha", "40 %"), ("Beta", "60 %"))),
            Block("paragraph", "The audit office found no objections.", page=2)]


def test_complete_text_in_order_on_its_pages_has_no_fault():
    assert reading_faults(blocks(), PAGES, HEADS) == []


def test_other_cuts_of_the_same_text_have_no_fault():
    """Neither the number of blocks nor their kinds are fixed: a paragraph cut at the page break, two
    paragraphs as one, a list item instead of a paragraph."""
    b = blocks()
    cut = b[:2] + [Block("paragraph", "The services were represented by their presidents and the minister answered "
                                      "the questions of", page=1),
                   Block("list_item", "the members in detail.", page=2)] + b[3:]
    assert reading_faults(cut, PAGES, HEADS) == []
    joined = [b[0], Block("paragraph", b[1].text + " " + b[2].text, page=1)] + b[3:]
    assert reading_faults(joined, PAGES, HEADS) == []


def faults_of(changed):
    found = reading_faults(changed, PAGES, HEADS)
    assert found, "the comparison did not notice the fault"
    return " | ".join(found)


def test_two_passages_in_another_order_fail():
    b = blocks()
    b[1], b[2] = b[2], b[1]
    found = faults_of(b)
    assert "missing before it" in found and "out of order" in found
    # the same characters, the same pages: a comparison of the sorted characters would pass
    assert sorted("".join(x.text for x in b)) == sorted("".join(x.text for x in blocks()))


def test_two_rows_of_a_table_in_another_order_fail():
    b = blocks()
    b[4] = Block("table", "", page=2, rows=(("Name", "Share"), ("Beta", "60 %"), ("Alpha", "40 %")))
    assert "out of order" in faults_of(b)


def test_a_passage_twice_fails():
    b = blocks()
    assert "second time" in faults_of(b[:3] + [b[2]] + b[3:])       # directly repeated
    assert "second time" in faults_of(b + [b[1]])                    # repeated at the end
    assert "second time" in faults_of(b[:5] + [b[4]] + b[5:])       # a table twice


def test_a_missing_passage_fails():
    b = blocks()
    assert "missing before it" in faults_of(b[:1] + b[2:])           # a paragraph
    assert "missing at the end" in faults_of(b[:-1])                 # the last paragraph
    assert "missing before it" in faults_of(b[1:])                   # the first heading
    shorter = b[:2] + [Block("paragraph", "The services were represented by their presidents", page=1)] + b[3:]
    assert "missing before it" in faults_of(shorter)                 # the end of a paragraph
    fewer = b[:4] + [Block("table", "", page=2, rows=(("Name", "Share"), ("Alpha", "40 %")))] + b[5:]
    assert "missing before it" in faults_of(fewer)                   # a row of the table


def test_a_block_on_another_page_than_it_names_fails():
    b = blocks()
    b[5] = Block("paragraph", b[5].text, page=1)
    assert "names page 1, begins on page 2" in faults_of(b)
    b = blocks()
    b[1] = Block("paragraph", b[1].text, page=2)
    assert "names page 2, begins on page 1" in faults_of(b)


def test_text_that_is_not_on_the_pages_fails():
    b = blocks()
    assert "is not in the text of the pages" in faults_of(b[:2] + [Block("paragraph", "Invented sentence.", page=1)] + b[2:])
    assert "is not in the text of the pages" in faults_of(
        b[:1] + [Block("paragraph", "The committee may approve plans for compel ling reasons!", page=1)] + b[2:])


def test_a_running_head_taken_as_content_or_left_in_the_page_text_fails():
    assert reading_faults(blocks(), PAGES, None)                          # heads not declared: text is missing
    assert "running head" in " ".join(reading_faults(blocks(), PAGES, {1: "No such head"}))


@pytest.mark.parametrize("parts, fault", [
    (["alpha beta", "gamma"], None),
    (["gamma", "alpha beta"], "out of order"),
    (["alpha beta", "alpha beta", "gamma"], "out of order or twice"),
    (["alpha beta", "delta"], "missing"),
])
def test_parts_carried_in_order(parts, fault):
    found = carried_in_order(parts, "alphabetaXgamma")
    assert (found == []) if fault is None else (fault in " ".join(found))
