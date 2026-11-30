# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.

"""Writing the imposed sheets.

Everything upstream of here is arithmetic. This is the only module that knows
what a PDF is, and its job is narrow: put each source page where the layout
says, clipped to what the layout kept, and draw the marks in a colour that will
survive separation.

Pages are placed as form XObjects and moved with a matrix. A source page is
copied once, however many cells show it: the clip, the rotation and the creep
shift differ per cell, and the artwork does not. Nothing is scaled -- a
finished page is the size it is, and a tool that quietly resizes artwork to
make it fit has destroyed the one measurement the customer specified.
"""

from __future__ import annotations

import pikepdf
from pikepdf import Array, Dictionary, Name

from . import SourceError, __version__
from .destination import writing
from .font import describe as describe_font
from .font import load as load_font
from .font import reserve as reserve_font
from .geometry import Rect, placement_matrix
from .layout import PlacedPage, SheetLayout
from .marks import MarkStyle, Patch, Segment, Target, circle_path
from .pdfx import Identity, carry_over, minimum_version
from .pdfx import read as read_identity
from .slug import Slug


def _registration_colorspace(pdf: pikepdf.Pdf) -> Array:
    """The Separation /All colour space, as an indirect colour space array.

    The tint transform ramps every CMYK component from nothing to full, so a
    tint of 1 lays down 100% of each separation and the mark appears on every
    plate.
    """
    tint = pdf.make_indirect(
        Dictionary(
            FunctionType=2,
            Domain=[0, 1],
            C0=[0, 0, 0, 0],
            C1=[1, 1, 1, 1],
            N=1,
        )
    )
    return Array([Name.Separation, Name.All, Name.DeviceCMYK, tint])


def _overprint_state(pdf: pikepdf.Pdf) -> Dictionary:
    """A graphics state that overprints, so marks knock nothing out."""
    return pdf.make_indirect(Dictionary(OP=True, op=True, OPM=1))


def _numbers(*values: float) -> str:
    """Format coordinates for a content stream, without exponent notation."""
    return " ".join(f"{value:.5f}".rstrip("0").rstrip(".") or "0" for value in values)


def _place(page: PlacedPage, name: Name, source_rotation: int = 0) -> str:
    """The content stream fragment that draws one placed page."""
    matrix = placement_matrix(page.clip, page.paint, page.rotation + source_rotation)
    return (
        "q\n"
        f"{_numbers(page.paint.x0, page.paint.y0, page.paint.width, page.paint.height)}"
        " re W n\n"
        f"{_numbers(*matrix)} cm\n"
        f"{name} Do\n"
        "Q\n"
    )


def _draw_bindery(bindery, name: Name) -> str:
    """Collation bars and signature letters, in K.

    A binder reads these on the printed sheet, so they are black rather than
    registration colour. The bars are filled; the letter is set at the foot.
    """
    parts = ["q\n0 0 0 1 k\n"]
    for block in bindery.bars:
        parts.append(
            f"{_numbers(block.x0, block.y0, block.width, block.height)} re f\n"
        )
    if bindery.letters:
        parts.append("0 g\nBT\n")
        for x, y, text in bindery.letters:
            parts.append(
                f"{name} 8 Tf\n1 0 0 1 {_numbers(x, y)} Tm\n{_pdf_string(text)} Tj\n"
            )
        parts.append("ET\n")
    parts.append("Q\n")
    return "".join(parts)


def _draw_slug(slug: Slug, name: Name) -> str:
    """The content stream fragment that sets the slug line.

    K-only, always. A slug is information for a person, not a device for
    registering plates, so putting it in registration colour would lay 400 per
    cent ink in the margin for nothing. The text matrix is a quarter turn
    counter-clockwise, which is what makes it read up the sheet.
    """
    return (
        "q\n"
        "/DeviceGray cs 0 sc\n"
        f"BT\n{name} {_numbers(slug.size)} Tf\n"
        f"0 1 -1 0 {_numbers(slug.x, slug.y)} Tm\n"
        f"{_pdf_string(slug.text)} Tj\nET\n"
        "Q\n"
    )


def _pdf_string(text: str) -> str:
    """*text* as a PDF literal string, WinAnsi encoded and escaped."""
    escaped = bytearray()
    for byte in load_font().encode(text):
        if byte in b"()\\":
            escaped.append(0x5C)
        escaped.append(byte)
    return "(" + escaped.decode("latin-1") + ")"


