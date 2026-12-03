"""XANH24_PG_SCHEMA: hợp lệ thì nhận, sai tên thì bỏ qua; SQLite (không đặt DATABASE_URL) không bị ảnh hưởng."""
import importlib, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))

def load(schema):
    tmp = tempfile.mkdtemp()
    os.environ.update(XANH24_DATA_DIR=tmp, XANH24_DB=os.path.join(tmp, "t.db"))
    for k in [k for k in os.environ if k.endswith("_URL") or k == "DATABASE_URL"]:
        os.environ.pop(k)
    if schema is None:
        os.environ.pop("XANH24_PG_SCHEMA", None)
    else:
        os.environ["XANH24_PG_SCHEMA"] = schema
    sys.modules.pop("db", None)
    return importlib.import_module("db")

assert load(None).PG_SCHEMA == ""; print("  ✓ không đặt → rỗng")
assert load("app").PG_SCHEMA == "app"; print("  ✓ 'app' hợp lệ")
assert load("app_preview").PG_SCHEMA == "app_preview"; print("  ✓ 'app_preview' hợp lệ")
for bad in ('app"; DROP SCHEMA x', "App", "1app", "a-b", "a b"):
    assert load(bad).PG_SCHEMA == "", bad
print("  ✓ tên không hợp lệ/có ký tự nguy hiểm bị bỏ qua")
d = load("app"); assert d.IS_PG is False; d.init_db(); print("  ✓ SQLite vẫn khởi tạo bình thường")
print("OK")
