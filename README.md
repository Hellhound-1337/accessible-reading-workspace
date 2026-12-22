# Accessible Reading Workspace

Make a document easier to navigate without losing the page it came from. Read with keyboard controls, source-linked notes and local narration cues.

## Run locally

Use Python 3.12 and the standard library. Run from this directory. 

    python3.12 -B a10.py library ./new-reading-library --source fixtures/forge/field-journal.txt --source fixtures/forge/tidal-learning.html

Open the generated local index; close the tab to stop.

## Demonstration

Open new-reading-library/index.html, navigate source text by keyboard, and inspect a source-linked note. Installed narration varies by OS.

## Keep position, notes and audio attached to the source

The offline builder converts supplied text or a supported HTML file into a browser library. Lines, selections and notes are stored against the reading source rather than an arbitrary visual page number. Optional narration segments a selected source; the audio audit uses positions and tracks the generated artifact, rather than promising that a highlight proves the spoken word was understood. This lets navigation and narration be tested separately.

The earlier browser capture shows restored position and an exact-line note. One listener correctly repeated three of four original lines; one word was unclear even after replay. A distinct seven-word line at slower speed was repeated exactly. These are separate limited checks, not evidence that slowing speech solves general intelligibility. Next work should measure navigation and comprehension across independently selected users, browsers, reader modes and installed voices.

**Reproduce:** With Python 3.12 run `python3.12 -B a10.py library ./new-reading-library --source fixtures/forge/field-journal.txt --source fixtures/forge/tidal-learning.html`. Open new-reading-library/index.html, move with the keyboard, create a source note, switch and return to the original document. Close the tab to finish. Optional native narration depends on a supported installed voice; no screen-reader or WCAG claim.

## Checkout map

- [a10.py](a10.py)
- [fixtures/forge/tidal-learning.html](fixtures/forge/tidal-learning.html)

## Case study

[Portfolio case index](https://opposite-pudding-f4d.notion.site/Will-Patel-Projects-Life-Selected-Cases-43d98b9d1809817ba545c5c5d28013b0)

## Sources and redistribution

Portfolio demonstration. Copyright remains with the author; no public reuse license has been granted. See source notices for third-party data.
