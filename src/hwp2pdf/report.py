"""How conversion progress reaches the caller: readable lines, or JSON lines for the Mac app."""
import json

WRITE_STEP = {"pdf": "Printing PDF", "docx": "Writing Word file"}


def steps(fmt):
    return ("Reading document", "Laying out pages", WRITE_STEP[fmt], "Checking result")


class TextReporter:
    def __init__(self, fmt="pdf"):
        self.fmt = fmt

    def step(self, src, index):
        pass

    def done(self, src, output, pages, warnings):
        for warning in warnings:
            print(f"⚠️  {src.name}: {warning}")
        if pages is None:
            size = "A4 Word document"
        else:
            size = f"{pages} A4 page{'s' if pages != 1 else ''}"
        print(f"✅ {src.name} -> {output} ({size}, checked: nothing cropped or lost)")

    def failed(self, src, reason, output=None, problems=(), warnings=()):
        for warning in warnings:
            print(f"⚠️  {src.name}: {warning}")
        detail = "".join(f"\n   {p}" for p in problems)
        print(f"❌ {src.name}: {reason}{detail}")


class JsonReporter:
    """One JSON object per line, flushed at once so a reader sees each step as it happens."""

    def __init__(self, fmt="pdf"):
        self.fmt = fmt

    def emit(self, **event):
        print(json.dumps(event, ensure_ascii=False), flush=True)

    def step(self, src, index):
        labels = steps(self.fmt)
        self.emit(event="step", file=str(src), step=index + 1, of=len(labels), label=labels[index])

    def done(self, src, output, pages, warnings):
        self.emit(event="done", file=str(src), output=str(output), format=self.fmt, pages=pages,
                  warnings=list(warnings))

    def failed(self, src, reason, output=None, problems=(), warnings=()):
        self.emit(event="failed", file=str(src), reason=reason, output=str(output) if output else None,
                  format=self.fmt, problems=list(problems), warnings=list(warnings))
