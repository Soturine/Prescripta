"""Processo isolado que extrai texto de um PDF não confiável.

Lê os bytes em stdin e escreve um único JSON em stdout. Não importa nada da aplicação, não acessa
rede nem banco e nunca executa conteúdo do documento. O processo pai impõe o tempo máximo; em Linux
este processo também limita a própria memória e CPU.
"""

from __future__ import annotations

import io
import json
import sys

MAX_PAGES = 300
MAX_CHARACTERS = 500_000


def _limit_resources() -> None:
    try:
        import resource
    except ImportError:  # Windows: resta o tempo máximo do processo pai.
        return
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))


def _resolve(value):
    return value.get_object() if hasattr(value, "get_object") else value


def _action_is_active(action) -> bool:
    action = _resolve(action)
    return hasattr(action, "get") and str(action.get("/S")) in {
        "/JavaScript",
        "/Launch",
        "/SubmitForm",
        "/ImportData",
    }


def _has_active_content(reader, pages) -> bool:
    root = _resolve(reader.trailer["/Root"])
    names = _resolve(root.get("/Names")) or {}
    if "/JavaScript" in names or "/EmbeddedFiles" in names or "/AA" in root:
        return True
    if _action_is_active(root.get("/OpenAction")):
        return True
    for page in pages:
        if "/AA" in page:
            return True
        for annotation in _resolve(page.get("/Annots")) or []:
            annotation = _resolve(annotation)
            if not hasattr(annotation, "get"):
                continue
            if str(annotation.get("/Subtype")) in {"/FileAttachment", "/RichMedia", "/Movie"}:
                return True
            if "/AA" in annotation or _action_is_active(annotation.get("/A")):
                return True
    return False


def _has_images(page) -> bool:
    resources = _resolve(page.get("/Resources")) or {}
    objects = _resolve(resources.get("/XObject")) or {}
    return any(str(_resolve(objects[name]).get("/Subtype")) == "/Image" for name in objects)


def _page_text(page) -> str:
    try:
        # `layout` mantém valor, unidade e referência na mesma linha da tabela. Texto girado não é
        # descartado: perder uma página em silêncio é pior do que ler fora de ordem.
        text = page.extract_text(extraction_mode="layout", layout_mode_strip_rotated=False)
    except Exception:
        text = ""
    return text if text.strip() else page.extract_text()


def extract(data: bytes) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        return {"error": "encrypted"}
    total = len(reader.pages)
    if total == 0:
        return {"error": "malformed"}
    selected = [reader.pages[index] for index in range(min(total, MAX_PAGES))]
    if _has_active_content(reader, selected):
        return {"error": "active_content"}
    pages, used = [], 0
    for number, page in enumerate(selected, start=1):
        if used >= MAX_CHARACTERS:
            break
        try:
            text = "\n".join(line.rstrip() for line in _page_text(page).splitlines())
        except Exception:
            pages.append({"number": number, "status": "failed", "text": ""})
            continue
        text = text.replace("\f", "\n").replace("\x00", "").strip("\n")
        status = "processed"
        if not text.strip():
            status = "needs_ocr" if _has_images(page) else "empty"
        elif used + len(text) > MAX_CHARACTERS:
            text, status = text[: MAX_CHARACTERS - used], "truncated"
        used += len(text)
        pages.append({"number": number, "status": status, "text": text})
    return {"pages_total": total, "pages": pages}


def main() -> int:
    _limit_resources()
    try:
        result = extract(sys.stdin.buffer.read())
    except Exception:
        result = {"error": "malformed"}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
