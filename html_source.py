"""Extract a deliberately limited, inert outline from an authorized UTF-8 HTML export."""
from html.parser import HTMLParser


class Outline(HTMLParser):
    BLOCKS = frozenset("h1 h2 h3 h4 h5 h6 p li blockquote figcaption dt dd".split())
    OMIT = frozenset("head script style template noscript iframe object svg math audio video form".split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.blocks = []
        self.parts = []
        self.omitted = []

    def flush(self):
        text = " ".join("".join(self.parts).split())
        if text:
            if len(self.rows) >= 4000:
                raise ValueError("HTML contains over 4,000 reading sections.")
            self.rows.append((self.blocks[-1], text))
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        hidden = "hidden" in attrs or (attrs.get("aria-hidden") or "").lower() == "true"
        void = tag in {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
        if self.omitted or tag in self.OMIT or hidden:
            if not void:
                self.omitted.append(tag)
            return
        if tag in self.BLOCKS:
            self.flush()
            self.blocks.append(tag)
        elif tag == "br" and self.blocks:
            self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.omitted:
            if tag in self.omitted:
                while self.omitted.pop() != tag:
                    pass
            return
        if tag in self.blocks:
            # Emit this block before returning to its enclosing supported
            # block. Inline text after a nested list/paragraph retains its
            # position and its outer block kind.
            self.flush()
            while self.blocks.pop() != tag:
                pass

    def handle_data(self, data):
        if self.blocks and not self.omitted:
            self.parts.append(data)


def html_outline(raw):
    parser = Outline()
    parser.feed(raw.decode("utf-8-sig"))
    parser.close()
    parser.flush()
    if not parser.rows:
        raise ValueError("HTML has no supported paragraphs, headings or list text; use an accessible export or UTF-8 text.")
    return ("\n".join(text for _, text in parser.rows).encode(),
            [tag for tag, _ in parser.rows])