def _draw_marks(
    marks: list[Segment], colour_name: Name | None, state_name: Name | None
) -> str:
    """The content stream fragment that draws every mark.

    All marks share one stream and one graphics state. Emitting a separate
    stream per line, as some tools do, leaves a sheet carrying dozens of
    fragments for no benefit.
    """
    if not marks:
        return ""
    parts = ["q\n"]
    if colour_name is not None:
        parts.append(f"{colour_name} CS\n1 SCN\n")
    else:
        parts.append("0 0 0 1 K\n")  # DeviceCMYK black: K only
    if state_name is not None:
        parts.append(f"{state_name} gs\n")
    dashed = None
    for mark in marks:
        if mark.dashed != dashed:
            parts.append("[3 3] 0 d\n" if mark.dashed else "[] 0 d\n")
            dashed = mark.dashed
        parts.append(f"{_numbers(mark.width)} w\n")
        parts.append(
            f"{_numbers(mark.x0, mark.y0)} m {_numbers(mark.x1, mark.y1)} l S\n"
        )
    parts.append("Q\n")
    return "".join(parts)


def _spot_colorspace(pdf: pikepdf.Pdf, name: str) -> Array:
    """A separation the cutter reads, shown as magenta where a viewer draws it.

    The alternate is only for display. The name is what a RIP strips out of
    the print and hands to the cutter, so it is never a process colour.
    """
    tint = pdf.make_indirect(
        Dictionary(
            FunctionType=2,
            Domain=[0, 1],
            C0=[0, 0, 0, 0],
            C1=[0, 1, 0, 0],
            N=1,
        )
    )
    return Array([Name.Separation, _pdf_name(name), Name.DeviceCMYK, tint])


def _pdf_name(text: str) -> Name:
    """A PDF name, with characters a name cannot hold written as hex."""
    encoded = "".join(
        (
            char
            if 33 <= ord(char) <= 126 and char not in "#%/()<>[]{}"
            else f"#{ord(char):02X}"
        )
        for char in text
    )
    return Name("/" + encoded)


def _draw_cut(rects: list[Rect], colour: Name, state: Name, prop: Name) -> str:
    """Closed trims, stroked and overprinted, on the Cutting layer.

    ISO 19593-1: a path that may cross the artwork is a spot colour, stroke
    only, overprint on, and nothing is painted over it. The layer carries
    ``/GTS_ProcStepsGroup /Structural`` and ``/GTS_ProcStepsType /Cutting``,
    which is how a finishing device identifies the step without trusting the
    layer's display name.
    """
    parts = [
        f"/OC {prop} BDC\nq\n",
        f"{colour} CS\n1 SCN\n",
        f"{state} gs\n",
        "0.25 w\n",
    ]
    for rect in rects:
        parts.append(
            f"{_numbers(rect.x0, rect.y0)} m\n"
            f"{_numbers(rect.x1, rect.y0)} l\n"
            f"{_numbers(rect.x1, rect.y1)} l\n"
            f"{_numbers(rect.x0, rect.y1)} l\n"
            "h S\n"
        )
    parts.append("Q\nEMC\n")
    return "".join(parts)


def _place_wedge(name: Name, media: Rect, slot: Rect) -> str:
    """The strip's own page, unscaled, with its media origin on the slot."""
    return (
        "q\n"
        f"1 0 0 1 {_numbers(slot.x0 - media.x0, slot.y0 - media.y0)} cm\n"
        f"{name} Do\n"
        "Q\n"
    )


def _draw_patches(patches: list[Patch]) -> str:
    """Colour-bar patches, filled in DeviceCMYK.

    Patches are laid down in process inks directly rather than through the
    output intent, because their whole purpose is to put a known ink value on
    the sheet for a densitometer to read back.
    """
    if not patches:
        return ""
    parts = ["q\n"]
    for patch in patches:
        cyan, magenta, yellow, black = patch.cmyk
        parts.append(f"{_numbers(cyan, magenta, yellow, black)} k\n")
        parts.append(
            f"{_numbers(patch.rect.x0, patch.rect.y0, patch.rect.width, patch.rect.height)}"
            " re f\n"
        )
    parts.append("Q\n")
    return "".join(parts)


