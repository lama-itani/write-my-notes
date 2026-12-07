# Builds templates/notes.docx (docxtpl tags) from the company layout in templates/Cloudera_template.docx.
# Run: python -m scripts.build_notes_template
# Tags: title, date, time, duration, generated, source_file, models, attendees, summary,
#       action_items[n,task,owner,due,quote_text], decisions[text,quote_text], open_questions[text,quote_text],
#       show (visible sections), none_text.
import copy
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

SRC = Path("templates/Cloudera_template.docx")
OUT = Path("templates/notes.docx")
NONE_TEXT = "None stated."


def top_paragraphs(doc):
    return [Paragraph(el, doc._body) for el in doc.element.body.iterchildren(qn("w:p"))]


def find(doc, text):
    for p in top_paragraphs(doc):
        if p.text.strip().startswith(text):
            return p
    raise SystemExit(f"Placeholder not found in {SRC.name}: {text!r}")


def set_text(par, text):
    # Put text in the first run; drop the other runs.
    runs = par.runs
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def remove(*pars):
    for p in pars:
        p._p.getparent().remove(p._p)


def remove_between(doc, first_text, stop_text):
    # Remove every top-level paragraph from first_text up to (not including) stop_text.
    start, stop = find(doc, first_text), find(doc, stop_text)
    el = start._p
    while el is not stop._p:
        nxt = el.getnext()
        el.getparent().remove(el)
        el = nxt


def tag_paragraph(proto_p, tag):
    el = copy.deepcopy(proto_p)
    runs = el.findall(qn("w:r"))
    for r in runs[1:]:
        el.remove(r)
    for child in list(runs[0]):
        if child.tag != qn("w:rPr"):
            runs[0].remove(child)
    Paragraph(el, None).runs[0].text = tag
    return el


def tag_row(proto_tr, tag):
    tr = copy.deepcopy(proto_tr)
    for i, p in enumerate(tr.iter(qn("w:p"))):
        runs = p.findall(qn("w:r"))
        for r in runs[1:]:
            p.remove(r)
        if runs:
            Paragraph(p, None).runs[0].text = tag if i == 0 else ""
    return tr


def wrap_paragraphs(first_el, last_el, open_tag, close_tag, proto_p):
    first_el.addprevious(tag_paragraph(proto_p, open_tag))
    last_el.addnext(tag_paragraph(proto_p, close_tag))


def add_quote_run(par, tag):
    # Extra italic run after the main text, for the evidence quote.
    run = copy.deepcopy(par.runs[0]._r)
    par.runs[-1]._r.addnext(run)
    quote = par.runs[-1]
    quote.text = tag
    quote.italic = True


def build():
    doc = Document(SRC)
    body_proto = find(doc, "Two or three sentences")._p  # plain body paragraph

    set_text(find(doc, "Meeting title goes here"), "{{ title }}")
    remove(find(doc, "Project, team or customer name"))

    # Details table: only fields the pipeline knows.
    details = doc.tables[0]
    cells = [
        (0, 0, "Date: ", "{{ date }}"), (0, 1, "Time: ", "{{ time }}"),
        (1, 0, "Duration: ", "{{ duration }}"), (1, 1, "Generated: ", "{{ generated }}"),
        (2, 0, "Source file: ", "{{ source_file }}"), (2, 1, "Models: ", "{{ models }}"),
    ]
    for r, c, label, tag in cells:
        runs = details.rows[r].cells[c].paragraphs[0].runs
        runs[0].text, runs[1].text = label, tag
    attendees = details.rows[3]
    attendees.cells[0].paragraphs[0].runs[1].text = "{{ attendees }}"
    attendees._tr.addprevious(tag_row(attendees._tr, "{%tr if attendees %}"))
    attendees._tr.addnext(tag_row(attendees._tr, "{%tr endif %}"))

    remove_between(doc, "Agenda", "Summary")
    remove_between(doc, "Key discussion points", "Decisions")

    # Summary
    summary_head, summary_text = find(doc, "Summary"), find(doc, "Two or three sentences")
    set_text(summary_text, "{{ summary }}")
    wrap_paragraphs(summary_head._p, summary_text._p, '{%p if "summary" in show %}', "{%p endif %}", body_proto)

    # Decisions and open questions: one list item looped over the data.
    def list_block(heading_text, rename, key, var, item_text, last_text=None):
        head = find(doc, heading_text)
        if rename:
            set_text(head, rename)
        items = [p for p in top_paragraphs(doc) if p.style.name == "List Paragraph" and p.text.startswith(item_text)]
        item, extra = items[0], items[1:]
        remove(*extra)
        set_text(item, "{{ %s.text }}" % var)
        add_quote_run(item, "{{ %s.quote_text }}" % var)
        item._p.addprevious(tag_paragraph(body_proto, "{%%p for %s in %s %%}" % (var, key)))
        item._p.addnext(tag_paragraph(body_proto, "{%p endfor %}"))
        none = copy.deepcopy(body_proto)
        Paragraph(none, None).runs[0].text = "{{ none_text }}"
        end = item._p.getnext()  # the endfor tag
        end.addnext(tag_paragraph(body_proto, "{%%p if not %s %%}" % key))
        end.getnext().addnext(none)
        none.addnext(tag_paragraph(body_proto, "{%p endif %}"))
        return head._p, none.getnext()

    first, last = list_block("Decisions", None, "decisions", "d", "Decision made")
    wrap_paragraphs(first, last, '{%p if "decisions" in show %}', "{%p endif %}", body_proto)

    # Action items: header row + one looped row; the Status column has no data, so drop it.
    table, head = doc.tables[1], find(doc, "Action items")
    grid = table._tbl.tblGrid.findall(qn("w:gridCol"))
    freed = int(grid[4].get(qn("w:w")))
    grid[4].getparent().remove(grid[4])
    grid[1].set(qn("w:w"), str(int(grid[1].get(qn("w:w"))) + freed))
    for row in table.rows:
        tcs = row._tr.findall(qn("w:tc"))
        tcs[4].getparent().remove(tcs[4])
        w = tcs[1].tcPr.find(qn("w:tcW"))
        w.set(qn("w:w"), str(int(w.get(qn("w:w"))) + freed))
    for row in table.rows[2:]:
        row._tr.getparent().remove(row._tr)
    data = table.rows[1]
    for cell, tag in zip(data.cells, ["{{ a.n }}", "{{ a.task }}", "{{ a.owner }}", "{{ a.due }}"]):
        set_text(cell.paragraphs[0], tag)
    add_quote_run(data.cells[1].paragraphs[0], "{{ a.quote_text }}")
    data._tr.addprevious(tag_row(data._tr, "{%tr for a in action_items %}"))
    data._tr.addnext(tag_row(data._tr, "{%tr endfor %}"))
    none = copy.deepcopy(body_proto)
    Paragraph(none, None).runs[0].text = "{% if not action_items %}{{ none_text }}{% endif %}"
    table._tbl.addnext(none)
    wrap_paragraphs(head._p, none, '{%p if "action_items" in show %}', "{%p endif %}", body_proto)

    first, last = list_block("Open questions", "Open questions", "open_questions", "q", "Open question or risk")
    remove(find(doc, "Next meeting:"))
    wrap_paragraphs(first, last, '{%p if "open_questions" in show %}', "{%p endif %}", body_proto)

    doc.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    build()
