# Accessible Reading Workspace

Leave a note on a line of text, switch documents and come back. The reader should take you back to the same passage, even when the page layout changes.

## Run locally

Use Python 3.12 and the standard library. From the repository root, choose a fresh output directory for the two bundled documents.

    python3.12 -B a10.py library ./new-reading-library --source fixtures/forge/field-journal.txt --source fixtures/forge/tidal-learning.html

Open `new-reading-library/index.html` locally. Navigate by keyboard, save a note and switch between documents. Check that the note still sits on the right line when you return. Close the tab to finish.

## Reading position and narration

The reader ties notes and selections to the source. Optional narration depends on the operating system and a supported installed voice.

One listener repeated three of four lines exactly. A word remained unclear after replay. A different seven-word sample at a slower rate came through clearly. Since both the text and speed changed, that result cannot isolate the effect of pace. These checks establish neither screen-reader compatibility nor WCAG conformance.

## Source files

- [a10.py](a10.py)
- [fixtures/forge/tidal-learning.html](fixtures/forge/tidal-learning.html)

[View the case study in Notion (access required)](https://app.notion.com/p/43298b9d18098128ab0bf673d9e115ca)

## Sources and redistribution

Private review snapshot; no public distribution license is granted here.