def _draw_targets(
    targets: list[Target], colour_name: Name | None, state_name: Name | None
) -> str:
    """Registration bullseyes: two rings and a crosshair through them."""
    if not targets:
        return ""
    parts = ["q\n"]
    if colour_name is not None:
        parts.append(f"{colour_name} CS\n1 SCN\n")
    else:
        parts.append("0 0 0 1 K\n")
    if state_name is not None:
        parts.append(f"{state_name} gs\n")
    for target in targets:
        parts.append(f"{_numbers(target.width)} w\n")
        for radius in (target.radius, target.radius / 2):
            parts.append(f"{_numbers(target.x + radius, target.y)} m\n")
            for curve in circle_path(target.x, target.y, radius):
                parts.append(f"{_numbers(*curve)} c\n")
            parts.append("h S\n")
        reach = target.reach
        parts.append(
            f"{_numbers(target.x - reach, target.y)} m "
            f"{_numbers(target.x + reach, target.y)} l S\n"
        )
        parts.append(
            f"{_numbers(target.x, target.y - reach)} m "
            f"{_numbers(target.x, target.y + reach)} l S\n"
        )
    parts.append("Q\n")
    return "".join(parts)


class Renderer:  # pylint: disable=too-many-instance-attributes
    """Builds an imposed document, one surface at a time."""

    def __init__(self, style: MarkStyle | None = None) -> None:
        self.pdf = pikepdf.Pdf.new()
        self.style = style or MarkStyle()
        self._colorspace: Name | None = None
        self._state: Name | None = None
        self._font: pikepdf.Object | None = None
        # Every character any slug in this document sets. The font cannot be
        # cut down until they are all known, which is not until the last page
        # has been added -- so the object is reserved now and described at
        # save time.
        self._slug_characters: set[str] = set()
        self._min_version = "1.4"
        # One copied form per source page. Keyed by the document as well as
        # the page, because add() is handed its source each time and page 0
        # of two documents is not the same page.
        self._forms: dict[tuple[int, int], pikepdf.Object] = {}
        # Each source's pages, listed once. `source.pages[index]` is not a
        # lookup: it costs time in proportion to the length of the document,
        # so taking every page that way made a run quadratic. Measured, 45 us
        # a page at 2000 pages and 359 us at 16000 on pikepdf 10.12, and 169
        # and 678 us on 10.18.1, where it was 17 s of a 20 s run of 20000
        # pages. Walking `source.pages` once is linear. The document is kept
        # beside its list so that the id it is keyed by cannot be reused by
        # another while this holds it.
        self._pages: dict[int, tuple[pikepdf.Pdf, list[pikepdf.Page]]] = {}
        # The Cutting layer and its spot colour space, made on the first cut.
        self._cut: tuple[pikepdf.Object, pikepdf.Object] | None = None
        self._wedge: pikepdf.Object | None = None

    def carry_over(self, source: pikepdf.Pdf) -> Identity:
        """Copy *source*'s printing condition and PDF/X claim onto the output.

        Returns what was found, so a caller can report a source that claimed
        PDF/X without ever carrying an OutputIntent to back it.
        """
        identity = read_identity(source)
        carry_over(self.pdf, source, identity)
        required = minimum_version(identity.version)
        if identity.declares_pdfx:
            # A PDF/X file conformed at the version it was written at, and the
            # older parts pin that version rather than set a floor. Writing it
            # newer than it arrived would break the claim we are preserving.
            self._min_version = max(str(source.pdf_version), required or "1.3")
        else:
            for candidate in (str(source.pdf_version), required):
                if candidate:
                    self._min_version = max(self._min_version, candidate)
        return identity

    def add(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        layout: SheetLayout,
        source: pikepdf.Pdf,
        *,
        marks: list[Segment] | None = None,
        targets: list[Target] | None = None,
        bar: list[Patch] | None = None,
        source_rotation: int = 0,
        folds: tuple[tuple[float, ...], tuple[float, ...]] = ((), ()),
        slug: Slug | None = None,
        bindery=None,
        cut: list[Rect] | None = None,
        cut_name: str | None = None,
        wedge: tuple[pikepdf.Pdf, Rect, Rect] | None = None,
    ) -> pikepdf.Page:
        """Draw one imposed surface as a new page."""
        sheet = Rect.from_size(layout.sheet)
        page = self.pdf.add_blank_page(
            page_size=(layout.sheet.width, layout.sheet.height)
        )
        stream: list[str] = []
        for placed in layout.printed:
            if placed.source is None:
                continue
            name = page.add_resource(
                self._source_form(source, placed.source), Name.XObject
            )
            stream.append(_place(placed, name, source_rotation))
        if marks or targets:
            resources = self._mark_resources(page)
            if marks:
                stream.append(_draw_marks(marks, *resources))
            if targets:
                stream.append(_draw_targets(targets, *resources))
        if bar:
            stream.append(_draw_patches(bar))
        if slug is not None:
            self._slug_characters |= set(slug.text)
            stream.append(_draw_slug(slug, self._slug_font(page)))
        if bindery is not None and (bindery.bars or bindery.letters):
            self._slug_characters |= set(bindery.text)
            stream.append(_draw_bindery(bindery, self._slug_font(page)))
        if wedge is not None:
            pdf, media, slot = wedge
            strip = page.add_resource(self._wedge_form(pdf), Name.XObject)
            stream.append(_place_wedge(strip, media, slot))
        if cut and cut_name:
            # Last, so nothing is painted over the path. ISO 19593-1 requires
            # that of a step whose objects may meet the artwork.
            colour, state, prop = self._cut_resources(page, cut_name)
            stream.append(_draw_cut(cut, colour, state, prop))
        # latin-1 rather than ascii: a content stream is bytes, and a slug
        # carrying a job called Catálogo puts 0xE1 in a string literal. Every
        # other fragment here is ASCII, which latin-1 encodes identically.
        page.contents_add(pikepdf.Stream(self.pdf, "".join(stream).encode("latin-1")))
        _set_boxes(page, sheet, layout, folds)
        return page

    def _source_form(self, source: pikepdf.Pdf, index: int):
        """The form XObject for one source page, copied into this document once.

        ``as_form_xobject`` sets ``/BBox`` from the source TrimBox, which would
        clip the bleed away before it could be placed. The form carries the
        whole sheet the page was drawn on; what actually shows is this
        renderer's own clip, written into the content stream per cell.
        """
        key = (id(source), index)
        cached = self._forms.get(key)
        if cached is not None:
            return cached
        # Copying a page is the first time its content is read, and so the
        # first time a stream that cannot be decoded says so. QPDF's own
        # exception came straight out of here as a stack trace -- 17 of 676
        # mutations of a valid file -- and it is the file that is wrong.
        listed = self._pages.get(id(source))
        if listed is None:
            listed = self._pages[id(source)] = (source, list(source.pages))
        try:
            foreign = listed[1][index]
            form = foreign.as_form_xobject()
            form.BBox = Array(list(foreign.mediabox))
            copied = self.pdf.copy_foreign(form)
        except pikepdf.PdfError as error:
            raise SourceError(
                f"Page {index + 1} cannot be copied onto a sheet, because its "
                f"content cannot be read: {error}"
            ) from error
        self._forms[key] = copied
        return copied

    def _wedge_form(self, source: pikepdf.Pdf):
        """The strip as one form, copied once and placed on every sheet."""
        if self._wedge is not None:
            return self._wedge
        foreign = pikepdf.Page(source.pages[0])
        form = foreign.as_form_xobject()
        # The whole page, including anything outside its trim. A wedge is the
        # file the licensor drew, and clipping it would drop a patch.
        form.BBox = Array(list(foreign.mediabox))
        self._wedge = self.pdf.copy_foreign(form)
        return self._wedge

    def _cut_resources(self, page: pikepdf.Page, spot: str) -> tuple[Name, Name, Name]:
        """Spot colour, overprint, and the Cutting layer, created once."""
        if self._cut is None:
            ocg = self.pdf.make_indirect(
                Dictionary(
                    Type=Name.OCG,
                    Name=spot,
                    GTS_Metadata=Dictionary(
                        GTS_ProcStepsGroup=Name("/Structural"),
                        GTS_ProcStepsType=Name("/Cutting"),
                    ),
                )
            )
            space = self.pdf.make_indirect(_spot_colorspace(self.pdf, spot))
            self.pdf.Root.OCProperties = Dictionary(
                OCGs=Array([ocg]),
                D=Dictionary(
                    BaseState=Name("/ON"),
                    ON=Array([ocg]),
                    Order=Array([ocg]),
                ),
            )
            self._min_version = max(self._min_version, "1.5")
            self._cut = (ocg, space)
        layer, colorspace = self._cut
        colour = page.add_resource(colorspace, Name.ColorSpace)
        state = page.add_resource(_overprint_state(self.pdf), Name.ExtGState)
        prop = page.add_resource(
            Dictionary(Type=Name("/OCMD"), OCGs=Array([layer])),
            Name("/Properties"),
        )
        return colour, state, prop

    def _slug_font(self, page: pikepdf.Page) -> Name:
        """The font object, reserved once and shared by every page."""
        if self._font is None:
            self._font = reserve_font(self.pdf)
        return page.add_resource(self._font, Name.Font)

    def _mark_resources(self, page: pikepdf.Page) -> tuple[Name | None, Name | None]:
        """Colour space and graphics state for marks, added to *page*."""
        if self.style.colour == "black":
            return (None, None)
        colorspace = page.add_resource(
            _registration_colorspace(self.pdf), Name.ColorSpace
        )
        state = page.add_resource(_overprint_state(self.pdf), Name.ExtGState)
        return (colorspace, state)

    def save(self, path, *, linearize: bool = False, overwrite: bool = False) -> None:
        """Write the document, compressed and with unused objects dropped.

        A file already at *path* is replaced only if *overwrite*; see
        :func:`impose.destination.writing`.
        """
        if self._font is not None:
            # Now that every page is in, the repertoire is known and the font
            # can be cut to it: the bundled face is 134 kB and a slug uses
            # about thirty glyphs of it.
            describe_font(
                self.pdf, self._font, load_font(), "".join(self._slug_characters)
            )
        with self.pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
            meta["dc:creator"] = ["impose"]
            meta["pdf:Producer"] = f"impose {__version__}"
        # Object streams are a PDF 1.5 feature. A file that must stay at 1.3 or
        # 1.4 -- which the older PDF/X parts require -- cannot have them, and
        # compressing it that way would quietly break the conformance this went
        # to trouble to carry across.
        streams = (
            pikepdf.ObjectStreamMode.generate
            if self._min_version >= "1.5"
            else pikepdf.ObjectStreamMode.disable
        )
        # Written beside the destination and moved onto it: nothing watching
        # the output folder sees a press file at a partial size.
        with writing(path, overwrite=overwrite) as target:
            self.pdf.save(
                target,
                compress_streams=True,
                object_stream_mode=streams,
                linearize=linearize,
                min_version=self._min_version,
            )


