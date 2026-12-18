# impose

Imposition for commercial print.

`impose` arranges finished pages onto press sheets. It works from the page
boxes a print-ready PDF already carries — TrimBox is the finished page,
BleedBox is the margin that gets trimmed away — and targets a press profile it
knows, or one you describe: its sheet, the border it cannot image, and the edge
the grippers hold.

> **Status: complete.** Every schema, the fitting, the marks and furniture,
> creep, PDF/X passthrough and the slug line all work from the library and the
> command line. See [Roadmap](#roadmap) for what is built.

## Why this exists

It began as a fork of [pdfimpose](https://framagit.org/spalax/pdfimpose), and
an audit of that codebase found the foundation unsound for press work:

- **Every dimension was 0.375% too large.** It measured in TeX points
  (1 inch = 72.27) and wrote PDF points (1 inch = 72). A 470 mm press sheet was
  described as 471.76 mm.
- **Trim marks were DeviceRGB black**, so they separated onto the black plate
  alone and gave the cutter no cross-plate reference.
- **The imageable area was centred on the sheet**, which no press does — the
  grippers hold the lead edge, and that strip is not the same as the tail.
- **Page order could not be tested** without rendering a PDF and comparing
  pictures, so ordering bugs were invisible.

Those are foundation problems, not surface ones, so this is a rewrite rather
than a patch. No code is shared with pdfimpose; the schemas are written from
the printing domain and the geometry from the ISO and PDF specifications.

## Design

**Everything is in PDF points.** One inch is 72 points and there is no other
point. Sheets are tabulated in the unit their standard defines them in, so
`letter` is exactly 612 × 792 and SRA3 exactly 320 × 450 mm.

**Geometry is PDF-native** — origin bottom-left, y upward, the same convention
as every box in a print-ready file. Conversion to a rendering library's
convention happens once, at the boundary.

**Ordering is separated from geometry.** A schema returns a `Plan`: which
source page sits in which cell of which surface, as integers. That is checkable
without producing a PDF at all:

```python
>>> print(plan.describe())
sheet 1 front
     4    1
sheet 1 back
     2    3
```

`Plan.validate()` then asserts every page is imposed exactly once — the check
that catches an off-by-one before it becomes a silent blank page in a bound
book.

**The page is the printable area, not the sheet.** By default the output page
is the part of the sheet the press can actually image — 310 × 450 mm on an
Indigo 5000, not the 320 × 470 mm sheet. A form that fits the page is a form
that runs, so an operator can judge a job by opening it, and the press
positions the smaller page on its own paper. `--page sheet` gives the physical
sheet with its unprintable border.

**Presses have a gripper edge.** A `Press` carries asymmetric margins and the
edge that feeds first. On an Indigo 5000 that is 12 mm at the lead edge and
8 mm at the tail. A form that will not fit is turned; the sheet never is,
because the gripper edge is fixed with respect to the machine.

**The form can pin to the side guide.** By default it is centered in the
imageable area, and the spare margin is split. `--lay left` or `--lay right`
puts the form against that side and against the gripper, which is how a press
with a side guide registers. The spare then sits at the tail and the far side.
Turning the form to make it fit still turns the form, and the gripper stays
the lead edge of the sheet.

```bash
impose nup cards.pdf --lay left
```

A side guide stands across the lead edge, so pinning to one asks the grippers
to be at the head or the tail. On a press fed from a side there is no left or
right guide to pin to, and saying so is refused rather than quietly centred:

```
$ impose nup cards.pdf --lay left --gripper left
impose: A left gripper has no left or right side guide. The side guide stands
across the lead edge.
```

**Pages are turned if that is what fits.** Six A6 pages will not go on an
Indigo upright — two across by three down is 462 mm tall against a 450 mm
imageable area — but the same six fit comfortably on their sides, at 310 × 333
mm. `orientation="auto"` tries upright first and turns the pages if it must, and
the summary says which it settled on — `(2 × 4 turned)` against `(2 × 2
upright)`, in the same words `impose fit` uses to predict it. Binding schemas
are never turned automatically, because moving the fold turns a side-bound
booklet into a top-bound one — and a signature, which folds on both axes, has
twice the reason. The whole **form** may still be turned on the sheet, which
moves nothing relative to the folds.

**Gutters follow the binding.** Cut work defaults to 4 mm between pieces —
what a guillotine needs to come down without shaving a neighbour. A folded
spread defaults to none: its two pages meet across the fold, and a gap there is
a gap in the middle of the reader's page. `--gutter` overrides either.

**Bleed is capped, not requested.** `--bleed` says the most to place, and the
default is 2 mm. Artwork arriving with 5 mm is shaved to 2; artwork with 1 mm
keeps its 1; artwork with none stays with none, because bleed that is not in
the file cannot be manufactured. On a small sheet the difference is real estate
the job gets instead.

**Every page the same size and the same way up.** A grid has one cell size, so
a publication that mixes finished sizes, orientations or TrimBox offsets is not
imposed — it is named and refused. This is an artwork acceptance test, not a
limitation waiting to be lifted: a landscape table dropped into a portrait
booklet, or a gatefold twice the width, is a different product and belongs on
its own sheet. The refusal says which page and what is wrong with it, in terms
that can go back to whoever supplied the file:

```
Page 4 has a finished size of 148 × 105 mm and page 1 has 105 × 148 mm -- the
same size turned the other way. Every page must be the same size and the same
way up to go on one grid.

Page 3 has a finished size of 148 × 105 mm and page 1 has 105 × 148 mm -- the
same size, but page 3 carries /Rotate 90 and page 1 carries 0, so they read
the other way up from each other.

Page 3 is the right size, 105 × 148 mm, but its TrimBox sits at a different
place on the sheet than page 1 -- 2 × 2 mm away.
```

Sizes are compared to a hundredth of a point. PDF writes coordinates to six
decimal places, so a width obtained by subtracting two of them carries rounding
— comparing exactly once reported two identical pages as different sizes and
hid the real fault behind it.

**A size the file never gave is not guessed at.** TrimBox is the finished page,
and a file that carries none has not told us the one measurement imposition
depends on. The specification's defaults still yield a rectangle — CropBox, and
MediaBox behind that — but that rectangle is whatever the artwork was drawn on,
which on a file carrying bleed or a slug is bigger than the finished page. The
marks would then go around the artwork instead of around the page, and nothing
about the sheet looks wrong until it is cut. So the job stops at the command:

```
$ impose nup client-artwork.pdf
impose: Page 1 carries no TrimBox, so the file does not say what the finished
page measures. Its MediaBox is 123 × 166 mm, which includes whatever bleed and
slug the artwork carries. Add a TrimBox to say what the finished size is, or
ask for the MediaBox explicitly if 123 × 166 mm is the finished page.
```

The size that would have been assumed is named, and so is the box it came from,
because that is what says whether the file is merely missing a box or is the
wrong artwork altogether. `impose fit` refuses the same file for the same
reason: it would be answering how many fit from the same guess.

A file that declares a BleedBox and no TrimBox is told more plainly, because it
has said where its bleed is and not where its page is, so the size on offer is
certainly too big. A PDF/X file is told that the standard it claims requires
the box, because then the fault is in the export rather than in the hand-off.
Neither of those is pointed at the MediaBox: one has said that size is bigger
than its page, and the other has broken the standard it claims, so the option
below would be advice to impose a size already known to be wrong.

**Two populations, one missing box.** On an office export, a print-to-PDF or a
scan, the MediaBox genuinely is the finished page: Word, Chrome, reportlab and
a scanner all write one box and nothing else, and the file is missing the
declaration rather than the page. On a file that went through a flattener, a
compressor or a page-extraction tool, the MediaBox is the page plus whatever
was drawn around it, and the box it lost is the one that said so. Nothing in
the file tells those apart, so the refusal is the default — and
`--trim-from mediabox` is the operator saying which this is:

```
$ impose nup scan.pdf --trim-from mediabox
impose: warning: No TrimBox on all 8 pages: the finished size 210 × 297 mm was
taken from the MediaBox, as this run asked. Check it is the finished page and
not the sheet the artwork was drawn on, which carries whatever bleed and marks
came with it.
n-up: 8 pages onto 2 sheet(s) at 2 up (1 × 2 turned), page 310 × 450 mm on
indigo-5000; finished page 210 × 297 mm
```

It takes the size from the MediaBox and not from the CropBox the specification
would have fallen back to, because a CropBox is a view somebody set in a reader
and nobody asked for that one. A page that does carry a TrimBox is read off it
as usual; the option answers a question such a file already answered.

The size it took is printed rather than assumed in silence, because the
operator opting in is usually right about an office export and occasionally
very wrong about a converted file, and only the number tells them apart: 210 ×
297 mm is a page, 216 × 303 mm is a page with bleed on it. The note survives
`--quiet`, and a PDF/X file earns a second sentence saying the standard it
claims required the box it is missing.

It is a per-run option. `--record` does not write it into the job file, and a
job file naming `trim_from` is refused as a field a job does not have, because
a stored job is run again tomorrow by a hot folder on whatever arrives — where
it would mean "assume a finished size for every file", including the one whose
boxes a converter dropped. Recording a run that used it says so:

```
$ impose nup scan.pdf --trim-from mediabox --record scan.json
impose: warning: --trim-from mediabox applies to this run only and is not in
scan.json. That job will refuse a page with no TrimBox, as any stored job does.
```

A folder that takes nothing but office exports is the case where this is a
nuisance rather than a safeguard — and the answer is `--expect-size`, which
makes the standing instruction checkable rather than merely standing. See
[Running from a watched folder](#running-from-a-watched-folder).

**Bleed is not invented.** Where two pages meet at a spine they share one cut
line, so bleed is shaved to nothing there and the two trims are snapped onto
one coordinate. Where a file declares no BleedBox, the answer is no bleed — the
space between TrimBox and CropBox is just as likely to be the supplier's own
slug and marks, and placing those into a gutter is worse than placing nothing.

## Command line

One job of each schema, then the machine, where the form sits, a cutter path,
and a control strip. The press file is written beside the input, with
`-imposed` on the name: `book.pdf` becomes `book-imposed.pdf`.

```bash
# Saddle stitch: sheets nested, stapled through the fold.
impose saddle book.pdf

# Perfect binding: 16-page sections, gathered and glued, on the larger Indigo.
impose perfect novel.pdf --section-pages 16 --press indigo-7000

# N-up: four pages to a side, the sheet left whole.
impose nup report.pdf --up 2x2

# Cut and stack: both sides, then cut into stacks that reassemble in order.
impose cutstack manual.pdf --up 2x2 --flip long-edge

# Step and repeat: one card, repeated to fill the sheet. Marks in black only.
impose steprepeat card.pdf --marks black

# Signature: one sheet folded to sixteen pages, sections gathered.
impose signature book.pdf --section-pages 16

# Cover wrapped around the novel. The spine is the thickness of the text block.
impose cover novel.pdf --paper-caliper 0.1mm --hinge 5mm

# A card and a flyer on one sheet, each at its own size.
impose gang jobs.pdf --gutter 4mm

# A machine there is no profile for: its sheet, and the border it cannot image.
impose nup cards.pdf --up 2x2 --press 330mmx482mm \
    --margins bottom=12mm,top=6mm,left=5mm,right=5mm

# Pin the form to the side guide. The spare falls to the tail and the far side.
impose nup cards.pdf --lay left

# A closed outline around each piece, for a Zünd or a Kongsberg.
impose nup cards.pdf --cut

# The same path, named for the tool the cutter already has.
impose gang cards.pdf --cut --cut-name "Through Cut"

# A licensed control strip, embedded whole at the tail, at its own size.
impose nup cards.pdf --strip wedge.pdf
```

`--dry-run` shows the page order and sheet count without writing the press
file:

```
$ impose saddle book.pdf --dry-run
sheet 1 front
    16    1
sheet 1 back
     2   15
...
  saddle-stitch: 16 pages onto 4 sheet(s) at 2 up (2 × 1 upright),
  page 310 × 450 mm on indigo-5000; finished page 105 × 148 mm
```

`--proof` writes the sheet an operator signs. Each surface is a page at the
size the press file will be, with the folio in its cell, turned the way that
page is turned, a blank named `blank`, and a fold drawn dashed. None of the
artwork is in it, so it is the order and not the job:

```bash
impose saddle book.pdf --dry-run --proof          # -> book-proof.pdf
impose saddle book.pdf --proof book-proof.pdf     # proof and press file
```

Refusals are sentences:

```
$ impose nup report.pdf --up 4x4
impose: The imposed form is 614 × 442 mm (trims 604 × 432 mm, 2 mm bleed per
edge, 5 mm for marks per edge), and the imageable area is 310 × 450 mm. It does
not fit either way round, and misses by 164 mm. Fewer pages per sheet, a
smaller gutter, or shorter marks would each make room.
```

Every command and option is listed below.

## Command line reference

```
impose SCHEMA INPUT [options]     impose a document
impose fit SIZE|PDF [options]     how many fit, with or without a file
impose presses                    list the press profiles
impose run JOB [PDF] [options]    impose a stored job, or a file by its policy
```

Sizes and lengths accept `mm`, `cm`, `in`, `pt`, `pc`, or a bare number meaning
PDF points. One inch is 72 points. Paper names work anywhere a size does: `A4`,
`SRA3`, `letter`, `tabloid`, and the rest of the ISO A/B/C, RA/SRA and ANSI
series.

### Schemas

| command | binding | grid |
|---|---|---|
| `impose saddle` | nested, stapled through the fold | fixed 2-up spread |
| `impose perfect` | sections gathered, spine glued | fixed 2-up spread |
| `impose nup` | none; read as a stack | yours, or chosen |
| `impose cutstack` | none; cut into stacks | yours, or chosen |
| `impose steprepeat` | none; cut apart | yours, or chosen |
| `impose signature` | one sheet folded twice or more, gathered | powers of two, or chosen |
| `impose cover` | wrapped around a perfect-bound block | one flat: back, spine, front |
| `impose gang` | none; cut apart | packed from each page's own size |

### Options every schema takes

| option | default | what it does |
|---|---|---|
| `INPUT` | — | the PDF to impose |
| `-o`, `--output FILE` | `INPUT-imposed.pdf` | where to write |
| `--record FILE` | off | write this job as JSON, then impose it; `impose run` imposes that file again |
| `--press NAME` | `indigo-5000` | press profile; see `impose presses`. A size such as `320mmx450mm` names a machine there is no profile for |
| `--sheet SIZE` | the press maximum | run a smaller sheet than the press takes |
| `--imageable SIZE` | from the profile | the part of the sheet that can carry ink, centred in it |
| `--margins SPEC` | from the profile | the border the press cannot image: `5mm`, or `bottom=12mm,top=5mm`; an edge not named keeps the profile's |
| `--gripper {bottom,top,left,right}` | from the profile | which edge the grippers hold, and so goes in first |
| `--page {imageable,sheet}` | `imageable` | what the output page is |
| `--trim-from {trimbox,mediabox}` | `trimbox` | where a finished size comes from on a page with no TrimBox. `mediabox` imposes it from the MediaBox and says what size that was. This run only; not recorded in a job |
| `--expect-size SIZE` | off | the finished size every page is supposed to be, as `A4` or `105mmx148mm`. Another size is refused, naming both. What makes `--trim-from mediabox` safe as a folder's standing policy. Recorded in a job |
| `--damaged {refuse,recover}` | `refuse` | what to do with a file whose page count cannot be trusted: a cross-reference table that had to be reconstructed — which is what a file still being copied needs — or a page tree with something in it that is not a page. `recover` imposes what can be read and says how much that was. This run only |
| `--overwrite` | off | replace the press file, proof or job file if one is already at that name. Without it an existing file is refused. This run only |
| `--bleed LENGTH` | `2mm` | most bleed to place; caps what the artwork brought |
| `--gutter LENGTH` | `4mm` cut, none folded | space between pages, for the knife (`--gutters` also accepted) |
| `--marks {registration,black,none}` | `registration` | colour of cut and fold marks |
| `--mark-offset LENGTH` | `2mm` | gap between the trim and the start of a mark |
| `--mark-length LENGTH` | `3mm` | how long each mark is |
| `--mark-width LENGTH` | `0.25pt` | stroke width |
| `--registration` | off | bullseye on each side of the form |
| `--colour-bar` | off | ink patches along the tail (`--color-bar` also accepted) |
| `--cut` | off | a closed path around each piece, for a cutter (`nup`, `cutstack`, `steprepeat`, `gang`, `cover`) |
| `--cut-name NAME` | `CutContour` | the spot colour the cutter is set to pick up |
| `--strip FILE` | off | a licensed control strip, embedded whole at the tail, at its own size |
| `--slug` | off | a line in the side margin saying what the sheet is |
| `--slug-size POINTS` | `8` | text size for that line |
| `--repeat auto\|COLUMNSxROWS` | off | several complete copies of a bound job on one sheet (`saddle`, `perfect`, `signature`) |
| `--fold {auto,none,vertical,horizontal}` | `auto` | whether the pages being placed fold, and which way |
| `--orientation {auto,upright,turned}` | `auto` | how pages sit in their cells |
| `--lay {center,left,right}` | `center` | centered in the imageable area, or pinned to that side guide and the gripper |
| `--proof [FILE]` | off | a sheet with the folio in each cell, for signing off the order. With no file, `INPUT-proof.pdf`. With `--dry-run`, only the proof is written |
| `-n`, `--dry-run` | off | show the page order and sheet count; write no press file |
| `-q`, `--quiet` | off | say nothing on success; warnings still go to stderr |

### Options for particular schemas

| option | schemas | default | what it does |
|---|---|---|---|
| `--up COLUMNSxROWS` | `nup`, `cutstack`, `steprepeat`, `signature` | chosen for you | pages across and down; on `signature`, cells before folding, so both are powers of two |
| `--sides N` | `nup`, `cutstack`, `steprepeat` | 2, or from the page count for `steprepeat` | 1 for fronts only, 2 for a front and a back |
| `--flip {long-edge,short-edge}` | `cutstack`, `steprepeat`, `signature` | `long-edge` | which way the press turns the sheet for the back |
| `--section-pages N` | `perfect`, `signature`, `cover` | `4` for perfect and cover | pages per section; on `signature`, an alternative to `--up`. On `cover`, leaves added to finish a section are in the spine |
| `--folded` | `perfect` | off | make each section by folding one sheet rather than nesting several |
| `--fold-style {head-to-head,foot-to-foot}` | `signature` | `head-to-head` | which way the sheet folds across itself |
| `--paper-caliper LENGTH` | `saddle`, `perfect`, `signature`, `cover` | off | one sheet's thickness. Turns on creep; for `cover`, it is the text stock the spine is built from, and it is required |
| `--hinge LENGTH` | `cover` | none, or the cover caliper | score allowance on each side of the spine |
| `--cover-caliper LENGTH` | `cover` | off | thickness of the cover stock, used as the hinge when `--hinge` is omitted. Not added to the spine |
| `--glue LENGTH` | `cover` | none | glue film added to the spine panel |
| `--artwork FILE` | `cover` | a labelled template | the flat, already at the calculated size: one page outside, or two outside and inside |
| `--grind LENGTH` | `perfect`, `signature` | none | paper milled off the binding edge of each leaf. The pages retreat from the spine by this; the bulk does not change |
| `--lap LENGTH` | `perfect`, `signature` | none | extra paper on the foot of each sheet's low folio, for the folder to grab. Trimmed off |
| `--no-collation` | `perfect`, `signature` | marks on | leave off the stepped collation mark and the signature letter |
| `--max-nested-sheets N` | `saddle` | `15` | how many sheets will staple |

`saddle` and `perfect` have no `--up`: a spread is two pages by definition, and
asking for another grid is refused rather than quietly ignored. They have no
`--sides` either — a bound book is printed both sides.

They have no `--flip`, and `signature` does. Both of them assume the turn a
folded spread needs — across the fold, so the two halves of a leaf meet — and
there is nothing else a spread can be turned for. A signature's order is
derived by folding the sheet rather than tabulated, and that model has to be
told which way the press turns it: either turn gives a signature that reads,
but not the same imposition. Set the wrong one and every page is backed by the
wrong neighbour, exactly as on a sheet that gets cut:

```
$ impose signature book.pdf --up 2x2 --dry-run --flip long-edge
sheet 1 back
     3*    6*
     2    7

$ impose signature book.pdf --up 2x2 --dry-run --flip short-edge
sheet 1 back
     7    2
     6*    3*
```

Read it off the duplex setting on the press.

`--sides` reads the same at the terminal for all three, and means two things
underneath. `steprepeat` counts the sides of an **item**, which is how it tells
a two-page document of one card from a one-page document of two. `nup` and
`cutstack` count the sides of the **sheet**: `--sides 1` prints fronts only,
which is what single-sided work on a duplex press needs if it is not to waste
half the sheets.

`nup` has no `--flip`. Its sheet is read as a stack and never cut, so both
sides are laid out in plain reading order and the press does the turning;
offering a choice would imply the back has to be mirrored, which is exactly the
mistake that backs every page against the wrong neighbour.

### `impose fit`

Answers how many pieces go on a sheet, and what an order wastes. Give it a
size when there is no file yet, or a PDF once there is: the finished size comes
off the TrimBox and the page count stands in for the quantity.

| option | default | what it does |
|---|---|---|
| `SIZE_OR_PDF` | — | finished size (`A6`, `90mmx50mm`) or a PDF to measure |
| `--schema NAME` | flat piece | answer for the schema that would be run |
| `-n`, `--quantity N` | none | pieces wanted; adds sheet counts and waste |
| `--press NAME` | `indigo-5000` | press profile, or a size such as `320mmx450mm` |
| `--sheet SIZE` | the press maximum | sheet to run |
| `--imageable SIZE` | from the profile | the part of the sheet that can carry ink, centred in it |
| `--margins SPEC` | from the profile | the border the press cannot image |
| `--gripper {bottom,top,left,right}` | from the profile | which edge the grippers hold |
| `--gutter LENGTH` | `4mm` | gap between pieces |
| `--marks {registration,black,none}` | `registration` | `none` reserves no room for marks |
| `--mark-offset LENGTH` | `2mm` | gap between the trim and the start of a mark |
| `--mark-length LENGTH` | `3mm` | how long each mark is |
| `--bleed LENGTH` | `2mm` | bleed to allow room for |
| `--trim-from {trimbox,mediabox}` | `trimbox` | where a finished size comes from when the PDF's pages carry no TrimBox |
| `--allowance LENGTH` | from the marks and bleed | override the room kept clear each edge |

`fit` takes the same mark options as the schemas and works the allowance out
itself, so quoting how many fit and then imposing them cannot disagree:

```
$ impose fit A6 --gutter 4mm                          # 5 mm reserved
  8 up, 2 × 4 turned, form 300 × 432 mm

$ impose fit A6 --gutter 4mm --mark-length 5mm        # 7 mm reserved
  4 up, 2 × 2 upright, form 214 × 300 mm
```

Marks and bleed are not added together: layout reserves whichever reaches
further on an edge, so a 3 mm bleed behind a 5 mm mark reach needs 5 mm, not 8.
`--allowance` overrides both, and is rarely what you want.

#### Fitting a document

Given a PDF instead of a size, `fit` reads the finished size off the TrimBox
and the bleed off the BleedBox, so the answer is the one imposing that same
file will reach:

```
$ impose fit book.pdf --schema nup
book.pdf, 139.7 × 215.9 mm on indigo-5000, imageable 310 × 450 mm
  4 up, 2 × 2 upright, form 283.4 × 435.8 mm  ->  4 sheet(s), 0 wasted   <- run this
  3 up, 1 × 3 turned, form 215.9 × 427.1 mm  ->  6 sheet(s), 2 wasted
```

`--schema` matters because the schemas do not all repeat the same thing. The
flat ones repeat a finished page. The bound ones repeat a **spread**: a
saddle-stitched sheet carries two pages butted at the spine and folds down the
middle, so what has to fit twice for two booklets to share a sheet is the pair,
not the page.

```
$ impose fit book.pdf --schema saddle
book.pdf, 279.4 × 215.9 mm spread (139.7 × 215.9 mm page) on indigo-5000, imageable 310 × 450 mm
  2 booklets per sheet, 1 × 2 upright, form 279.4 × 435.8 mm
  1 booklets per sheet, 1 × 1 turned, form 215.9 × 279.4 mm

  2 booklets fit one sheet. The binding fixes the grid, so run it in two passes:
    impose saddle book.pdf --sheet fit --marks none -o forms.pdf
    impose steprepeat forms.pdf -o sheets.pdf
  The second pass chooses its own grid; it should reach the same 1 × 2.

  Each booklet is 4 sheet(s) of that form, so an order of N booklets runs 4 × ceil(N ÷ 2) sheets.
```

The quantity is only read off the file where the pages are dealt across the
cells. Step and repeat fills every sheet with the same item however many are
wanted, and a bound job's quantity is booklets ordered, which the file never
says — neither has a quantity to take from a page count.

`--mark-width` is accepted here for symmetry with the schemas, so the same
flags can be pasted to both, but a stroke width cannot change how many pieces
fit and it is ignored.

Note that `-n` means `--quantity` here and `--dry-run` on the schemas. `fit`
never writes a file, so it has no dry run to ask for.

Without a quantity the arrangements are listed as they pack. With one they are
costed and ordered by what the job actually takes — fewest sheets first, then
least waste.

### Exit codes

| code | meaning |
|---|---|
| `0` | done |
| `1` | the job cannot be imposed as described: unknown press, form will not fit, a size that does not match |
| `2` | the arguments do not parse |
| `3` | the source cannot be used: missing, unreadable, still being copied, no pages, a page of no stated size |
| `4` | the destination refuses: a file already there, a directory that is not, the output naming the input |
| `70` | impose itself went wrong: an exception nothing in it expected |

The split is about who fixes it. A `3` is a file to send back or wait for and a
`1` is a job to describe differently, so neither is worth running again
unchanged; a `4` is a shelf somebody has to clear, and once they have, the same
command works. Something driving this unattended wants those three apart, which
is what the numbers are for — they come from the kind of failure and never from
the message, because the messages here get reworded whenever a better sentence
turns up.

Every one of them is a sentence on stderr beginning `impose: `. `70` is the
only one with a traceback after its sentence, because it is the only one that
is a bug in impose, and the stack is the useful part of the report:

```
impose: this is a fault in impose, and not in the file or in the way the job is described: TypeError: unhashable type: 'Size'. Running it again unchanged will do the same. What follows is the part to send to whoever maintains impose.
Traceback (most recent call last):
  ...
```

It has a number of its own for what the number is not. Python's own answer to
an exception nobody caught is `1`, which here means a job described wrongly,
and a watched folder files a `1` as something to send back to the customer.
`70` is `EX_SOFTWARE` from BSD's `sysexits.h`. None is known: the two places
a damaged file used to reach are a `3` now, and this is what the next one
will be until it is found.

A run stopped from outside is not one of these, because impose did not decide
it: being killed is `128 +` the signal, exactly as a shell reports it, so
SIGTERM is `143` and Ctrl-C is `130`. Both still print their one sentence, and
both take the half-written press file with them.

Before version 0.2 a missing or unreadable source exited `1`. Anything testing
for non-zero is unaffected.

Warnings — a book too thick to staple, a colour bar left off because a control
strip took its place — go to stderr and do **not** change the exit code. The job still runs; it is
your press and your stapler. `--quiet` suppresses the summary, never a
warning.

### Worked examples

```bash
# A magazine on the default press, with creep for 100 micron stock
impose saddle magazine.pdf --paper-caliper 0.1mm

# Check the page order before committing anything
impose saddle magazine.pdf --dry-run

# A paperback in 16-page sections, each one sheet folded three times.
# Needs a page small enough: a quarter-letter book folds to 16, a
# half-letter one only to 8. `impose fit --schema signature` says which.
impose perfect novel.pdf --section-pages 16 --folded

# Two whole booklets to a press sheet, cut apart after folding
impose saddle booklet.pdf --repeat auto

# The same thing said as a fold grid
impose signature novel.pdf --up 4x2

# ...or with the biggest signature the press can fold, chosen for you
impose signature novel.pdf --paper-caliper 0.1mm

# Business cards: how many fit, and what 500 wastes
impose fit 90mmx50mm -n 500

# ...then run them, letting the grid be chosen
impose steprepeat card.pdf --gutter 4mm --marks black

# A6 flyers, eight up on one sheet without being told the grid
impose nup flyers.pdf --gutter 4mm

# Full press furniture for a proofing sheet
impose nup artwork.pdf --registration --colour-bar --slug

# A long document cut into stacks that reassemble in order
impose cutstack manual.pdf --up 2x2 --gutter 3mm

# Cover for an 80-page A5 novel: 0.1 mm text, 5 mm hinges
impose cover novel.pdf --paper-caliper 0.1mm --hinge 5mm

# Pin the form to the side guide and the gripper
impose nup cards.pdf --lay left

# A closed path around each card, named for the cutter's tool
impose nup cards.pdf --cut --cut-name "Through Cut"

# A licensed control strip, embedded whole at the tail
impose nup cards.pdf --strip wedge.pdf
```

## Gang

A book is one finished size, and a mixed file is refused there by name. A gang
is the other job: several sizes on one sheet, cut apart afterwards. It is the
only schema that takes a mixed file — `steprepeat` repeats one item, and `nup`
wants every page the same size — so it is worth reaching for when the sizes
differ, and not otherwise.

Pages are placed in the order the file gives them, left to right, a new row
when the row is full, and a new sheet when the next row does not fit. A page
is not turned to make it fit. The sheet is printed one side, and each item is
a page of the file, so twenty cards are twenty pages.

```bash
impose gang jobs.pdf --gutter 4mm
```

Pieces are packed into the imageable area, so that area decides how many fit
and which piece is too big. A gang takes the same press options as every other
schema — `--press`, `--sheet`, `--imageable`, `--margins`, `--gripper`, under
[Your own machine](#your-own-machine) — and feels a short sheet as a lost row,
since the border is measured from the sheet edges and a short sheet gives up
the tail:

```bash
impose gang jobs.pdf --gutter 4mm --sheet 320mmx340mm
```

```
gang: 16 pages onto 4 sheet(s) at 9 up (3 × 3 upright), page 310 × 320 mm on indigo-5000; finished page 90 × 50 mm
```

Three rows where the full sheet took four, and a fourth sheet to carry what
came off.

Two refusals are the gang's own. A piece that will not fit is named, and
measured against that area less the room the marks and the bleed need:

```
impose: Page 9 is 105 × 148 mm, and the area a gang can use is 140 × 140 mm. It does not fit, and a gang does not turn a page to make it.
```

And `--sheet fit`, which sizes a sheet from one repeated cell for the first
pass of a two-stage job, has no cell to measure when the sizes differ:

```
impose: A form-sized sheet is a grid of one repeated cell, and this gang has 4 finished sizes (90 × 50 mm, 105 × 148 mm, 210 × 99 mm, 148 × 210 mm). --sheet fit has no cell to measure here: give a sheet the press takes, or gang one size at a time.
```

A gang that happens to be one size does have a cell, so it still gets a form.

## A job the shop can store

A command line is gone when the terminal is. `--record` writes the job just
run as JSON, and `impose run` imposes that file. The keys are the options the
command takes, with two that are spelled out rather than negated or prefixed:
`--no-collation` is `"collation": false`, and `--fold-style` is `"style"`.
Paths in the file are read relative to the file, so a folder of jobs can move
with its artwork.

`--trim-from`, `--damaged` and `--overwrite` are the options a job cannot
carry. Each is a judgement about the file in front of somebody, not a standing
instruction to a hot folder, and each is an option of every run — including
`impose run`, which is a run.

A field no schema has is named, and so is one that belongs to a different
schema than the job asks for — the mistake there is usually the schema:

```
$ impose run cards.json
impose: The nup schema takes no 'style'. It is an option of signature.
```

```bash
impose perfect novel.pdf --section-pages 16 --grind 3mm --record novel.json
impose run novel.json
```

```json
{
  "version": 1,
  "source": "novel.pdf",
  "schema": "perfect",
  "section_pages": 16,
  "grind": "3mm"
}
```

Lengths are written the same way as on the command line, or as a bare number
of PDF points — which is what `--record` itself writes, since that is the unit
it holds them in. `"marks"` takes the same three words as `--marks`, and
`"none"` draws no cut marks; any other word is refused at exit 1, where
0.1.0 drew registration marks for it. `"sides"` is read for
every schema; on the schemas that count the sheet's sides rather than an
item's, a recorded job carries the same answer as `"duplex": true` or `false`.
A quote system or a hot folder writes the same file, and the one above is the
whole of a job — the keys left out keep their defaults.

`"expect_size"` is the one check a job carries, written as millimetres:
`"expect_size": "210mmx297mm"`. It belongs in a job for the same reason
`"trim_from"` does not. Stored, `trim_from` would mean *assume a finished size
for every file this folder is ever handed*; stored, `expect_size` means *refuse
any file that is not this size*. One of those is an assumption that stops being
checked and the other is the check. See [Running from a watched
folder](#running-from-a-watched-folder), which is where both of them earn their
keep.

`"press"` is a profile name, and a job that names one reads the profile of the
day it is imposed. A press the profiles do not describe is written out in
full, so the job carries the machine with it:

```json
{
  "version": 1,
  "source": "cards.pdf",
  "schema": "nup",
  "up": "2x4",
  "press": {
    "name": "the-old-heidelberg",
    "sheet": "330mmx482mm",
    "margins": {
      "bottom": "12mm",
      "top": "6mm",
      "left": "5mm",
      "right": "5mm"
    },
    "gripper": "bottom"
  }
}
```

With a sheet of its own, `name` is only a label. Without one, it is a profile
to start from, so `{"name": "indigo-5000", "margins": {"bottom": "15mm"}}` is
that press with the gripper strip this shop measured and its own figures for
the other three edges. `imageable` may be given instead of `margins`, and is
centred in the sheet.

### A stored job keeps working

Every job file carries `"version": 1`. That is the edition of the file, not
of impose, and it is a promise: within an edition a key is never renamed,
removed, or given another meaning, so a job any version of impose wrote is
one every later version reads and imposes the same way. A change that would
break that is a new edition, and the impose that brings it still reads the
old one. A file of an edition this impose does not read is refused by name,
and a folder whose ticket it is refuses to start:

```
impose: nup.json is job version 2. This impose reads version 1.
```

What can change under a stored job is a refusal. A value an earlier version
accepted and imposed wrongly is refused by the version that found out —
0.2.0 refuses a mark colour of `"blak"`, which 0.1.0 drew as registration
marks — and the changelog says so under that version.

`tests/jobs/` holds what each version's `--record` wrote, one job per schema
with every key it writes, and the suite imposes all of them on every run and
checks they land on the sheets they did when recorded. A version adds its
own and never edits an earlier one's.

### A job with no source is a folder's policy

A stored job names its source, which is what makes it a job. A folder is the
other thing: a different file every time, imposed the same way every time.
Leave the source out, and the file comes from the command line —

```console
$ impose run a4-nup.json in/minutes.pdf -o out/minutes.pdf --trim-from mediabox
impose: warning: No TrimBox on all 8 pages: the finished size 210 × 297 mm was
taken from the MediaBox, as this run asked. Check it is the finished page and
not the sheet the artwork was drawn on, which carries whatever bleed and marks
came with it.
  n-up: 8 pages onto 2 sheet(s) at 2 up (1 × 2 turned), page 310 × 450 mm on indigo-5000; finished page 210 × 297 mm
wrote out/minutes.pdf

$ impose run a4-nup.json in/agenda.pdf -o out/agenda.pdf --trim-from mediabox
impose: warning: No TrimBox on all 12 pages: the finished size 210 × 297 mm was
taken from the MediaBox, as this run asked. Check it is the finished page and
not the sheet the artwork was drawn on, which carries whatever bleed and marks
came with it.
  n-up: 12 pages onto 3 sheet(s) at 2 up (1 × 2 turned), page 310 × 450 mm on indigo-5000; finished page 210 × 297 mm
wrote out/agenda.pdf
```

— where the policy those two runs share is the whole of this file:

```json
{
  "version": 1,
  "schema": "nup",
  "up": "1x2",
  "expect_size": "210mmx297mm"
}
```

`-o` and `--proof` are overrides of the same kind, and for the same reason: a
folder cannot write every arrival to the one name a job stored. A job that
does name a source still runs on its own, and naming a file anyway imposes
that one with the job's settings. Paths given on the command line are read
from the terminal's directory, where paths inside a job are read beside the
job.

With nothing to impose, a job that names no source says which of the two it
is:

```console
$ impose run a4-nup.json
impose: a4-nup.json names no source, so it is a folder's policy rather than a
job. Name the file to impose on the command line.
```

This is one of the two ways a folder's policy gets written down. The other is
a line of options in the folder's own `policy.conf`, which is where [a watched
folder](#running-from-a-watched-folder) starts; a job file is the one to reach
for when the policy has a press in it, or gutters, or marks.

## Running from a watched folder

A folder, a watcher, and this command per file that lands in it. That is the
shape most shops want, and it changes nothing about the imposition and
everything about the failures: there is nobody at the terminal to read a
warning, and the only thing the watcher understands is the exit status. What
follows is what impose does so that a folder is safe to leave running, and
`impose/hotfolder/watch-inotify.sh` and `watch-fswatch.sh` beside it are
worked examples of the other half. They ship in the package, so an install
has them: `impose-hotfolder`.

[RUNNING.md](RUNNING.md) is the same ground from the other side: one shop's
procedure for these folders — what they are called, what goes in a policy and
what is left at its default, what a status means at seven in the morning, how
to clear a stuck lock, the seven steps for adding a folder, and the four more
a folder takes when it is open to people outside the shop. Read that one to run a folder, and this
one to know why it refuses what it refuses.

**One folder, one schema, one policy.** Not a constraint impose imposes — a
consequence of the options being per folder. `--expect-size A4` is a statement
about what arrives in *this* folder, and a folder that takes two finished sizes
cannot make it. Two sizes is two folders, and they are cheap.

**The policy is a file in the folder, not a line in the script.** One copy of
a watcher serves every folder, so what a folder is for is written in the
folder — `policy.conf`, read by the script itself and never sourced by a
shell. Two forms. A schema and the options that go with it:

```
SCHEMA=nup
OPTIONS=--up 1x2 --trim-from mediabox --expect-size A4
```

or a [job file](#a-job-the-shop-can-store), for a policy with a press in it,
or gutters, or marks — more than fits on a line:

```
JOB=a4-nup.json
OPTIONS=--trim-from mediabox
```

`OPTIONS` reaches impose as it stands, split on whitespace, which is why an
option whose value has a space in it wants the job file instead. The three
options a job file may not carry — `--trim-from`, `--damaged`, `--overwrite`
— belong here either way, because here is where somebody chose them for this
folder rather than for one file.

Two keys say where the work goes, and both are optional:

```
OUT=/srv/rip/in
PROOF=proof
```

`OUT` is where the press files are written — `out/` beside the policy by
default, or an absolute path, which is how the RIP's own hot folder becomes
this folder's outbox and nothing has to copy anything afterwards. `PROOF` is
a directory for [proofs](#options-every-schema-takes), and a folder that does not name one
does not make them; proofs get a directory of their own rather than a suffix
in `out/`, because whatever is watching `out/` for press files would
otherwise print them. Neither may be the inbox or inside it, and the two may
not be the same directory — a proof and a press file both take the arriving
file's name, so one directory for both is one name for both. Both refusals
are at startup.

**One outbox, one folder**, and this one is claimed rather than trusted. Two
policies naming `OUT=/srv/rip/in` are two folders writing one directory, and
any filename that arrives in both is one press file there. Sequentially impose
refuses it — the press file is already at that name, exit `4`, and the artwork
lands in `failed/` with the sentence. Concurrently, both runs look at a
directory where the name is still free, and the press file is published with a
hard link, which fails rather than replace: the second run to finish is exit
`4` too. (Before it, two runs with one `-o` both exited `0`, one press file, the
other run's sheets gone and nothing said about it.) Either way it is a file in
`failed/` for every name the two folders share, found one artwork at a time. So
each script claims the directories it writes into, `OUT` and `PROOF`, with a `.impose-writer.lock` carrying its pid
and the folder it serves; a second folder naming either of them is refused at
startup, by name:

```console
$ impose/hotfolder/watch-inotify.sh ./a5-saddle
impose/hotfolder/watch-inotify.sh: /srv/rip/in is already the outbox of /srv/impose/a4-nup (pid 1882).
One outbox, one folder: two folders writing one directory
write one file for every name that arrives in both, and the
second run to reach that name is refused and filed in failed/.
Give this folder a directory of its own -- under that one, if a
RIP reads it.
```

A folder's own `out/` is unique by construction, so the claim never fires for
the default layout. Feeding one RIP from several folders is still the right
shape; give each one its own directory under the inbox —
`OUT=/srv/rip/in/a4-nup` — and let the RIP read them. A claim whose holder is
gone is cleared with a sentence, like the folder lock, and both are released on
the way out. `mkdir` is the claim and not `flock`: locking around the impose
call would serialise every folder sharing an outbox behind whichever one is
part way through a 3000-page job, which is the opposite of a service per
folder, and `flock(1)` is util-linux — there is none on macOS, so the fswatch
script could not carry the same guarantee. `mkdir` is atomic on every
filesystem, including the SMB and NFS mounts a RIP's inbox tends to be.

What the claim does not cover is a writer that is not one of these scripts:
the RIP itself, a person, another shop's tool. Nothing can lock those out from
here, and for them the rule is the documentation — a directory impose writes
press files into is impose's to write.

**One line a file, and the folder says who is reading it.** The sixth key is
`LOG_FORMAT`, on stdout either way, because stdout is the journal under both
service managers. The default is `text`:

```
book.pdf: done (0)
```

— three facts in a sentence, for whoever is tailing it. `LOG_FORMAT=json` is
the same record as one object a file, and carries two facts the sentence never
could:

```json
{
  "timestamp": "2026-11-11T10:52:43Z",
  "folder": "./a4-nup",
  "file": "book.pdf",
  "bucket": "done",
  "exit": 0,
  "duration": 0.100,
  "message": "n-up: 8 pages onto 1 sheet(s) at 4 up (2 × 2 upright), page 310 × 450 mm on indigo-5000; finished page 105 × 148 mm\nwrote a4-nup/out/book.pdf"
}
```

That is one line in the log — 274 bytes of it; it is `jq .` here so the
fields can be read. `timestamp` is when the run started, UTC, to the second.
`duration` is how long impose took and nothing else: not the claim, not the
filing, and in the fswatch script not the wait for the file to settle either,
because what a shop asks of this number is how long the job took. Three
decimal places where `date` has `%N` to measure them with, and whole seconds
where it has not, rather than three places of invention. `bucket` is in the
object although the status is there too, so that nothing downstream has to
reimplement the one decision this script makes.

`message` is what impose said, newlines and all, which is the other reason
the format exists: a sentence is the natural thing to write and the worst
thing to parse. Both strings that come from outside — the filename and
impose's own output, which carries whatever QPDF said — are escaped properly,
including every C0 control as `\u00xx`, because a hot folder takes its
filenames from strangers and a tab in one is a second field to whatever reads
the line. Measured on a file called `odd "name"<TAB>and a \ copy.pdf`: the
line parses, and the name comes back out of it exactly as it went in.

What the watcher says on its own account follows the same key. That is
everything that is not the record of a file it imposed: a refusal to start, a
lock it cleared, a name it left in `in/`, a rescan, the event source ending.
In `text` each is the sentence it always was, on stderr. In `json` each is an
object on stderr too, so a log that keeps the two streams apart still does:

```json
{
  "timestamp": "2026-11-21T12:08:48Z",
  "folder": "./a4-nup",
  "file": "notes.txt",
  "message": "left in in/, which takes an ordinary file whose name ends in .pdf and nothing else"
}
```

`file` is `null` when the sentence is about the folder rather than a file. A
record of a file has `bucket` and `exit` and one of these has neither, which
is how a reader tells them apart: `select(has("bucket"))` is the files. The
line breaks a sentence is wrapped at for a terminal become spaces. A break in
something the watcher is quoting, such as impose's reply to a policy it
cannot run, is kept as `\n`.

Before this, a `json` folder still wrote those sentences as prose into the
same journal, and `jq` stops at the first line that is not JSON. Measured on a
folder with one rejected file and one name left in `in/`: the morning check's
`jq` exited 5 at the first sentence and never printed the rejection.

The format is known only once the policy is read. So the refusals that come
before that are text whatever the policy says: no folder given, a folder that
cannot be laid out, and every complaint about the policy file itself (missing,
writable by anybody, a line that is not `KEY=value`, a key nobody knows, both
or neither of `SCHEMA` and `JOB`). The last of them is a `LOG_FORMAT` naming
a format the script does not write, which is
refused at startup, with the other policy refusals, rather than logged in the
other format.

**A limit on one run, if the folder wants one.** The seventh key is
`TIMEOUT`, in whole seconds. A folder works one file at a time, so a run
that never ends is the whole folder stopped behind a service that looks
idle; the one cause of that found so far is refused outright, and this is
the bound on the next one. A run that passes it is stopped — impose is
asked first, so it takes its half-written file with it — and the artwork
goes to `failed/` at `124`, with a sentence beside it naming the limit and
`impose: stopped on SIGTERM.` after that. A run that does not stop when asked
is killed ten seconds later, `failed (137)`, with the same sentence; it used
to arrive with nothing beside it.
Measured on a 60000-page file with `TIMEOUT=2`: `huge.pdf: failed (124)`,
nothing in `out/`, and the folder on to the next file.

Unset is no limit, which is the default because the right number is the
largest job the folder is meant to take and only the shop knows it: 20000
pages at `--up 2x2` is 3.5 seconds on Linux and about six on a Mac. It is GNU `timeout` that enforces it —
`gtimeout`, from Homebrew's coreutils, on macOS — and a policy that sets a
limit on a machine with nothing to enforce one is refused at startup, not
run without it.

**An inbox on a share, if the folder has one.** The eighth key is `POLL`, in
whole seconds. inotify reports what this machine does to a file, and on an
NFS or SMB mount the uploads are some other machine's: inotify(7) says in so
many words that remote events on a network filesystem are not caught, and
FSEvents is not something to rely on there either. A file uploaded there is never announced,
and waits in `in/` for the next restart's sweep. With `POLL` set the Linux
watcher looks through `in/` every so many seconds instead — one `stat` for
the whole inbox — and needs no inotifywait; the macOS watcher, which already
looks once a second for whatever no event announced, needs no fswatch and
looks every `POLL` seconds. Either way a PDF is taken once its size and time
have not changed on three looks running, so with `POLL=2` a file waits at
least six seconds after its last write. That rule is tested by writing a PDF
in six pieces a second apart: taken at the end, `done (0)`; with the rule
taken out, taken half-written and refused. Unset is to be told, which is
immediate, and the right thing for an inbox on a local disk.

**Once through, for a timer rather than a service.** A watcher has no way to
be finished, so it never leaves with `0`. Given `--once` before the folder,
either script does what a start does — the lock, `work/` finished, the
inbox swept — and then waits for each PDF in `in/` to hold still, files it,
and leaves when nothing is left waiting:

```console
$ impose/hotfolder/watch-inotify.sh --once ./a4-nup
notes.pdf: rejected (3)
ready.pdf: done (0)
slow.pdf: done (0)
impose/hotfolder/watch-inotify.sh: nothing is left in ./a4-nup/in to take, so this run is over: 3 filed.
```

`0` when nothing went to `failed/`, `1` when something did — a rejection is
the customer's to fix, not a run that failed — and `2` for a refusal to
start, as always. It looks rather than listens, once a second or every
`POLL`, so it needs neither inotifywait nor fswatch, and a file still being
written when it starts is waited for rather than taken: tested with one
written in six pieces a second apart, `done (0)` and the run still `0`.
That run, with `slow.pdf` finished two seconds in, took 6.7 seconds; on an
empty inbox, 1.2. It is for a cron job or a systemd timer on a folder
nobody watches all day.

Starting a folder that has no `policy.conf` writes a commented one and stops:

```console
$ impose/hotfolder/watch-inotify.sh ./a4-nup
impose/hotfolder/watch-inotify.sh: wrote ./a4-nup/policy.conf. Say what this
folder is for, then start it again.
```

It stops because the alternative is guessing, and a guess here is somebody's
work imposed to a policy nobody chose. Everything else about the folder it
makes for itself.

**A file that is still being copied is the input you will actually get, and it
is the one that used to go through.** QPDF reads a damaged PDF by rebuilding
what it can, and what it rebuilds in a truncated file is the cross-reference
table — which is the table that says how many pages there are. So a sixteen-page
book half-arrived read as fifteen pages and imposed, silently:

```console
$ impose saddle arriving.pdf -o ../out/arriving.pdf
impose: The file arriving.pdf is damaged: its cross-reference table had to be
reconstructed to read it at all, and that table is what says how many pages
there are. It reads as 15 pages, which is as much of it as survived. A file
still being copied reads short, and the imposition would be built around the
wrong count. Wait for the copy to finish, or ask to impose what can be read.
```

Exit `3`. Measured on one file truncated at each decile, before this was
refused: 5% of the bytes read as 1 page, 20% as 7, 40% as 15 — and the grid
chosen for the sheet moved with it, 2 × 2 at one length and 2 × 4 at another.
`saddle` worked out its signature ordering around the wrong count. Nothing on
stderr, exit 0, and a confident summary naming a page count that was never in
the artwork.

A watcher should still wait for the file: `inotifywait -e close_write` on Linux
is exact, since the kernel knows when the writer closed it. On macOS there is
no close event, so `watch-fswatch.sh` waits for the size to stop changing,
which is a guess — a share that stalls mid-copy looks like a finished file. The
refusal is the net under that guess, and the two are meant to be layered. It
waits for every file in the inbox at once, sampling each once a second, so a
large upload still arriving does not hold up a file that landed behind it:
measured with a ten-second upload and a whole file dropped one second in, the
whole file used to be done at 19 seconds, after the upload, and is now done
at 5.

Some files are damaged and complete, and a shop may have no better copy:

```console
$ impose saddle arriving.pdf -o ../out/arriving.pdf --damaged recover
impose: warning: 15 pages were read out of a file whose cross-reference table
had to be reconstructed, as this run asked. That table is what states the page
count, so check it against what was sent before this goes to press.
saddle-stitch: 15 pages onto 4 sheet(s) at 2 up (2 × 1 upright), page 310 × 450 mm on indigo-5000; finished page 105 × 148 mm
wrote ../out/arriving.pdf
```

**A page tree that lost a page is refused the same way, and recovered the same
way.** A damaged file can hold something in its page tree that is not a page,
where a page should be. QPDF skips the entry and the file reads short.
Measured on 3000 damaged copies of a six-page file: 42 were imposed as five
pages, at exit `0`, each with one line saying the file was "not clean". They
are exit `3` now — `its page tree holds something that is not a page … It
reads as 5 pages, which may be fewer than were sent` — and `--damaged
recover` imposes what is there and says a page may be missing.

**A page that does not say its size is refused, and `recover` does not change
that.** Every page must carry a MediaBox. When one is missing, or is not four
numbers, QPDF puts US Letter in its place as the file is opened, and from then
on the page looks like an ordinary Letter page. Measured before this was
refused: a page whose TrimBox said A3 was clipped to the invented Letter page
and imposed at 213 × 276 mm, exit `0`, with one line saying the file was "not
clean". Now:

```console
$ impose nup poster.pdf -o ../out/poster.pdf --up 1x1
impose: The file poster.pdf does not say what size pages 1, 2, 3 and 4 have: the MediaBox every page must carry is missing, or is not four numbers. Reading it, QPDF put US Letter in its place, and imposing that would print a size nobody chose. Ask for the file to be exported again.
```

Exit `3`. `--damaged recover` accepts a cross-reference table rebuilt out of
what is in the file; this size is not in the file anywhere, so there is
nothing for it to accept. A MediaBox stated once on the page tree and
inherited by every page is legal, common, and imposed as usual. Four numbers
with no area between them, `[0 0 0 0]`, are refused the same way, as
`Page 2's MediaBox has no area`.

**The two options a folder of office exports is, and why the second is what
makes the first safe.** Such a folder wants `--trim-from mediabox`, because
those files have no TrimBox and their MediaBox genuinely is the finished page. On its
own, as a standing instruction, that means *take whatever the MediaBox says* —
and the file that has been through a flattener has a MediaBox covering the page
plus its bleed. Said with the size the folder is for, the assumption becomes
something that can be wrong out loud:

```console
$ impose nup minutes.pdf -o ../out/minutes.pdf --trim-from mediabox --expect-size A4
impose: warning: No TrimBox on all 8 pages: the finished size 210 × 297 mm was
taken from the MediaBox, as this run asked. Check it is the finished page and
not the sheet the artwork was drawn on, which carries whatever bleed and marks
came with it.
n-up: 8 pages onto 2 sheet(s) at 2 up (1 × 2 turned), page 310 × 450 mm on indigo-5000; finished page 210 × 297 mm
wrote ../out/minutes.pdf

$ impose nup flattened.pdf -o ../out/flattened.pdf --trim-from mediabox --expect-size A4
impose: Page 1 is 216 × 303 mm taken from its MediaBox, and this run expects
210 × 297 mm. Either this is not artwork for that job, or the size this run was
told to expect is wrong.
```

Without the expectation, that second file imposes at 216 × 303 mm and the only
sign is a warning nobody is there to read. `--expect-size` checks a declared
TrimBox too, which catches the other mistake entirely: artwork for a different
job, perfectly confident about the size it is. The same size turned the other
way is not it, because the grid is chosen from the page's own proportions.

**Nothing already written is replaced without being asked.** A shop resends a
job under the name it sent it under the first time. Usually that is a
correction; sometimes the first one is on the press:

```console
$ impose nup minutes.pdf -o ../out/minutes.pdf --trim-from mediabox --expect-size A4 -q
impose: ../out/minutes.pdf is already there, and that press file is not
replaced without being asked: the file now at that name may be the one already
on the press. Write to another name, or ask for it to be overwritten.
```

Exit `4` — a destination problem, which is the class a watcher may usefully
retry once somebody has moved the file. `--overwrite` permits it. It does not
permit the other one:

```console
$ impose nup catalogue.pdf -o catalogue.pdf
impose: catalogue.pdf is both the file being imposed and the press file.
Imposing it would write the sheets over the artwork they are made from, and
there is no undo.
```

That used to impose the sheets over the artwork and report success. The
renderer builds a fresh document, so pikepdf's own guard against writing a file
it read never fired — the source went from sixteen pages to two, at exit 0. It
is caught for a document handed over already open as well, by its own filename,
since reading the boxes before deciding what to do with a job is the obvious way
to drive this as a library and pikepdf is blind to that case too.

**Write the output outside the folder being watched.** With no `-o`, impose
writes `INPUT-imposed.pdf` beside the input, which lands in the watched folder
and itself matches `*.pdf`: the watcher fires on its own output and imposes
that, producing `book-imposed-imposed.pdf`. Give `-o` a directory the watcher
is not watching. The reference scripts use `in/`, `work/` and `out/`
side by side and claim each file out of `in/` before touching it — one hard
link, which either takes the name or tells you it is already taken. That
settles the re-trigger and the duplicate event, and it turns away a resend of
a name still being worked on. It does not settle a writer that still has the
file open, which is what the refusal above is for; `mv -n` would not even
settle the first two, since it skips a taken name and exits 0 anyway.

**A PDF is a name ending in `.pdf`, however it is spelled, and nothing else
is touched.** `Cover.Pdf` is artwork to whoever saved it on Windows, and it
used to sit in the inbox for good because only `.pdf` and `.PDF` matched. A
name with a leading space — the one a careless rename leaves — was worse:
the loop's `read` trimmed it, looked for a file that was not called that, and
left the real one until the next restart. Both measured, both taken now.

What is not a PDF by name is left exactly where it is, and that is the
design rather than an omission. Most such names are an upload passing
through under its temporary one — `book.pdf.part`, `book.pdf.filepart` —
which the client is about to rename, and a watcher that tidied it into
`rejected/` would break the upload it was waiting for. The same goes for a
name starting with a dot, which is what a Mac leaves beside a file on a
share. So nothing is moved, and what is still there at the next start is
named, once, by the sweep — a PDF under a dot-name included, which the
sweep's `*` used to pass over without a word (a Mac's `._` files are still
left out):

```
notes.txt: left in in/, which takes an ordinary file whose name ends in .pdf and nothing else
.book.pdf: left in in/: a name that starts with a dot is skipped, as an upload still arriving or a file a Mac left beside another. Rename it without the dot to impose it.
```

A directory is one of these whatever it is called: a folder watches one
level, and a job sent as a directory of files is not something it opens.
It is named the moment it arrives — on macOS within a second, by the
listing of the inbox the watcher makes each second, since what FSEvents
says about a folder made and filled at once is not something to rely on —
and again at each start while it is there, because the customer who sent
it is waiting on files that will never be imposed:

```
job1: a folder, and in/ imposes only the PDFs put in it directly: nothing inside a folder is. Move the PDFs themselves into in/.
```

So is anything under a PDF's name that is not an ordinary file, and those
two were worse than clutter. A symbolic link was imposed as the file it
points at — measured, `done (0)`, for a file that was never sent to the
folder and is read with the service's permissions; an SFTP client can make
one. A named pipe was opened and waited on for good, and every file behind
it waited too: eight seconds in, nothing logged, the next file still in the
inbox. Neither is opened now. The name is looked at before it is claimed
and again afterwards in `work/`, where nobody else can write, because the
look and the claim are two steps and the inbox is open; one that turns up
there is removed — the link, never what it points at — and said.

**An event does not survive a restart, so the scripts sweep.** inotify and
FSEvents both report what happens from the moment they start watching, and say
nothing about what is already there. Every file sitting in the inbox at boot,
after a `systemctl restart`, or after the watcher was killed would otherwise be
invisible for good — its arrival is long past and no second event is coming. So
each script lists `in/` and finishes anything stranded in `work/` before it
reads its first event, and it does that *inside* the pipeline, so arrivals
during the sweep queue up instead of falling into the gap between listing a
folder and starting to watch it. Sweeping `work/` is only safe for a script
that knows it is the only one working the folder, which is what the
`.watcher.lock` directory is for: a second start on the same folder is refused
by pid, and a lock whose holder is gone is cleared with a sentence. The lock
stores when its holder started, as `ps` reports it, and on Linux which boot,
so a pid that now belongs to another process is gone too. `ps` rather than
`kill -0`, which fails on another user's process: a watcher started as a
second user used to clear a live watcher's lock as "no longer running", and
the two then worked one `work/`. One folder,
one watcher — the same rule as one folder, one schema, and enforced rather than
assumed.

An event can also be lost while the watcher runs. inotify queues 16384 events
for a watch, and past that the kernel drops the rest. inotifywait reports the
drop only if asked for `q_overflow`; otherwise it says nothing. Measured with
the queue set to 8, on inotify-tools 3.22.6 and again on 4.23.9: thirty files
written while inotifywait was stopped came out as eight names, and the old
script left the other twenty-two in `in/` without a word. `watch-inotify.sh`
asks for the event, says it was dropped, and sweeps `in/` again.

FSEvents drops events too, and says so differently: one event naming a
directory to look through, rather than a file. fswatch 1.22.0 passes it on as
`PlatformSpecific`, which the macOS watcher did not ask for, so the notice was
filtered out and the files it was about waited for a restart.
`watch-fswatch.sh` now asks for it and reads each event's flags. An event
flagged `PlatformSpecific` that names the inbox itself, or anything outside it,
sends the watcher back through `in/`. The flag is what decides it, not the path.
A file leaving the inbox also makes FSEvents name the inbox, as
`Created,AttributeModified,IsDir` (measured in CI), and the first version of
this change took that for a drop and rescanned for every file — which the live
tests caught. What fswatch sends for a drop comes from reading its source, not
from watching one, because no drop could be caused here.

**The press file appears whole or not at all.** It is written under a temporary
name in the output directory and renamed into place, so a RIP hot folder
watching `out/` cannot pick up a PDF that is still being written. Before this,
a watcher polling a 3000-page job caught `sheet.pdf` at 237 KB, and again at
786 KB, of an eventual 1.77 MB. The temporary is a dotfile ending `.tmp` in that same
directory — it has to share the filesystem for the rename to be atomic — so
match the extension you want rather than everything that appears. A run that
dies partway through now leaves the previous press file untouched.

**And it is on disk before it has the name.** The temporary is flushed before
it is moved and the directory after, because a rename can reach the journal
before the data it names: on ext4 and XFS a power cut in that window leaves
`out/book.pdf` at zero bytes, which the RIP picks up and the resend is refused
for, the name being taken. Measured on Linux, an 11 MB press file from a
20000-page book: 2.83 s before, 2.87 s after. Without `--overwrite` the move
is a hard link rather than a rename, so it cannot replace a file that arrived
while the run was writing — that is exit `4`, and the file that got there first
is kept. A filesystem with no hard links (FAT, some SMB mounts) gets a look and
then a rename, which narrows that window without closing it.

**Including a run that is stopped from outside.** `systemctl stop` and
`launchctl` end a service with SIGTERM, and Python does nothing with it
unasked: the interpreter stops where it stands and no cleanup runs anywhere.
A 20000-page run killed mid-write used to leave 12.8 MB of temporary files in
the output directory and say nothing about it — invisible to a watcher
matching `*.pdf`, and collected by nobody. The command now answers for
SIGTERM, SIGINT and SIGHUP by unwinding, so the temporary goes with it:

```console
$ impose nup catalogue.pdf -o ../out/catalogue.pdf     # SIGTERM arrives
impose: stopped on SIGTERM.
$ ls -a ../out
.  ..
```

It exits `143`, which is `128 + 15` — what a shell reports for a process
killed by signal 15, so a watcher reads the same number whether it polls the
status or watches the process. Ctrl-C is `130` on the same footing, and prints
a sentence where it used to print a `KeyboardInterrupt` traceback. The
interrupt is only taken over for the length of a run and only by the command:
a library caller keeps its own signal policy.

**A missing output directory is a sentence, not a stack trace:**

```console
$ impose nup catalogue.pdf -o ../nowhere/catalogue.pdf
impose: Cannot write beside ../nowhere/catalogue.pdf: [Errno 2] No such file or
directory: '../nowhere/.catalogue.pdf.impose-30621.tmp'. The press file is
written to a temporary name in its own directory and moved into place, so that
directory has to be writable.
```

**Record the job beside the output if you want to know what you ran.**
`--record` writes the JSON of [the job](#a-job-the-shop-can-store), and says
what it is leaving out:

```console
$ impose nup minutes.pdf -o ../out/recorded.pdf --trim-from mediabox --expect-size A4 --record ../a4-nup.json -q
impose: warning: --trim-from mediabox applies to this run only and is not in
../a4-nup.json. That job will refuse a page with no TrimBox, as any stored job
does.
impose: warning: No TrimBox on all 8 pages: the finished size 210 × 297 mm was
taken from the MediaBox, as this run asked. Check it is the finished page and
not the sheet the artwork was drawn on, which carries whatever bleed and marks
came with it.
```

The stored job carries `"expect_size": "210mmx297mm"` and does not carry
`trim_from`, `damaged` or `overwrite`. Those three are judgements about one file
in front of somebody, and a job file is run again tomorrow on whatever arrives:
stored, they would mean *assume a size for every file*, *impose whatever
survived the copy*, and *replace yesterday's press file without mentioning it*.
Each is the thing its refusal exists to prevent, written down as a standing
instruction. The size check is the one that refuses rather than assumes, so it
stays.

**What the reference scripts lay out.** Both watchers take one argument, the
folder, and make the rest of it themselves:

```
a4-nup/
├── policy.conf      what this folder is for; the only file you write
├── in/              what the watcher watches; nothing else writes here
├── work/            claimed, and being imposed, one file at a time
├── out/             press files — outside the watch path, which is the point
├── proof/           proofs, if the policy asks for them; never in out/
├── done/            the artwork, imposed
├── rejected/        the artwork, turned away: the file or the job
├── failed/          the artwork, not imposed: the environment
└── .watcher.lock/   held by the one watcher working this folder
```

Each of those answers one question, and no file is ever in two of them. `in/`
is the only one anything else writes to, so it is the only one that needs to
be open to whoever sends work. `work/` holds the claim: a file is there for
exactly as long as impose is reading it, which is what makes anything left in
it after a restart a job to finish rather than a job to guess about. `out/`
and `proof/` are what the folder produced, outside the watch path — `out/` is
`OUT`, so it is often not in the folder at all, and each of the two carries a
`.impose-writer.lock` while the watcher runs, which is the claim that keeps a
second folder out of it. The last three hold the artwork afterwards, and which
one it is in *is* the answer to what happened to it.

Where a file lands is the exit status and nothing else, which is why the
statuses are worth having:

| exit | bucket | whose problem |
|---|---|---|
| 0 | `done/` | nobody's |
| 1, 3 | `rejected/` | the artwork, or the way the job is described |
| everything else | `failed/` | the environment — worth running again once it is fixed |

`failed/` is where 4 goes — a press file already there, a folder that is not
— and `143` and `130` with it, and `70`, which is impose's own fault and so
not something to send back to whoever sent the file. A `2`, which is a policy impose cannot read as
a command, no longer reaches a file: it is what the startup check below turns
away. Each file arrives beside a `book.pdf.txt` holding what impose said about
it, because whoever opens `rejected/` wants to know why without going to a
log.

**A name already in a bucket is never replaced.** A corrected `book.pdf`
arrives under the name the first one had; that is the ordinary resend. The
first is the record of what was printed, so it stays where it is and the new
one is filed beside it, with the moment its run started in its name and its
own sentence beside that:

```
done/book.pdf
done/book.pdf.txt
done/book.20261116T095411Z.pdf
done/book.20261116T095411Z.pdf.txt
```

The watcher says so on stderr — `book.pdf: done/ already holds a file of that
name, so this one is filed as book.20261116T095411Z.pdf` — and the line per
file still names the file as it arrived. Measured before the buckets were
filled this way: the same two files, two lines saying `done (0)`, and one
file in `done/`, the second. A run that says nothing, which is `-q` in the
policy, leaves no `.txt` and removes one already at that name, so a sentence
is never read as belonging to a file it was not written about.

**They refuse to start, rather than half work, and exit `2` when they do.**
Everything below is checked before a single file is touched, and `2` is the
only status a refusal to start uses — so a service manager can be told that a
`2` will still be a `2` in five seconds' time. The event source ending under
a folder that was running is `1`, with a sentence, and that one is worth
starting again. A watcher never leaves with `0`: it has no way to be
finished, and `0` is the status both service managers are told needs no
restart.

The first two are the policy. A `policy.conf` that is missing is written and
stopped on, as above; one that anybody can write is refused before it is read
at all, because it is the command this folder runs on everything it is sent;
and one that is there is read, where a key it does not know, a line that is
not `KEY=value`, both halves at once, neither of them, or a `LOG_FORMAT` it
cannot write is a sentence naming the line. Then the policy is *tried*, once,
against a filename that is not there — a source that does not exist is exit
`3`, so a `3` back means the rest of the invocation is one this impose can
make, and anything else is the options, the job file, or impose not being on
the PATH the service runs with:

```console
$ impose/hotfolder/watch-inotify.sh ./a4-nup
impose/hotfolder/watch-inotify.sh: ./a4-nup/policy.conf does not describe a run this impose can make (exit 1):
impose: Cannot open a4-nup/a4-nup.json: [Errno 2] No such file or directory: 'a4-nup/a4-nup.json'
```

A job file that is not there, an option impose does not have, a size that is
not a size, a schema nobody implements: all of them come back as the status
and the sentence impose itself would have given, once, at startup. One
process, and it saves a `failed/` bucket holding a copy of everything the
folder is ever sent. The commonest of them is `impose` not being on the PATH
at all — `systemd` and `launchd` each hand a service a PATH of their own, and
a watcher that works perfectly in a terminal can file every file it is sent
at exit `127`.

The third is another watcher already holding the folder: `.watcher.lock`
carries its pid, a second start is turned away by name, and a lock whose
holder is gone is cleared with a sentence.

The fourth is a directory this folder writes into that another folder already
claims, as above: `OUT` or `PROOF` naming somebody else's outbox is turned away
by name, and a claim whose holder is gone is cleared with a sentence.

The fifth is not being able to claim a file at all. The scripts claim one by
hard-linking its name from `in/` into `work/` — `ln` fails when the name is
taken, which is what makes it a claim, where `mv -n` skips a taken name and
exits 0 anyway. So linking has to work, and it does not on some SMB mounts or
on exFAT, where every file would be skipped in silence. The scripts link a
probe at startup instead, and say what went wrong before saying what it was
for, because a `work/` nobody can write to looks the same from here and wants
a different fix:

```console
$ impose/hotfolder/watch-inotify.sh ./a4-nup
impose/hotfolder/watch-inotify.sh: cannot claim a file in ./a4-nup:
ln: ./a4-nup/work/.impose-link-probe.70958: Permission denied
A file is claimed by hard-linking its name from in/ into work/,
so linking has to work. Some SMB mounts and exFAT cannot link at
all. Put the folder on a filesystem that can, or replace the
claim with your own.
```

The probe can pass and one file still fail to link. On Linux,
`fs.protected_hardlinks` refuses a link to a file the watcher's user neither
owns nor can read and write, which is an upload from another account with a
`022` umask. That file stays in `in/`, and the watcher says so each time it
looks at it: `book.pdf: cannot be claimed, so it stays in in/`, followed by
`ln`'s own error. Losing the link to an earlier claim of the same name, or to
a client that renamed the file away, is the folder working, and stays silent.

The last is the machine rather than the folder: no `inotifywait`, or no
`fswatch`, on the `PATH` the service runs with. A pipeline whose first
command is missing still runs its second, so the script used to sweep the
inbox once, read end of file and leave at `0` — a folder that was never
watched and said nothing. It is looked for before anything is claimed now,
and so is the folder argument itself, which used to be the shell's to
refuse: `1` from bash and `2` from dash, measured, for the same mistake.

```console
$ impose/hotfolder/watch-fswatch.sh ./a4-nup
impose/hotfolder/watch-fswatch.sh: there is no fswatch on the PATH this runs with, and it is
what says a file has arrived. brew install fswatch -- or, for an inbox
on a network share, which FSEvents cannot hear, set POLL in the policy.
```

A file that is imposed but cannot then be filed — a full disk, a bucket
somebody chmodded — stays in `work/` with a line on stderr, and the next start
sweeps it up. One file nobody can file does not stop the watcher.

Nor does a file that stops the watcher. Each run leaves a line in
`work/.NAME.runs` while it is going, so a start can see how many runs of a
leftover went down with the service. One is a restart in the middle of a job,
and the file is run again. Two is the file, and it goes to `failed/` as
`book.pdf: failed (-)` without a third run — otherwise it would take the
service down at every restart and hold up every file behind it.

**Stop the whole thing, not the script.** A watcher is two processes: the
event source and the loop reading it, which is a pipeline. That has one
consequence worth knowing before you write a stop command. A shell runs no
trap while it is waiting on a foreground command, and the pipeline never
returns, so a signal aimed at the script's own pid does nothing at all —
measured, five seconds later: still watching, lock untouched. What stops a
watcher is a signal to the whole group, which is what `systemctl stop` sends
to the service's cgroup and what Ctrl-C sends to a foreground job. The
pipeline ends, the lock is cleared, and the status is `143`.

Two narrower things the scripts now answer for, both measured against the
version before them. A stop signal arriving during *startup* — the window
between taking the lock and reaching the loop — used to run a trap that
deleted the lock and then carried on into the loop, leaving a watcher
claiming files with nothing left to refuse a second one started on the same
folder; it now leaves instead, with `143`. And a watcher ended with SIGKILL,
or by crashing, leaves that reading loop alive while the lock names a pid
nobody is running — which the next watcher to start is entitled to clear, and
does. The orphan used to claim a file out of `in/` while the new watcher held
the lock. It now checks the lock still names it, finds that it does not, and
stops.

### The folder half is in the install

Both watchers and both service templates ship inside the package, in
`impose/hotfolder/`, because an operator who installed a wheel has no checkout
to copy four files out of. `impose-hotfolder` is the way in:

```console
$ impose-hotfolder
The hot-folder files are in this install, in
/opt/impose/.venv/lib/python3.14/site-packages/impose/hotfolder:

  watch-inotify.sh        the watcher, for Linux; needs inotify-tools  <- this machine
  watch-fswatch.sh        the watcher, for macOS; needs fswatch
  impose-folder@.service  a systemd unit, one instance per folder      <- this machine
  impose-folder.plist     a launchd agent, one copy per folder

They are worked examples, not supported code: what a folder is for
is yours to say, and these are the shape to start from. Read one
before you run it.

Put the watcher where both templates expect it:

    sudo install -m 755 "$(impose-hotfolder --path watch-inotify.sh)" \
        /usr/local/libexec/impose-watch

Or take a copy of all four, to read and change:

    impose-hotfolder --install ~/impose-hotfolder
```

`--path NAME` prints one path and nothing else, which is what makes installing
the watcher a line rather than a hunt through site-packages. `--install
DIRECTORY` takes all four, for when what you want is the copy you are about to
edit; a file already at one of those names is a refusal and exit `4`, the same
answer impose gives over a press file, rather than a replacement nobody asked
for.

A copy is written `0755` for a script and `0644` for a template, from the name
rather than from the mode of the file it came from. A wheel does carry the
executable bit — measured, pip-installed on both Linux and macOS, both scripts
land `0755` — but a watcher that reaches `/usr/local/libexec` at `0644` is an
`ExecStart=` systemd cannot start, and that should not depend on how the copy
travelled.

Nothing is written outside the directory you name, and nothing is put into
`/etc` or `/usr/local` for you. What belongs there is a copy somebody has
read: these are worked examples to adapt, and the command that installed them
unread would be making the one decision this package leaves to the shop.

### One folder, one service

A folder that only runs while somebody's terminal is open is not a folder.
`impose-folder@.service` and `impose-folder.plist`, beside the watchers in
the package, are the other half: one service per folder, started at boot,
logging where the rest of the machine's logs go, and enabled or stopped
without touching any other folder.

On Linux the instance name is the folder's name, which is the whole reason
the unit is a template:

```bash
sudo install -m 755 "$(impose-hotfolder --path watch-inotify.sh)" \
    /usr/local/libexec/impose-watch
sudo install -m 644 "$(impose-hotfolder --path impose-folder@.service)" \
    /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now impose-folder@a4-nup
journalctl -fu impose-folder@a4-nup
```

Three lines in it are yours: the script, the directory the folders live in,
and the `PATH`. The rest is written to be left alone, and four parts of it
are worth knowing about.

**It restarts, except when restarting cannot help.** `Restart=on-failure`
with `RestartPreventExitStatus=2`, because `2` is the watcher refusing to
start — a policy that is missing or wrong, another watcher on the folder, a
filesystem that cannot hard-link — and none of those are different in five
seconds. The event source ending is `1`, which a restart fixes. Measured on
systemd 255 with `inotifywait` killed under a running unit: `status=1/FAILURE`,
the sentence in the journal, a restart five seconds later, and the next file
`done (0)`. Before the script said so it left at `0` — "Deactivated
successfully", no restart, and the next file sitting in the inbox.

**The `PATH` is in the unit because a service does not have yours.** This is
the commonest way a watched folder fails: it works by hand and files
everything it is sent at exit `127` as a service. `systemd` and `launchd`
both hand a job a `PATH` of their own. The watcher now tries its policy at
startup and refuses, so the failure is one sentence at boot rather than a
`failed/` bucket.

**Stopping is a signal to the cgroup**, which is `KillMode=control-group` and
is deliberately not overridden: a watcher is a pipeline, and the signal has
to reach the event source, the loop reading it, and the `impose` that may be
part way through a sheet. `TimeoutStopSec=30` is the time impose is given to
unwind and take its own temporary with it.

And a stop is a success, which the unit has to say. The watcher leaves with
`143` and systemd reads that as an exit code like any other — measured on
systemd 255 without `SuccessExitStatus=143`: every `systemctl stop` left the
unit `failed`, so `systemctl status 'impose-folder@*'` was red for folders
somebody had stopped on purpose. With it: `inactive`, `Result=success`, and
an event source that dies is still exit `1` and still restarted.

**It is shut in, because impose does not need anything.** No network at all
(`PrivateNetwork=yes`), a read-only filesystem apart from the folder
(`ProtectSystem=strict` plus `ReadWritePaths`), its own `/tmp`, no devices,
no new privileges. If the policy's `OUT` or `PROOF` point outside the folder,
they go in `ReadWritePaths` too. Beyond those: no capabilities, no clock,
kernel log or hostname to change, no view of other processes, no socket
family but the local one, and a system-call filter with no writable and
executable memory. `systemd-analyze security` scored the unit 5.5, MEDIUM,
before that second group and 0.5 with it.

The last two of them, `MemoryDenyWriteExecute` and `SystemCallFilter`, are
the kind that break a service quietly, and they were commented out until they
had been run. Measured on systemd 255 — Ubuntu 24.04, aarch64, Python 3.12 —
with the folder put through a good file, a truncated one, a run stopped by
`TIMEOUT`, a file over a `MemoryMax`, an outbox outside the folder, an event
source killed and a stop: `done (0)`, `rejected (3)`, `failed (124)`, `failed
(137)`, a restart and a clean stop. That is one machine, and the unit says
which lines to comment out first if yours disagrees. `MemoryMax` and
`TasksMax` stay commented, because they are numbers only the shop can pick —
a folder exposed to anybody you do not know wants both, set from the largest
job it is meant to take.

One honest caveat, smaller than it was: the unit file is still the one thing
here that cannot be run on the machine it was written on, which has no
systemd. What it gets instead is a systemd reading it — CI runs
`systemd-analyze verify` over it on every push, and fails the job on any
line of the report that names it, because a misspelled directive is reported
and then ignored rather than refused. That checks the spelling, not the
choices: whether `ProtectSystem=strict` is the right setting for your folder
is still a thing only your folder can say. Run `systemd-analyze verify
impose-folder@a4-nup.service` once it is in place, where it can see your
paths too.

On macOS it is a launchd agent, one plist per folder, and that one *was*
measured here:

```bash
sudo install -m 755 "$(impose-hotfolder --path watch-fswatch.sh)" \
    /usr/local/libexec/impose-watch
cp "$(impose-hotfolder --path impose-folder.plist)" \
   ~/Library/LaunchAgents/impose-folder.a4-nup.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/impose-folder.a4-nup.plist
launchctl bootout gui/$(id -u)/impose-folder.a4-nup
```

Loaded against a test folder holding one A4 office export, the agent came up
with the plist's `PATH`, swept the inbox, wrote the press file into `out/`
and the proof into `proof/`, filed the source into `done/` beside its
sentence, and logged `minutes.pdf: done (0)` to the path the plist names.
That run then exited `0`, because there is no `fswatch` on this machine and
the script of the day swept once and left — which `KeepAlive`/`SuccessfulExit`
read as nothing to restart, and which is the hole the startup check above
closes. The same script on the same machine now refuses with `2` and the
sentence, before it sweeps anything.

What that run could not show is the part a folder spends its life in, and it
hid a defect. With no `fswatch` here, the loop at the bottom of the script
had never read an event from one — and the first time it did, on a macOS
runner, eleven of twelve live tests failed. The script asked `fswatch` for
`Created`, `MovedTo` and `Updated`, and FSEvents has no "moved to": a file
renamed into the folder is `Renamed` and nothing else. A rename is how a
finished upload arrives from anything careful, so on macOS every such file
waited for the next restart to sweep it up. It asks for `Renamed` now, and
CI runs the whole live suite against this script on macOS on every push:
`IMPOSE_WATCHER=fswatch bats tests/shell`, fourteen tests, with the real
`fswatch`.

launchd has no `RestartPreventExitStatus`, so a folder whose policy is wrong
restarts every `ThrottleInterval` seconds and writes its sentence to the log
each time. Loud rather than silent, which is the best available there. And if
you make it a daemon rather than an agent, keep the folder out of Desktop,
Documents and Downloads: those need Full Disk Access granted before FSEvents
will say anything at all, and a watcher that is simply never told is the
worst of the failures here.

## Using it as a library

```python
from impose.job import impose_document

result = impose_document("book.pdf", "book-imposed.pdf", schema="saddle")
print(result.describe())
```

```
saddle-stitch: 16 pages onto 4 sheet(s) at 2 up (2 × 1 upright),
page 310 × 450 mm on indigo-5000; finished page 105 × 148 mm
```

That reads the source's page boxes, checks every page is the same finished
size, orders the pages for the binding, lays each surface out on the press,
draws crop marks with the spine dashed, and writes the sheets.

More of a job than the defaults:

```python
impose_document(
    "cards.pdf", "cards-imposed.pdf",
    schema="steprepeat",
    press="sra3",
    columns=3, rows=4,
    gutters="4mm",
    marks=MarkStyle(colour="black"),   # K only, for a digital press
)
```

A book in sixteen-page signatures, with the fold grid worked out from the
section size:

```python
result = impose_document(
    "novel.pdf", "novel-imposed.pdf",
    schema="signature",
    section_pages=16,
    paper_caliper="0.1mm",       # inner leaves creep, outer ones do not
)
print(result.describe())
# signature: 16 pages onto 1 sheet(s) at 8 up (4 × 2 upright),
# page 310 × 450 mm on indigo-5000; finished page 108 × 140 mm,
# form turned to fit
```

The schema's own options pass straight through: `columns` and `rows` for the
grid schemas, `section_pages` for perfect binding and for signatures, `sides`
for step and repeat, `style` and `flip` for signatures. `marks=None` draws
none, and `plan_only=True` works everything out and writes no press file.
`proof=` writes the sign-off sheet either way.

`trim_from="mediabox"` is the same opt-in the command line has, and
`measure(source, trim_from="mediabox")` reads a size the same way. What was
assumed comes back in `result.warnings` and in `Measurement.notes` rather than
only on a terminal, so a caller imposing a folder can log it, refuse it, or
show it to whoever has to sign the sheet:

```python
result = impose_document(
    "scan.pdf", "scan-imposed.pdf",
    schema="nup",
    trim_from="mediabox",   # this file's MediaBox is its finished page
)
for note in result.warnings:
    log.warning(note)
```

A perfect-bound cover is a separate call. It reads the text block, builds the
flat, and imposes that:

```python
from impose.cover import impose_cover

cover, result = impose_cover(
    "novel.pdf", "novel-cover.pdf",
    paper_caliper="0.1mm",
    hinge="5mm",
)
print(cover.describe())
```

Refusals name the problem rather than producing an unusable sheet:

```
Page 4 has a finished size of 80 × 100 mm and page 1 has 105 × 148 mm.
Every page must be the same size and the same way up to go on one grid.

The imposed form is 614 × 442 mm (trims 604 × 432 mm, 2 mm bleed per edge,
5 mm for marks per edge), and the imageable area is 310 × 450 mm. It does not
fit either way round, and misses by 164 mm. Fewer pages per sheet, a smaller
gutter, or shorter marks would each make room.
```

Asking how many fit, without imposing anything:

```python
from impose.fit import best
from impose.job import measure, repeating_unit
from impose.press import INDIGO_5000

book = measure("book.pdf")                       # trim size, pages, bleed
unit = repeating_unit(book.trim_size, "saddle")  # the spread, not the page
best(unit, INDIGO_5000.imageable_area()).describe()
# '2 up, 1 × 2 upright, form 279.4 × 435.8 mm'
```

The pieces underneath are all public, and `impose_document` is only their
assembly — read `impose/job.py` if you want to drive `plan`, `layout`,
`marks`, and `render` yourself.

## How many fit

Before the page order comes the question a shop asks first: how many pieces
go on a sheet, and what do the leftovers cost. Ask it of a size while quoting,
or of the file itself once there is one.

```
$ impose fit 90mmx50mm -n 100
90 × 50 mm on indigo-5000, imageable 310 × 450 mm
  20 up, 5 × 4 turned, form 266 × 372 mm  ->  5 sheet(s), 0 wasted   <- run this
  24 up, 3 × 8 upright, form 278 × 428 mm  ->  5 sheet(s), 20 wasted
  24 up is denser but costs the same 5 sheet(s) and throws away 20 instead of 0.
```

**Density is not cheapness.** A 90 × 50 mm business card goes 24 up on an
Indigo or 20 up the other way round. For 100 cards both run five sheets — but
24 up throws away twenty cards to do it, and 20 up fills the sheet exactly.
Past that the denser grid starts saving sheets:

```
$ impose fit 90mmx50mm -n 200
90 × 50 mm on indigo-5000, imageable 310 × 450 mm
  24 up, 3 × 8 upright, form 278 × 428 mm  ->  9 sheet(s), 16 wasted   <- run this
  20 up, 5 × 4 turned, form 266 × 372 mm  ->  10 sheet(s), 0 wasted

  16 surplus piece(s) are imaged on the last sheet and discarded, which is ink
  spent on nothing. The sheets are already being run, so raising the order to
  216 costs no more press time.
```

So arrangements are ranked by sheets first and waste second, and density only
breaks a remaining tie. With no quantity given there is nothing to weigh
against, and they are simply listed as they pack.

The same choice is made when imposing, so the grid is picked for you unless
you pin it with `--up`, and every summary states the grid it ran:

```
$ impose nup a6.pdf --gutter 4mm
n-up: 8 pages onto 1 sheet(s) at 8 up (2 × 4 turned),
page 310 × 450 mm on indigo-5000; finished page 105 × 148 mm
```

Counting along a span allows for gutters correctly: *n* pieces have *n−1* gaps
between them, so the gap is added to the span once before dividing rather than
charged against every piece.

Given a file rather than a size, `fit` reads the finished size off the TrimBox
and answers for the schema you name — including the bound ones, whose grid is
fixed by the binding but which still have a spread that may fit a sheet more
than once. See [Fitting a document](#fitting-a-document).

## Schemas

| schema | assembly | ordering |
|---|---|---|
| `saddle` | sheets nested, stapled through the fold | page 1 is beside page *n* |
| `perfect` | sections gathered, spine milled and glued | nested within a section, sequential between |
| `nup` | read as a stack, not cut | consecutive, reading order |
| `cutstack` | guillotined into stacks, stacks set on each other | each cell holds a consecutive block |
| `steprepeat` | cut apart | one artwork, repeated |
| `signature` | one sheet folded twice or more, sections gathered | nested within the fold, sequential between |
| `cover` | wrapped around a perfect-bound block | one flat: the outside, then the inside |
| `gang` | cut apart | each page at its own size, in file order |

The dividing line between them is whether the sheet gets **cut**, because that
decides whether it matters which page lands physically behind which.

`nup` is what a print driver means by "2 pages per sheet". Both sides are laid
out in plain reading order and the duplex unit turns the sheet; mirroring the
back in the PDF would be doing the press's job twice, and would back every page
against the wrong neighbour with nothing looking wrong until the job is cut.

`cutstack` and `steprepeat` really are cut, so each finished piece takes its
reverse from the *mirrored* cell of the back surface.

**Two-sided N-up work is cut-and-stack.** If the sheet carries several pages a
side, is printed both sides, and is then cut apart into consecutive pieces,
`cutstack` is the schema — whatever the job ticket calls it. `nup` is for the
sheet that stays whole, or that is cut but printed one side only. Which cell that is
depends on how the press turns the sheet, so `--flip` has to match the duplex
setting on the machine:

```
$ impose cutstack manual.pdf --up 2x2 --flip long-edge --dry-run
sheet 1 back
     6    2
    14   10

$ impose cutstack manual.pdf --up 2x2 --flip short-edge --dry-run
sheet 1 back
    10   14
     2    6
```

Long-edge turns the sheet about its long axis, so the columns swap; short-edge
turns it about the short axis, so the rows do. Set the wrong one and every
piece is backed with a neighbour's — a whole job, and nothing looks wrong until
it is cut and collated. `long-edge` is the common default; read it off the
press rather than assuming.

## Signatures

A signature is one sheet folded more than once. Each fold halves the sheet and
doubles the leaves, so a sheet folded twice carries eight pages and one folded
three times carries sixteen — from a single pass through the press. This is how
a book is made; stacks of singly-folded sheets are the exception.

```
$ impose signature book.pdf --section-pages 16
signature: 12 pages onto 1 sheet(s) at 8 up (4 × 2 upright), page 310 × 450 mm
on indigo-5000; finished page 108 × 140 mm, form turned to fit
```

Say the section in pages, as a binder does, or pin the grid with `--up 4x2`.
Omit both and the largest signature the press can fold is chosen. On an Indigo
5000 a half-letter book reaches 8 pages a sheet and a quarter-letter one 16 —
against 4 for a sheet folded once.

A fold halves the sheet, so a section holds 4, 8, 16 or 32 pages and nothing
between. A count off that ladder is refused for what it is, rather than
reported as a form that will not fit — no sheet size makes twelve reachable:

```
$ impose signature book.pdf --section-pages 12
impose: A folded section holds 4, 8, 16 or 32 pages, not 12: each fold halves
the sheet, so the count doubles from four and no sheet size makes 12 reachable.
Ask for 8 or 16, or nest sheets instead -- perfect binding gathers any count.
```

A count that is on the ladder but too big for the press is the other question,
and answers with the figures: `--section-pages 32` of A6 reports what an
Indigo 5000 can image and that 16 is the largest that fits. Nesting takes any
count, so `perfect --section-pages 12` gathers twelve as three sheets.

**Folding across the sheet turns half the pages upside down.** That is not a
convention to pick; it is what the paper does. Fold a sheet, fold it again, and
the half that went over comes back the other way up:

```
$ impose signature book.pdf --up 2x2 --dry-run
sheet 1 front        * marks a page imposed upside down
     5*    4*
     8    1
sheet 1 back
     3*    6*
     2    7
```

The two rows meet **head to head** at the fold, which is trimmed off. Some
folders want foot to foot instead; `--fold-style` says which, because it
belongs to the machine rather than to the document. Both creases are marked as
folds, not cuts — the one across the sheet especially, since it runs between
two rows of pages and looks exactly like the cut line between two rows of
anything else.

The ordering is derived rather than tabulated. `impose/fold.py` models the
sheet as physical cells, applies the folds, and reads the finished pile the way
a person reads the booklet. The check that it is right is that a signature
folded *once* comes out identical to what perfect binding has always produced,
surface for surface.

### Perfect binding with folded sections

`perfect` gathers sections; how a section is made is the choice. By default it
nests several singly-folded sheets. `--folded` makes each section one sheet
folded instead, which is the same imposition as `signature` — so the job
reports itself as one:

```
$ impose perfect book.pdf --section-pages 8            # two nested sheets
perfect-bound: 12 pages onto 4 sheet(s) at 2 up (2 × 1 upright)

$ impose perfect book.pdf --section-pages 8 --folded   # one folded sheet
signature: 12 pages onto 2 sheet(s) at 4 up (2 × 2 upright)
```

Same book, same 8-page sections, half the sheets.

## Creep

Nested sheets push out. An inner sheet's fold sits further toward the opening,
so its leaf protrudes, and trimming the folded book at one common line takes
more off the inside than the outside. Left alone, the fore-edge margin shrinks
page by page as you work inward — visible by the middle of a thick booklet.

Give `impose` the thickness of one sheet and it compensates, sliding each
leaf's image toward the spine by as much as its own fold has been displaced:

```bash
impose saddle book.pdf --paper-caliper 0.1mm
```

Measure the caliper rather than guess it — a micrometer on twenty sheets,
divided by twenty, is how a shop gets that number. The outermost sheet has
nothing wrapping it and does not creep at all; depth restarts with each section
of a perfect-bound book, since sections are gathered rather than nested.

**Depth belongs to the page, not the sheet.** A folded signature is a nest
inside one piece of paper: cut its bolts and the first leaf pairs with the
last, the second with the second last, and so on inward. So its outer leaves
sit at depth 0 and do not creep while its inner leaves do — on the same sheet,
through the same press pass. The plan carries each page's depth in the nest and
`--paper-caliper` says what one step of depth costs, which is the only model
that describes a saddle sheet, a gathered section and a folded signature at
once.

What moves is the **image inside its cell**, never the cell. The fold is where
the fold is, and sliding both halves of a spread toward it would only overlap
them.

## Cover

A perfect-bound cover is a separate sheet wrapped around the text block. The
spine panel is the thickness of that block: the imposed leaves — one leaf is
two pages, and blanks added to finish a section count — times the gauge of the
text paper. `--paper-caliper` is that gauge, the same measurement creep uses,
and it is required here. `--glue` adds the film once the block is glued, and
nothing else. A caliper set on a finished book includes the two covers as
well; that larger number is the book on the shelf, and using it as the panel
makes the panel too wide.

```bash
# An 80-page A5 novel, 0.1 mm text stock, 5 mm hinges.
impose cover novel.pdf --paper-caliper 0.1mm --hinge 5mm
```

```
cover: spine 4 mm (40 leaves × 0.1 mm), hinges 5 mm, flat 310 × 210 mm
```

The flat is back, hinge, spine, hinge, front. Back and front are the finished
trim of the text. The scores are drawn dashed, and the outer edges are cut.
`--hinge` is the score allowance on each side. `--cover-caliper` supplies it
when you would rather give the thickness of the cover stock; it is not added
to the spine.

Without `--artwork` the sheet is a labelled template, for agreeing the flat
before the cover is designed. With it, the file is that flat already — one
page the outside, or two the outside and the inside — and it has to be the
calculated size. The inside is placed as drawn. A cover is one cell, so there
is no column for the press flip to swap.

## Bindery marks

A gathered book is sections set one on the next, then milled and glued. The
sheet carries three things for that.

```bash
impose perfect novel.pdf --section-pages 16 --grind 3mm --lap 10mm
```

`--grind` is what the mill takes off the binding edge of each leaf. The two
pages of the spread retreat from the fold by that much, so after milling the
finished page is still the trim. It is not added to the spine of the cover:
the bulk of the block is the paper and the glue, and the grind only shortens
the leaves.

Each section gets a black bar on its spine, stepped down from the head, and a
letter at the foot: A, then B, and on past Z. Gathered in order the bars make
a diagonal, and a missing section breaks it. The bar sits in the grind gap,
so the mill removes it; with no grind it sits on the fold. The letter sits
outside the foot trim. `--no-collation` leaves both off. An inner sheet of a
nested section carries neither, because folding hides it.

`--lap` is extra paper on the foot of each sheet's lowest page, the lip a
folder grabs. The final trim takes it off.

## Bindery limits

A saddle-stitched book can only be so thick before the stapler struggles: the
constraint is bulk at the spine, not page count. Fifteen nested sheets — sixty
pages — holds for thin stock, bond and coated up to about 150 gsm. Heavier
paper bulks up faster and staples fewer, so the figure is a parameter rather
than a constant.

```
$ impose saddle book-64pp.pdf
impose: warning: 16 nested sheets exceeds the 15 that staple cleanly (60
pages). Thicker books are usually gathered into sections and perfect bound
instead.
```

The job still runs — it is your press and your stapler — and
`--max-nested-sheets` sets the limit for the stock in hand. Warnings go to
stderr even under `--quiet`, since a book that will not staple is not something
to keep quiet about.

## Marks

Marks start 2 mm clear of the trim and run 3 mm, reserving 5 mm beyond the trim
on each marked edge.

They are deliberately small, and the reason is the sheet. On an SRA3-class
press every millimetre of margin is a millimetre not available to the artwork,
and the difference between reserving 5 mm and 8 mm is the difference between
eight A6 up and four. A 3 mm mark is short but plenty to line a guillotine up
on. Raise them where the sheet can afford it; nothing depends on the defaults.

Marks sit at the ends of each cut line, out beyond the form, because that is
how a guillotine is used: the operator lines the blade up on a pair of marks at
opposite edges of the sheet and cuts the whole way across. A mark in the middle
of the form would be cut through; one inside the trim would be delivered to the
customer.

A fold, such as a saddle spine, is drawn dashed, and it is drawn whether or not
a cut line already runs there. A spread that folds down its own middle has a
fold and no cell boundary — which is what every two-stage form is — and it
still has to be marked.

Colour is selectable, and both answers are right somewhere:

```python
MarkStyle(colour="registration")   # default
MarkStyle(colour="black")
```

`registration` is a Separation `/All` colorant at full strength with overprint
on, so the mark appears on every plate at once. That is what offset work needs:
a black mark sits on the black plate alone, which gives no colour-to-colour
reference and gives the cutter nothing at all on a job with no black in it.

`black` is K only. On a digital press there are no plates to register — the
marks are only guiding the knife and the folder — and 400% coverage in the trim
zone risks setting off onto the next sheet.

### Registration targets and colour bars

Two more things a press sheet usually carries, both off unless asked for:

```bash
impose saddle book.pdf --registration --colour-bar
```

**Registration targets** — a ringed bullseye with a crosshair, one on each side
of the form, in registration colour. Where the separations are out, the rings
and the cross stop agreeing, which is what makes them readable at a glance
rather than by measurement.

**A colour bar** — each process ink solid and in quarter steps, the two-colour
overprints that show trapping, and a three-colour grey. It sits flush to the
tail of the sheet, in the waste, and the patches are laid down in DeviceCMYK
directly, since their whole purpose is to put a known ink value on the sheet
for a densitometer to read back.

Both are placed only where the margin has room, and the bar is dropped
entirely if the patches would come out narrower than an instrument aperture can
read — an unreadable bar is worse than none, because it looks like a check that
was made.

This is a working bar, not a standardised one. Fogra, Ugra and GATF wedges are
specified objects with their own patch geometry. A job that needs one embeds
the file it is licensed to use; see [A control strip](#a-control-strip).

### A cutter path

Crop marks tell a person where to set a guillotine. A Zünd or a Kongsberg
follows a path. `--cut` draws a closed outline around each piece, stroked in a
spot colour and placed on a layer marked as an ISO 19593-1 Cutting step
(`/Structural` / `/Cutting`). The spot name defaults to `CutContour`, which is
what Fiery, ONYX, and most Zünd workflows are set to extract. `--cut-name`
matches a tool the cutter already has, such as `Through Cut`.

```bash
impose nup cards.pdf --cut
impose gang cards.pdf --cut --cut-name "Through Cut"
```

The path overprints, so it does not knock the artwork out, and a viewer shows
it in magenta. A press that does not know the name will print that line.
Nothing is drawn over the path.

Each piece is its own outline. Two pieces that meet with no gutter are cut
twice, once around each. An empty cell is left alone.

A bound schema has no path. The book is trimmed on a guillotine after it is
folded or gathered, and an outline around each page on the flat sheet would
cut the book apart. `nup`, `cutstack`, `steprepeat`, `gang`, and `cover` are
the schemas the knife separates.

### A control strip

`--strip FILE` embeds that page whole, at the size it was made, flush to the
tail in the band the working colour bar would have used. The drawing stays the
file's own: a wedge whose patches have moved is a different wedge. One page,
upright. If the tail cannot hold it, the job is refused and the message names
the strip and the room.

```bash
impose nup cards.pdf --strip wedge.pdf
```

Asked for together with `--colour-bar`, the strip is the bar and the working
row is left off.

### The slug line

A press sheet that has left the prepress desk carries no record of where it
came from. `--slug` is that record, set vertically in the side margin and cut
away when the job is trimmed:

```
$ impose saddle book.pdf --slug
book.pdf · sheet 1/4 front · saddle-stitch 2×1 · indigo-5000 · 2026-09-14 09:31
```

The file, then the sheet and side, then what it was imposed for, then when.
Sheet and side come first after the name because that is what someone holding a
stack is trying to settle; the press and the grid are there to catch a sheet
imposed for one machine being run on another.

**Where it goes is decided by what it must not cost.** Every millimetre of
margin is a millimetre not available to the artwork, so the slug is not allowed
to enlarge the allowance — it lives in space the sheet already has spare. On an
Indigo 5000 that is the sides, 8 to 18 mm across the jobs measured, because a
form on a press whose sheet is taller than it is wide runs out of width first.
The head and tail can come down to half a millimetre on a full sheet.

Two places it is deliberately not put. **Not in the bleed**: that band is the
artwork running past the trim so the knife has tolerance, and it is exactly
where the cut is allowed to wander — ink there can be delivered on the finished
piece. **Not in the crop-mark band**: the type needs 3.67 mm from ascender to
descender at the default 8 pt, and the band is 3 mm. `--slug-size` moves it;
the ceiling is the form's height rather than the margin, since a taller line
is a longer one and the fields start dropping.

Where the margin has no room the line is left off rather than shrunk or moved
inward, the same rule the colour bar follows. `--sheet fit` makes the page the
form, so those jobs get none — and the font is then not embedded at all.

If the line is too long for the form it is shortened by dropping whole fields
from the end, in the order they are written, so the least useful goes first:

```
200 mm of form   Catálogo-primavera-2026.pdf · sheet 1/4 front · saddle-stitch 2×1 · indigo-5000 · 2026-09-20 10:15
160 mm           Catálogo-primavera-2026.pdf · sheet 1/4 front · saddle-stitch 2×1 · indigo-5000
100 mm           Catálogo-primavera-2026.pdf · sheet 1/4 front
 60 mm           Catálogo-primave… · sheet 1/4 front
 40 mm           Catá… · sheet 1/4 front
```

The name is shortened last, and from its end, because the beginning of a name
is what identifies it.

**The font is bundled and embedded**, because PDF/X requires every font
embedded and a font found on the machine would mean sheets that conform from
one install and not from another. It is IBM Plex Mono Regular under the SIL
Open Font License, in `impose/fonts/`, and the reasons for that particular face
are written down beside it. The line is set K-only: it is information for a
person, not a device for registering plates, so registration colour would put
400 per cent ink in the margin for nothing.

**Only the glyphs the slug uses are embedded.** The bundled face is 134 kB and
82 per cent of that is the outlines of 1028 glyphs; a slug line uses about
thirty. Cutting the rest away takes the cost on a real catalogue from 58 kB to
10 kB — 12 per cent of the file down to 2. The name carries the six-letter tag
PDF requires of a subset, so a reader can tell it from the whole face:
`/DABAON+IBMPlexMono-Regular`.

The subset keeps the original glyph numbering rather than packing it densely.
That is the whole design: renumbering would force `cmap` to be rewritten,
`hmtx` rebuilt and every composite glyph's component references renumbered
inside its own outline data, and all three stay correct untouched if the
numbers do not move. A glyph nobody needs simply becomes a zero-length entry in
the index. It costs a couple of kilobytes of sparse index against a quantity of
machinery that could be subtly wrong — and a subsetter is the kind of code that
fails silently, producing a font that parses, embeds and renders every glyph
but one.

Composite glyphs bring their components: `á` is an outline that says *draw
glyph 68 here and glyph 941 there*, and dropping a component would leave the
accent off — which on a Spanish job name is exactly the failure this face was
chosen to avoid.


## PDF/X

A PDF/X file says two things beyond ordinary PDF: it names the printing
condition it was prepared for — an OutputIntent holding the ICC profile the
separations assume — and it declares which part of ISO 15930 it claims. Both
are carried onto the imposed sheets, along with `/Trapped` and a PDF version no
older than the claim requires.

```python
result = impose_document("book.pdf", "book-imposed.pdf")
print(result.pdfx)     # 'PDF/X-4'
```

An OutputIntent is carried across even when no PDF/X part is claimed, since it
names what the separations were built for either way.

**This preserves a declaration; it does not create or check one.** Conformance
is a preflight question — embedded fonts, colour spaces, transparency — and
answering it is a different program. If the source conformed and the imposition
adds nothing that breaks it, the output should too, but only preflight can tell
you it does. `Identity.is_complete` will tell you if the *source* claimed
PDF/X without an OutputIntent to back it, which the imposed file inherits.

## Installation

Python 3.10 or newer. Nothing to install first and nothing to build:

```bash
pip install impose-pdf
```

**impose is not on PyPI yet.** Until it is, install [from
source](#from-source) — same result, and it works today.
[INSTALL.md](INSTALL.md) is the whole procedure, step by step: the command
from a version tag, then a watched folder under systemd or launchd, with
what each failure on the way looks like. Its Linux half is also two
four-minute animations, without sound:
[Linux with apt](media/installing-impose-on-linux.mp4) and
[Gentoo with emerge](media/installing-impose-on-gentoo.mp4), the second
on a systemd profile. The current version is
0.4.0; `impose --version` says which one an install is, and
[CHANGELOG.md](CHANGELOG.md) says what changed between two of them.

The distribution is `impose-pdf` because `impose` on PyPI belongs to an
unrelated imaging project. The import package and the command are both
`impose`.

### What that pulls in

One runtime dependency, `pikepdf>=10`, and that it is only one is deliberate:
[Licence](#licence) says why it is this library and not another. A fresh
virtual environment ends up holding five packages besides pip itself, and no
more:

| package | why it is there |
|---|---|
| `impose-pdf` | this project — a pure-Python wheel with no compiled parts of its own |
| `pikepdf` | reads and writes the PDF, and carries QPDF along with it |
| `lxml`, `Pillow`, `packaging` | pikepdf's own, not used here directly |

No Ghostscript, no pdftk, no ImageMagick, no `apt install libqpdf-dev`, no
compiler. The pikepdf wheel ships QPDF inside it as a shared library, so `pip
install` is the whole of it — measured on an empty virtual environment:
pikepdf 10.17.0 with QPDF 12.4.2 bundled, then `impose nup` imposing a file.

That holds wherever pikepdf publishes a wheel, which is Linux, macOS and
Windows on the usual architectures. Somewhere it does not, pip builds pikepdf
from source and QPDF's development headers become your problem — which is an
argument for checking `pip install pikepdf` on its own first, before
suspecting anything here.

The face the slug line is set in is bundled in the package, so there is no
font to install and no fontconfig lookup at run time. It is 134 kB, and only
the glyphs a given slug uses are embedded in the output.

### Optional, and none of them dependencies

Nothing in the package imports any of these. The first two are what drives a
watched folder rather than anything impose talks to.

| | for | install |
|---|---|---|
| `inotify-tools` | `watch-inotify.sh`, the Linux watcher, unless the policy says `POLL` | `apt install inotify-tools` |
| `fswatch` | `watch-fswatch.sh`, the macOS watcher, unless the policy says `POLL` | `brew install fswatch` |
| `pypdfium2` | `tools/check-artwork.py`, which renders to measure ink | `pip install pypdfium2` |
| `black`, `isort`, `mypy`, `pylint` | development | `pip install -e ".[dev]"` |

### From source

```bash
git clone https://github.com/eduardofrank/impose-pdf.git
cd impose-pdf
python -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/python -m unittest discover -s tests -t .
```

That is `main`. Each version is a git tag, `v` and the number, so a folder that
should stay on a known version installs the tag instead — `git checkout v0.4.0`
before the `pip install`, and read the version's section of the changelog
before moving a folder to it.

Python 3.10, 3.11, 3.12, 3.13 and 3.14 are all supported, and every push runs
the suite on all five, and on pikepdf 10.0.0, the oldest it allows.

## Presses

| profile | sheet | imageable | gripper |
|---|---|---|---|
| `indigo-5000` | 320 × 470 mm | 310 × 450 mm | 12 mm |
| `indigo-7000` | 330 × 482 mm | 317 × 464 mm | 12 mm |
| `indigo-12000` | 750 × 530 mm | 740 × 510 mm | 12 mm |
| `sra3` | 320 × 450 mm | 310 × 440 mm | 5 mm |

These figures are **nominal**. A press is a physical machine with its own
history — confirm them against yours before committing a job, and override
where they differ.

### Your own machine

`--margins` is the border the press cannot image, measured in from the sheet
edges. Give it one length for all four, or name only the edges that differ
from the profile:

```bash
impose saddle book.pdf --margins bottom=14mm,top=7mm
```

An edge the figure does not name keeps the profile's — a shop that measured
its own gripper strip said nothing about the other three, and reading that as
nothing would widen the imageable area past what the press can print. A single
length replaces the border whole, and where there is no profile to keep, an
edge not named is nothing.

`--press` takes a size as well as a profile name, for a machine this tool has
no profile for. On its own, that is a press whose whole sheet images — a
device fed cut sheets. With a border, it is the machine in the room:

```bash
impose nup cards.pdf --up 2x4 \
    --press 330mmx482mm --margins bottom=12mm,top=6mm,left=5mm,right=5mm
```

`--imageable` gives the printable area instead of the border, and centres it
in the sheet. It is the simple case, and it is the one the trade gets wrong:
centring splits the unimageable border equally, and no press does that. Where
the gripper edge differs from the tail — it always does — the figures are a
border, so give `--margins`.

`--gripper` says which edge the grippers hold, and so which goes into the
machine first. It is fixed with respect to the sheet, not to the artwork:
turning a form to make it fit turns the form, never the gripper.

`--sheet` runs a sheet smaller than the press maximum. The border is measured
in from the sheet edges, so a short sheet keeps its gripper strip and loses
the difference at the tail. A sheet the press cannot take is refused with both
figures rather than imposed onto paper that will not feed:

```
$ impose nup cards.pdf --sheet 400mmx600mm
impose: indigo-5000 takes at most 320 × 470 mm; asked for 400 × 600 mm.
```

Check what the options came to before committing a job:

```bash
impose fit A6 --press 330mmx482mm --margins bottom=12mm,top=6mm
```

```
105 × 148 mm on 330mmx482mm, imageable 330 × 464 mm
  8 up, 2 × 4 turned, form 300 × 432 mm
  6 up, 2 × 3 upright, form 214 × 452 mm
```

The same three options are available to a caller:

```python
from impose.geometry import Insets
from impose.press import custom
from impose.units import MM

mine = custom("mine", sheet="SRA3", margins=Insets(
    left=5 * MM, right=5 * MM, bottom=12 * MM, top=8 * MM,
))
```

## Roadmap

| | |
|---|---|
| ✅ | `geometry` — PDF-native value types |
| ✅ | `units` — PDF points, ISO/ANSI/RA/SRA sheets |
| ✅ | `boxes` — ISO 32000 page boxes, `/Rotate`, PDF/X detection |
| ✅ | `press` — sheet, asymmetric margins, gripper edge |
| ✅ | `plan` — page order as integers, with validation |
| ✅ | `layout` — gutters, bleed shaving, form fitting |
| ✅ | `schemas.saddle` — saddle stitch, sheets nested and stapled on the fold |
| ✅ | `schemas.perfect` — perfect bound, sections gathered and glued |
| ✅ | `schemas.nup` — consecutive pages in reading order |
| ✅ | `schemas.steprepeat` — one item repeated to fill the sheet |
| ✅ | `schemas.cutstack` — cut into stacks that reassemble in order |
| ✅ | `marks` — cut and fold marks, registration or K-only |
| ✅ | `render` — pikepdf output, registration marks with overprint |
| ✅ | `job` — one call from source document to imposed file |
| ✅ | `pdfx` — OutputIntent and conformance keys carried through |
| ✅ | `cli` — the `impose` command |
| ✅ | `marks` — registration targets and colour bar |
| ✅ | `fold` — signature folding derived, head to head or foot to foot |
| ✅ | `schemas.signature` — one sheet folded twice or more, sections gathered |
| ✅ | `font` — the bundled face read and embedded, as PDF/X requires |
| ✅ | `slug` — what the sheet is, set in the margin it already has spare |
| ✅ | `subset` — only the glyphs the slug uses are embedded |
| ✅ | Uniform-page gate — mixed sizes, orientations and offsets refused by name |
| ✅ | `fit` — densest grid, orientation, and run waste |
| ✅ | `fit` from a file, and for the bound schemas' spread |
| ✅ | `fit` for signatures — biggest fold that fits, or a named section size |
| ✅ | Bindery limits — a saddle book too thick to staple is named, and the limit is a parameter for the stock in hand |
| ✅ | `--dry-run` — the real call with one flag changed, so it describes the job that would run |
| ✅ | `creep` — fore-edge push-out compensated per leaf, not per sheet |
| ✅ | `--sheet fit` — a form imposed to be imposed again, with the fold recorded for the second pass |
| ✅ | `repeat` — several complete copies of a bound job on one sheet |
| ✅ | `proof` — a sheet with the folio in each cell, for signing off the order |
| ✅ | `cover` — perfect-bound flat, spine from the text gauge, scores at the hinges |
| ✅ | `bindery` — grind-off, collation marks, signature letters, folder lap |
| ✅ | `ticket` — a job file with the same fields as the command, run again later |
| ✅ | `gang` — different finished sizes on one sheet, cut apart |
| ✅ | `lay` — the form centered, or pinned to the side guide and the gripper |
| ✅ | `cut` — a closed path per piece, in a spot colour on an ISO 19593 Cutting layer |
| ✅ | `strip` — a licensed control wedge embedded whole, at its own size |
| ✅ | A press of your own — sheet, border and gripper edge given, not chosen from a list |
| ✅ | `source` — a page count QPDF had to rebuild is refused, not imposed short |
| ✅ | A page with no stated size is refused, never imposed as the US Letter QPDF puts in its place |
| ✅ | A page tree that lost a page is refused, as a rebuilt page count is |
| ✅ | A job file's mark colour is checked — one of the three words, or refused |
| ✅ | `destination` — the press file flushed to disk and linked into place whole, and nothing overwritten unasked, even by a run that finished first |
| ✅ | A bug in impose is exit 70 and says so — never a `1`, which a folder sends back to the customer |
| ✅ | Where the finished size comes from — a page with no TrimBox is refused, and `--trim-from mediabox` is the opt-in |
| ✅ | `--expect-size` — the finished size a folder of work is supposed to be |
| ✅ | Exit codes a watcher can route on — the source, the job and the shelf told apart |
| ✅ | A claim that is exclusive — a resend is not worked twice, and a restart sweeps up what the events missed |
| ✅ | Events the kernel dropped — `q_overflow` on Linux, a rescan FSEvents asks for on macOS, and the inbox looked through again |
| ✅ | `signals` — a run stopped from outside takes its half-written file with it |
| ✅ | A folder's policy — a stored job with no source, imposed on whatever arrives |
| ✅ | `policy.conf` — what a watched folder is for, written in the folder and parsed, not sourced |
| ✅ | One folder, one service — a systemd template and a launchd plist per watched folder |
| ✅ | One outbox, one folder — the directory a folder writes into claimed at startup |
| ✅ | `LOG_FORMAT=json` — one object a file, for a folder whose log is read by a program |
| ✅ | A watcher that cannot stop quietly — an event source that ends is exit 1, and one that is missing is a refusal |
| ✅ | A filed name is kept — a resend goes beside the artwork it would have replaced |
| ✅ | Only an ordinary file is taken — any spelling of `.pdf`, and never a link or a pipe under that name |
| ✅ | `TIMEOUT` — a limit on one run, so one file cannot stop a folder |
| ✅ | `POLL` — an inbox on a network share, looked through rather than listened to |
| ✅ | `--once` — a folder emptied by a timer: what is there filed, then leave with a status |
| ✅ | The macOS watcher run for real — the live suite against `fswatch` in CI, and a rename into the folder heard |
| ✅ | A lock that knows its holder — the start time and, on Linux, the boot beside the pid, so another user's watcher or a pid that came round again cannot take a live folder |
| ✅ | A timed-out file says so — a sentence beside it for `124`, and for the `137` of a run that would not stop |
| ✅ | A folder or a dot-named PDF in `in/` is named in the log, not passed over in silence |
| ✅ | On macOS every arrival settles at once — a slow upload holds up no file behind it |
| ✅ | `impose-hotfolder` — the watchers and both service templates shipped with the package |
| ✅ | `py.typed` and mypy — the package type-checked in the gate, and its annotations shipped |
| ✅ | Versions — a tag per version and a changelog that says what a folder will notice |

## Several copies to a sheet

A saddle spread often uses a fraction of the sheet. A 16-page half-letter
booklet is a 279 × 216 mm spread on a 310 × 450 mm imageable area — 43% of it,
with 234 mm of height wasted on every sheet. The room left over holds another
whole copy of the same book:

```
$ impose saddle booklet.pdf
saddle-stitch: 16 pages onto 4 sheet(s) at 2 up (2 × 1 upright), ...

$ impose saddle booklet.pdf --repeat auto
saddle-stitch: 16 pages onto 4 sheet(s) at 2 up (2 × 1 upright), 2 copies per sheet, ...
```

Four sheets either way — but the second gives **two** finished books, so the
press cost per book halves. A quarter-letter booklet goes four to a sheet.
`impose fit booklet.pdf --schema saddle` answers how many share one before you
commit to it, and `--repeat 1x2` pins the arrangement if you would rather say
it than have it chosen. A grid that will not fit is refused and says so in the
form's own measurements:

```
$ impose saddle booklet.pdf --repeat 2x2
impose: 2 × 2 copies of the saddle-stitch form (283.4 × 219.9 mm each) do not
fit. The imposed form is 445.8 × 572.8 mm ... and the imageable area is
310 × 450 mm.
```

Each sheet carries **copies of one signature**, not consecutive ones. Cut down
the gutter and there are two identical folded sets, one for each copy — no
collation to get wrong. That is the arrangement a run wants; for a single
exemplar off the fewest sheets, use larger [signatures](#signatures) instead.

### Doing it in two passes yourself

`--repeat` runs two passes internally and never writes the intermediate. The
same thing by hand:

```bash
impose saddle booklet.pdf --sheet fit --marks none -o forms.pdf
impose steprepeat forms.pdf -o press.pdf
```

The output is identical — same pages, same form positions, same marks — so
either is safe. Do it by hand when you want to inspect the form, or to feed a
form that came from somewhere else.

Two passes rather than one wider grid is a deliberate choice. The form's own
folds butt and the cut between copies does not, so a single pass would need a
gutter that differed from boundary to boundary rather than per axis.

Leave the second pass to choose its grid. Pinning it with `--up` also turns off
the auto-orientation that made the grid fit, so a form that needs turning a
quarter will be refused.

Leave the marks off the form as well. They would sit outside its TrimBox, which
the second pass clips to, so they would be silently discarded — the fold is
carried across as a record instead, and the second pass draws it.

The second pass fills each sheet with **copies of one signature**. Cut down the
gutter and there are two identical folded sheets, one for each copy of the
booklet — the halves are interchangeable, so there is no collation to get
wrong.

**The run is not in the file.** Four signatures give four press sheets whatever
the order quantity; how many times to print each is a press setting. Baking a
hundred copies into the PDF would mean 400 pages saying what 8 pages already
say. `impose fit -n` answers how many sheets a quantity needs.

`steprepeat` reads an even-page document as front-and-back pairs and gives each
pair its own sheet. Use `--sides` where an even document is really that many
single-sided items.

Leave the first pass unmarked and the form keeps its natural boxes — the spread
is the trim, the bleed is bleed. The second pass then places it by that trim
and the two 2 mm bleeds meet in the middle of the 4 mm gutter, so one cut
serves both halves.

### The fold survives the second pass

A form is a rectangle of artwork to the pass that places it, with no way to
know a spine runs down the middle. So the first pass **records** where it
folds, and the second draws the mark from its own geometry:

```
$ impose saddle booklet.pdf --sheet fit --marks none -o forms.pdf
$ impose steprepeat forms.pdf -o press.pdf
```

The finished sheets carry a dashed mark at each booklet's spine, at the head
and the tail, alongside the cut marks at the form boundaries. The fold goes
through the same matrix as the artwork, so a form the second pass turns has its
spine come out running the other way, marked correctly.

The record is a private `/Impose` key on the page. PDF readers ignore what they
do not know and PDF/X conformance is unaffected; a file that has been through
another program in between simply arrives without one. For that case — or for
a form some other program imposed — `--fold vertical` or `--fold horizontal`
says each piece folds down its own middle on that axis, and `--fold none`
ignores a record that is there.

How many forms fit an Indigo 5000, at 2 mm bleed:

| booklet | form | per sheet |
|---|---|---|
| quarter letter, 108 × 139.7 mm | 220 × 143.7 mm | **4 up** (2 × 2 turned) |
| half letter, 215.9 × 139.7 mm | 435.8 × 143.7 mm | **2 up** (2 × 1 turned) |
| half letter, 139.7 × 215.9 mm | 283.4 × 219.9 mm | **2 up** (1 × 2 upright) |
| letter, 215.9 × 279.4 mm | 435.8 × 283.4 mm | 1 up — no saving |

`impose fit BOOKLET.pdf --schema saddle` works these out for any size, and
prints the two commands to run.

Leave the marks off the first pass. The second pass places the form by its
TrimBox and clips to it, and a first pass's marks sit outside that box by
definition — they would be silently discarded, leaving a file that looks
marked and is not. `--marks none` says what actually happens.

It costs nothing: the second pass draws its own cut marks in the same places,
and the fold is carried across separately.

## Checking artwork

Imposition cannot fix a page whose ground stops short of its own TrimBox. It
prints as an uneven margin at a cut edge, or as a hairline down the spine where
the neighbouring page reaches and this one does not — invisible on screen,
obvious once folded.

```bash
pip install pypdfium2
python tools/check-artwork.py catalogue.pdf
```

It renders a narrow band along each trim edge of each page and reports how far
in the first ink appears. Deliberately not part of `impose` and never run when
imposing: it needs a renderer, which the library takes some trouble not to
depend on, and it costs around 50 ms a page on image-heavy work because the
images must be decoded before anything can be measured. Run it on a job you
have reason to doubt.

## Development

[CONTRIBUTING.md](CONTRIBUTING.md) has the house style — how tests are written
here, what a commit message is expected to say, and what a change is likely to
be turned down for. Taking part means following the
[Code of Conduct](CODE_OF_CONDUCT.md), the Contributor Covenant 2.1.

```bash
./.venv/bin/python -m unittest discover -s tests -t .
./.venv/bin/python -m pylint impose tests
./.venv/bin/python -m mypy
./.venv/bin/python -m black --check . && ./.venv/bin/python -m isort --check .
shellcheck impose/hotfolder/*.sh tests/shell/*.sh
bats tests/shell
```

1034 tests today, no system libraries, about eighty-five seconds.
Forty-nine of them run the reference watchers in `impose/hotfolder/`, and
they are nearly all of that time — 79.6 to 80.0 seconds over two runs,
most of it waiting on a clock: two tests of nine seconds each drive the
macOS watcher while it watches files settle, and the six in
`tests/test_watched_folder_poll.py`, about forty seconds between them,
start folders that poll or run `--once` and wait for them to look three
times. They want a shell and `impose` on the
PATH, and say so by skipping where either is missing; the rest are the
library. The suite asserts
geometry and structure rather than pixels: an imposition is right or wrong by
where the trims land on the sheet, and expectations are literals from ISO 216
and ISO 217 rather than restatements of what the code computes.

The last two commands are the shell, and they are the only part of the gate
that wants anything installed on the machine. shellcheck is the linter those
two watchers never had, and it has to be as silent as pylint: they are what a
shop copies as the starting point for a hot folder, so a defect in one of them
is a defect in somebody's production folder. `bats tests/shell` is fourteen tests
that start one of them on a temporary folder, drop a PDF in, and assert which
bucket the file lands in and what status put it there — the service running,
rather than the startup checks the Python tests cover. Under ten seconds
on a Mac against the stand-in, 9.7 to 9.9 over five runs, and it skips itself when there
is no `impose` to run.

A third check on the same material runs in CI only, in the job those two
share: `systemd-analyze verify` on `impose/hotfolder/impose-folder@.service`,
with the watcher installed first at the path the unit names, because verify
checks that `ExecStart=` is executable. It reads the report rather than the
exit status — systemd reports a misspelled directive and carries on, so the
exit status alone would pass a unit saying `Restat=on-failure` — and reads
only the lines naming this unit, because verify loads the host's units too
and a runner has warnings of its own.

A fourth check in that job is the one that keeps this section honest. The
wheel is built there and installed into a virtual environment with no
checkout behind it, and the watcher and the unit everything above uses come
from `impose-hotfolder --path` inside it — a path outside that environment
means the command found the checkout instead, and the step proved nothing.

The binding schemas are checked by **assembling the book and reading it**.
`tests/booklet.py` turns the pages of a nested set of sheets — inward along the
right-hand pages, then back out along the left — and the tests assert the
result reads 1, 2, 3. Cut and stack is checked by simulating the guillotine:
cut the plan into stacks, set them on each other, read the pages. A page-order
bug is invisible in a rendered sheet and obvious the moment the pages are
turned, which is why the old codebase's image-comparison tests could not see
them.

Where two parts of the code can answer the same question, the strongest check
is that they agree. A signature folded once is the ordinary folded sheet, so
`signature.impose(pages, columns=2, rows=1)` must come out identical to
`perfect.impose(pages, section_pages=4)` — surface for surface, page for page.
Those two were written from different starting points, so the agreement says
the folding model is right rather than merely self-consistent. The same holds
for `impose fit`, which predicts a grid that imposing then has to reach, and
for `--dry-run`, which is the real call with one flag changed.

## Licence

MIT — see [LICENSE](LICENSE).

[RUNNING.md](RUNNING.md) is the shop's operating procedure for watched
folders, and [SECURITY.md](SECURITY.md) says what to do about a vulnerability,
what this code does and does not do with a file it did not write, and what a
watched folder should be careful about.

The single dependency is [pikepdf](https://github.com/pikepdf/pikepdf)
(MPL-2.0, over QPDF's Apache-2.0). PyMuPDF is deliberately not used: it is
AGPL-or-commercial, which would make the MIT licence here misleading to anyone
redistributing.

One font is bundled, for the slug line: **IBM Plex Mono Regular**, copyright
IBM Corp., under the [SIL Open Font License
1.1](impose/fonts/LICENSE-OFL.txt). The OFL permits embedding, which matters
because an embedded font travels in every PDF this produces. It keeps its own
terms and ships with its own licence file; it does not affect the MIT licence
on the code. `impose/fonts/README.md` says why that face.
