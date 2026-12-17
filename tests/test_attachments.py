"""Tests for chat attachments in study groups and file reading in the AI assistant."""
import io
import json
import zipfile

import pytest

from services import auth_service, file_reader, file_service, group_service, ai_service


def make_user(db, name, role="student"):
    user, _ = auth_service.register_user(db, name, f"{name}@t.edu", "passw0rd", name.title(), role)
    return {"id": user.id, "role": role}


@pytest.fixture
def world(tmp_db):
    owner, member, outsider = (make_user(tmp_db, n) for n in ("own", "mem", "out"))
    group, err = group_service.create_group(tmp_db, "Algo", "d", None, owner["id"])
    assert err is None
    group_service.join_group(tmp_db, group["id"], member["id"])
    return {"db": tmp_db, "gid": group["id"], "owner": owner, "member": member, "outsider": outsider}


# ---- group chat -----------------------------------------------------------
def test_member_can_send_file_and_read_it_back(world):
    w = world
    assert group_service.post_message(w["db"], w["gid"], w["member"], "notes", [("a.pdf", b"%PDF-data")]) is None
    msg = group_service.list_messages(w["db"], w["gid"])[0]
    assert msg["body"] == "notes" and msg["files"][0]["name"] == "a.pdf"
    name, mime, data = group_service.read_attachment(w["db"], w["gid"], msg["files"][0]["id"], w["owner"])
    assert (name, data) == ("a.pdf", b"%PDF-data") and mime == "application/pdf"


def test_file_only_message_allowed_and_text_only_still_works(world):
    w = world
    assert group_service.post_message(w["db"], w["gid"], w["member"], "", [("p.png", b"\x89PNG....")]) is None
    assert group_service.post_message(w["db"], w["gid"], w["member"], "hi") is None
    assert group_service.post_message(w["db"], w["gid"], w["member"], "  ") == "Message cannot be empty."
    kinds = [m["files"][0]["kind"] if m["files"] else None for m in group_service.list_messages_chronological(w["db"], w["gid"])]
    assert kinds == ["image", None]


def test_outsider_cannot_post_or_read(world):
    w = world
    assert group_service.post_message(w["db"], w["gid"], w["outsider"], "x", [("a.txt", b"hi")]) == "Join this group to participate."
    group_service.post_message(w["db"], w["gid"], w["member"], "x", [("a.txt", b"hi")])
    fid = group_service.list_messages(w["db"], w["gid"])[0]["files"][0]["id"]
    assert group_service.read_attachment(w["db"], w["gid"], fid, w["outsider"])[2] is None


def test_attachment_of_other_group_is_not_readable(world):
    w = world
    other, _ = group_service.create_group(w["db"], "Other", "d", None, w["owner"]["id"])
    group_service.post_message(w["db"], w["gid"], w["member"], "x", [("a.txt", b"hi")])
    fid = group_service.list_messages(w["db"], w["gid"])[0]["files"][0]["id"]
    assert group_service.read_attachment(w["db"], other["id"], fid, w["owner"])[2] is None


@pytest.mark.parametrize("name", ["virus.exe", "setup.MSI", "run.bat"])
def test_blocked_extensions_rejected(world, name):
    w = world
    err = group_service.post_message(w["db"], w["gid"], w["member"], "", [(name, b"MZ")])
    assert err and "not allowed" in err
    assert group_service.list_messages(w["db"], w["gid"]) == []


def test_limits(world, monkeypatch):
    w = world
    monkeypatch.setenv("GROUP_MAX_FILE_MB", "1")
    assert "larger than 1 MB" in group_service.post_message(w["db"], w["gid"], w["member"], "", [("big.bin", b"0" * (1024 * 1024 + 1))])
    many = [(f"f{i}.txt", b"x") for i in range(6)]
    assert "up to 5 files" in group_service.post_message(w["db"], w["gid"], w["member"], "", many)
    assert "empty" in group_service.post_message(w["db"], w["gid"], w["member"], "", [("e.txt", b"")])


def test_path_traversal_name_is_neutralised(world):
    w = world
    group_service.post_message(w["db"], w["gid"], w["member"], "", [("../../etc/passwd", b"x")])
    f = group_service.list_messages(w["db"], w["gid"])[0]["files"][0]
    assert f["name"] == "passwd"
    root = file_service.uploads_root(w["db"])
    assert all(root in p.parents for p in root.rglob("*") if p.is_file())