def _set_boxes(
    page: pikepdf.Page,
    sheet: Rect,
    layout: SheetLayout,
    folds: tuple[tuple[float, ...], tuple[float, ...]] = ((), ()),
) -> None:
    """Describe the imposed sheet in its own page boxes.

    MediaBox is the sheet as it goes through the press. TrimBox is the whole
    form, so a downstream tool can see the finished area, and BleedBox is that
    plus whatever bleed survived.

    A form made to be imposed again keeps exactly these boxes. The next pass
    places it by its TrimBox and keeps its bleed, which is what makes two of
    them meet correctly in a gutter -- so a first pass meant for a second one
    should carry no marks, since anything outside the BleedBox would be read
    as somebody else's bleed and clipped away.
    """
    page.obj["/MediaBox"] = Array([sheet.x0, sheet.y0, sheet.x1, sheet.y1])
    for name, rect in (
        ("/TrimBox", layout.trim_bounds),
        ("/BleedBox", layout.bleed_bounds),
    ):
        clipped = Rect(
            max(rect.x0, sheet.x0),
            max(rect.y0, sheet.y0),
            min(rect.x1, sheet.x1),
            min(rect.y1, sheet.y1),
        )
        page.obj[name] = Array([clipped.x0, clipped.y0, clipped.x1, clipped.y1])
    _record_folds(page, *folds)


def _record_folds(
    page: pikepdf.Page, fold_x: tuple[float, ...], fold_y: tuple[float, ...]
) -> None:
    """Note where this sheet folds, for a pass that imposes it again.

    A two-stage job puts the form through a second imposition, which sees only
    a rectangle of artwork and has no way to know a spine runs down the middle
    of it. The first pass's own fold marks cannot survive: they sit outside the
    form's TrimBox and the second pass clips to it. So the fact is recorded
    rather than the mark, and the second pass draws the mark where its own
    geometry puts it.

    The coordinates are this page's own user space, the same space as its
    boxes, so nothing has to be rebased when they are read back. ``/Impose``
    is a private key; PDF readers ignore what they do not know, and PDF/X
    conformance is unaffected.
    """
    if not (fold_x or fold_y):
        return
    page.obj["/Impose"] = Dictionary(
        Version=1,
        Folds=Dictionary(X=Array(list(fold_x)), Y=Array(list(fold_y))),
    )
