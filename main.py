import argparse
import sys
from pathlib import Path
from typing import Optional

def parse_pages(pages_str: str, total_pages: int):
    if not pages_str:
        return list(range(total_pages))
    selected = set()
    for part in pages_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
            if start > end:
                start, end = end, start
            # Clamp after ordering, so a range past the last page cannot select pages that don't exist
            start = max(1, start)
            end = min(total_pages, end)
            selected.update(range(start - 1, end))
        else:
            p = int(part)
            if 1 <= p <= total_pages:
                selected.add(p - 1)
    return sorted(selected)

def convert_pdf_to_images(
    pdf_path: Path,
    out_dir: Path,
    image_format: str = "png",
    dpi: int = 200,
    pages: Optional[str] = None,
    transparent: bool = False,
    grayscale: bool = False,
    password: Optional[str] = None,
):
    import fitz  # PyMuPDF

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    out_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(pdf_path)
    try:
        if doc.needs_pass:
            if not password or not doc.authenticate(password):
                raise PermissionError("PDF is password-protected. Provide --password.")
        total = doc.page_count
        page_indices = parse_pages(pages, total)

        # 72 DPI is scale 1.0 in PDF space
        scale = max(1e-3, dpi / 72.0)
        mat = fitz.Matrix(scale, scale)

        # Only PNG supports alpha well; disable alpha for others
        fmt = image_format.lower()
        ext = "jpg" if fmt in ("jpg", "jpeg") else fmt
        alpha = bool(transparent and ext == "png")

        stem = pdf_path.stem
        count = 0

        for i in page_indices:
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=mat, alpha=alpha)
            # Convert to grayscale if requested (robust across PyMuPDF versions)
            if grayscale:
                gray_cs = getattr(fitz, "csGRAY", None)
                if gray_cs is not None:
                    pix = fitz.Pixmap(fitz.csGRAY, pix)
                else:
                    # Fallback: leave as-is if colorspace not available
                    pass

            out_file = out_dir / f"{stem}_p{(i+1):04d}.{ext}"
            if ext == "tiff":
                # Pixmap.save() cannot write TIFF; PyMuPDF hands TIFF output to Pillow.
                try:
                    pix.pil_save(out_file.as_posix(), format="TIFF")
                except ImportError as exc:
                    raise RuntimeError("TIFF output needs Pillow: pip install pillow") from exc
            else:
                pix.save(out_file.as_posix())
            count += 1

        print(f"Saved {count} page(s) to: {out_dir}")
    finally:
        doc.close()

def main(argv=None):
    p = argparse.ArgumentParser(description="Convert PDF pages to images (PyMuPDF).")
    p.add_argument("pdf", type=Path, help="Path to input PDF")
    p.add_argument("-o", "--out", type=Path, default=None, help="Output folder (default: <pdf_stem>_images)")
    p.add_argument("-f", "--format", default="png", choices=["png", "jpg", "jpeg", "tiff"], help="Image format")
    p.add_argument("--dpi", type=int, default=200, help="Render DPI (default: 200)")
    p.add_argument("--pages", type=str, default=None, help="Pages to render, e.g. '1-3,7'")
    p.add_argument("--transparent", action="store_true", help="Use transparent background (PNG only)")
    p.add_argument("--grayscale", action="store_true", help="Output grayscale images")
    p.add_argument("--password", type=str, default=None, help="Password for encrypted PDFs")

    args = p.parse_args(argv)

    out_dir = args.out or (args.pdf.parent / f"{args.pdf.stem}_images")

    try:
        convert_pdf_to_images(
            pdf_path=args.pdf,
            out_dir=out_dir,
            image_format=args.format,
            dpi=args.dpi,
            pages=args.pages,
            transparent=args.transparent,
            grayscale=args.grayscale,
            password=args.password,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()