def test_deleting_group_removes_files(world):
    w = world
    group_service.post_message(w["db"], w["gid"], w["member"], "", [("a.txt", b"hi")])
    folder = file_service.group_dir(w["db"], w["gid"])
    assert any(folder.iterdir())
    assert group_service.delete_group(w["db"], w["gid"], w["owner"]) is None
    assert not folder.exists()


# ---- file reader ------------------------------------------------------------
def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, c in files.items():
            z.writestr(n, c)
    return buf.getvalue()


def test_reads_text_code_and_arabic_cp1256():
    assert file_reader.read_upload("a.py", b"print('hi')")["text"] == "print('hi')"
    ar = file_reader.read_upload("n.txt", "مرحبا بالعالم".encode("cp1256"))
    assert ar["kind"] == "text" and ar["text"] == "مرحبا بالعالم"
    assert file_reader.read_upload("noext", "plain".encode())["kind"] == "text"


def test_reads_docx_pptx_xlsx_ipynb_zip():
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    docx = _zip({"word/document.xml": f'<w:document {w}><w:body><w:p><w:r><w:t>Hello Word</w:t></w:r></w:p></w:body></w:document>'})
    assert "Hello Word" in file_reader.read_upload("a.docx", docx)["text"]
    a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    pptx = _zip({"ppt/slides/slide1.xml": f'<p {a}><a:p><a:r><a:t>Slide one</a:t></a:r></a:p></p>'})
    assert "Slide 1" in file_reader.read_upload("a.pptx", pptx)["text"]
    from openpyxl import Workbook
    wb = Workbook(); wb.active.append(["name", "score"]); wb.active.append(["Sara", 90])
    buf = io.BytesIO(); wb.save(buf)
    assert "Sara\t90" in file_reader.read_upload("a.xlsx", buf.getvalue())["text"]
    nb = json.dumps({"cells": [{"cell_type": "code", "source": ["x = 1"]}]}).encode()
    assert "x = 1" in file_reader.read_upload("a.ipynb", nb)["text"]
    res = file_reader.read_upload("a.zip", _zip({"readme.md": "# Hi", "img.bin": b"\x00\x01"}))
    assert "readme.md" in res["text"] and "# Hi" in res["text"]


def test_pdf_text_is_read():
    import pymupdf
    doc = pymupdf.open(); doc.new_page().insert_text((72, 72), "Lecture 5: Trees and graphs")
    res = file_reader.read_upload("LEC 5.pdf", doc.tobytes())
    assert res["kind"] == "text" and "Trees and graphs" in res["text"]


def test_scanned_pdf_is_sent_as_page_images():
    import pymupdf
    from PIL import Image
    png = io.BytesIO(); Image.new("RGB", (600, 800), (240, 240, 240)).save(png, "PNG")
    doc = pymupdf.open()
    for _ in range(6):
        page = doc.new_page(width=600, height=800); page.insert_image(page.rect, stream=png.getvalue())
    res = file_reader.read_upload("scan.pdf", doc.tobytes())
    assert res["kind"] == "image" and res["note"] == "pdf_as_images" and len(res["pages"]) == file_reader.PDF_IMAGE_PAGES


def test_unreadable_file_reason_reaches_the_model(monkeypatch):
    _configure(monkeypatch, "gemini")
    seen = {}
    monkeypatch.setattr(ai_service, "_stream_chunks", _FakeStream(seen))
    files = [{"name": "old.doc", "kind": "binary", "text": "", "chars": 0, "note": "legacy_office"}]
    "".join(ai_service.chat_stream("", [], "explain", attachments=files)[0])
    assert "COULD NOT BE READ" in seen["system"] and "docx" in seen["system"]


def test_image_is_resized_to_jpeg():
    from PIL import Image
    buf = io.BytesIO(); Image.new("RGBA", (3000, 2000), (255, 0, 0, 128)).save(buf, "PNG")
    res = file_reader.read_upload("big.png", buf.getvalue())
    assert res["kind"] == "image" and res["image"]["mime"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(res["image"]["bytes"])).size) <= file_reader.IMAGE_MAX_SIDE


@pytest.mark.parametrize("name,data,note", [
    ("old.doc", b"x", "legacy_office"), ("clip.mp4", b"x", "av"), ("x.bin", b"\x00\x01\x02", "unsupported"),
    ("broken.docx", b"not a zip", "error"), ("e.txt", b"", "empty"), ("bad.png", b"nope", "image_error"),
])
def test_unreadable_files_get_a_note_and_never_raise(name, data, note):
    res = file_reader.read_upload(name, data)
    assert res["note"] == note and res["kind"] == "binary"


# ---- AI request building ---------------------------------------------------------
IMG = {"mime": "image/jpeg", "b64": "QUJD"}


def test_image_wire_formats():
    msg = {"role": "user", "content": "what is this?", "images": [IMG]}
    assert ai_service._wire_message("ollama", msg)["images"] == ["QUJD"]
    anth = ai_service._wire_message("anthropic", msg)["content"]
    assert anth[0]["source"]["data"] == "QUJD" and anth[1]["text"] == "what is this?"
    oai = ai_service._wire_message("gemini", msg)["content"]
    assert oai[1]["image_url"]["url"] == "data:image/jpeg;base64,QUJD"
    assert ai_service._wire_message("groq", {"role": "user", "content": "hi"}) == {"role": "user", "content": "hi"}


class _FakeStream:
    def __init__(self, sink):
        self.sink = sink

    def __call__(self, status, system, messages, max_tokens):
        self.sink.update(status=status, system=system, messages=messages)
        yield "ok"


def _configure(monkeypatch, provider="gemini"):
    monkeypatch.setattr(ai_service, "_load_env_file", lambda: None)
    for k in ("AI_PROVIDER", "AI_MODEL", "AI_VISION_MODEL", "GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AI_PROVIDER", provider)
    monkeypatch.setenv(f"{provider.upper()}_API_KEY", "k")


def test_chat_sends_file_text_and_images_to_vision_model(monkeypatch):
    _configure(monkeypatch, "groq")
    seen = {}
    monkeypatch.setattr(ai_service, "_stream_chunks", _FakeStream(seen))
    files = [{"name": "notes.txt", "kind": "text", "text": "Dijkstra is greedy", "chars": 18, "note": ""},
             {"name": "g.png", "kind": "image", "image": IMG, "text": "", "chars": 0, "note": ""}]
    stream, provider = ai_service.chat_stream("", [], "explain", attachments=files)
    assert "".join(stream) == "ok" and provider == "groq"
    assert "Dijkstra is greedy" in seen["system"] and "notes.txt" in seen["system"]
    assert seen["status"]["model"] == ai_service.GROQ_VISION_MODEL
    assert seen["messages"][-1]["images"] == [IMG]


def test_ollama_without_vision_model_drops_images_and_says_so(monkeypatch):
    _configure(monkeypatch, "gemini")
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setattr(ai_service, "_probe_ollama", lambda: ["llama3.2:3b"])
    seen = {}
    monkeypatch.setattr(ai_service, "_stream_chunks", _FakeStream(seen))
    files = [{"name": "g.png", "kind": "image", "image": IMG, "text": "", "chars": 0, "note": ""}]
    "".join(ai_service.chat_stream("", [], "what is it", attachments=files)[0])
    assert "images" not in seen["messages"][-1] and "cannot see images" in seen["system"]
    monkeypatch.setattr(ai_service, "_probe_ollama", lambda: ["llama3.2:3b", "llava:7b"])
    assert ai_service.vision_model() == "llava:7b"


def test_offline_chat_still_searches_attached_text(monkeypatch):
    monkeypatch.setattr(ai_service, "_load_env_file", lambda: None)
    monkeypatch.setenv("AI_PROVIDER", "none")
    files = [{"name": "n.txt", "kind": "text", "text": "Recursion calls itself until a base case.", "chars": 41, "note": ""}]
    text = "".join(ai_service.chat_stream("", [], "what is recursion", attachments=files)[0])
    assert "Recursion calls itself" in text


def test_long_files_are_trimmed_to_budget(monkeypatch):
    _configure(monkeypatch, "gemini")
    monkeypatch.setenv("AI_FILE_CHARS", "2000")
    seen = {}
    monkeypatch.setattr(ai_service, "_stream_chunks", _FakeStream(seen))
    files = [{"name": "long.txt", "kind": "text", "text": "x" * 50000, "chars": 50000, "note": ""}]
    "".join(ai_service.chat_stream("", [], "sum", attachments=files)[0])
    assert len(seen["system"]) < 6000 and "cut for length" in seen["system"]
