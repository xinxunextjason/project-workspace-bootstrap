"""Render the Workspace or serve the versioned prototype sources."""
import argparse
import base64
import hmac
import html
import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "prototypes"
PART = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]*")
LISTS = {"product_spec", "ui_spec", "changes", "change_pool", "snapshots"}
SECTIONS = {"product_spec": "产品 Spec", "ui_spec": "UI 交互 Spec", "changes": "变更历史",
            "change_pool": "Spec 变更池", "snapshots": "原型快照"}


def get_json(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def prototype_file(route):
    if not route or any(not PART.fullmatch(part) or part in {".", ".."} for part in route.split("/")):
        raise ValueError("原型路径无效")
    path = (CONTENT / route).resolve()
    if not path.is_relative_to(CONTENT):
        raise ValueError("原型路径超出项目范围")
    return path


def validate_shape(value, schema, path="$"):
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path} 必须是对象")
        for field in schema.get("required", []):
            if field not in value:
                raise ValueError(f"{path}.{field} 缺少必填值")
        for field, constraint in schema.get("properties", {}).items():
            if field in value:
                validate_shape(value[field], constraint, f"{path}.{field}")
    elif kind == "array":
        if not isinstance(value, list):
            raise ValueError(f"{path} 必须是列表")
        for number, item in enumerate(value):
            validate_shape(item, schema.get("items", {}), f"{path}[{number}]")
    elif kind == "string":
        if not isinstance(value, str) or len(value) < schema.get("minLength", 0):
            raise ValueError(f"{path} 必须是有效的字符串")


def validate():
    data = get_json("workspace.json")
    schema = json.loads((ROOT / "docs" / "workspace.schema.json").read_text())
    validate_shape(data, schema)
    if not isinstance(data["facts"], list) or not isinstance(data["phases"], list):
        raise ValueError("阶段和业务事实池必须是列表")
    unique((phase["id"] for phase in data["phases"]), "阶段")
    for phase in data["phases"]:
        unique((product["id"] for product in phase["products"]), "产品")
        for product in phase["products"]:
            unique((version["version"] for version in product["versions"]), "产品版本")
            for version in product["versions"]:
                if not all(isinstance(version[key], list) for key in LISTS):
                    raise ValueError("版本下的 Spec、变更及快照应为列表")
                if not prototype_file(version["prototype"] + "/index.html").is_file():
                    raise ValueError("未找到可编辑原型源文件")
                for snapshot in version["snapshots"]:
                    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("prototype"), str):
                        raise ValueError("快照需包含 prototype 路径")
                    if not prototype_file(snapshot["prototype"] + "/index.html").is_file():
                        raise ValueError("快照缺少原型入口")
    staff = get_json("staff.json")
    if set(staff) != {"planner", "executor", "recorder"}:
        raise ValueError("需要登记编排、执行和记录三岗")
    if any(staff[role]["id"] != data["project_id"] + ":" + role for role in staff):
        raise ValueError("角色与项目不匹配")
    return data


def unique(values, label):
    names = list(values)
    if len(names) != len(set(names)):
        raise ValueError(f"{label}重复")


def escape(value):
    return html.escape(str(value))


def records(label, values):
    if not values:
        return f"<details><summary>{escape(label)}（0）</summary><p>暂无记录</p></details>"
    rows = []
    for item in values:
        value = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False, indent=2)
        rows.append(f"<li><pre>{escape(value)}</pre></li>")
    return f"<details open><summary>{escape(label)}（{len(values)}）</summary><ul>{''.join(rows)}</ul></details>"


def render(data, prototype_base):
    sections = [records("业务事实池", data["facts"])]
    for phase in data["phases"]:
        sections.append(f"<h2>{escape(phase['name'])}</h2>")
        for product in phase["products"]:
            for version in product["versions"]:
                sections.append(f"<h3>{escape(product['name'])} · {escape(version['version'])}</h3>")
                link = f"{prototype_base}/prototypes/{version['prototype']}/"
                sections.append(f'<p><a href="{escape(link)}">打开交互原型</a></p>')
                sections += [records(label, version[key]) for key, label in SECTIONS.items()]
    content = "".join(sections)
    title = escape(data["name"])
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Workspace</title><style>
body{{margin:0;background:#f6f8fc;color:#17233c;font:16px system-ui,sans-serif}}
main{{max-width:860px;margin:auto;padding:48px 22px}}h1{{margin:12px 0 28px}}
details{{background:white;border:1px solid #dae2f0;border-radius:10px;padding:14px 16px;margin:10px 0}}
summary{{cursor:pointer}}a{{color:#2448b5}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}
</style><main><h1>{title} · Workspace</h1>{content}</main><script src="/refresh.js" defer></script></html>
"""


REFRESH = b"""(() => {
  let current;
  async function check() {
    try {
      const res = await fetch('/revision.json', {cache: 'no-store'});
      if (!res.ok) return;
      const {revision} = await res.json();
      if (current && revision !== current) location.reload();
      current = revision;
    } catch {}
  }
  check();
  setInterval(check, 10000);
})();"""


def handler(role, data, revision, secret, prototype_base):
    class WorkspaceHandler(BaseHTTPRequestHandler):
        def send(self, code, body, content_type="text/plain; charset=utf-8", extra=()):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/healthz":
                return self.send(200, b"ok")
            if secret:
                expected = b"Basic " + base64.b64encode(f"workspace:{secret}".encode())
                supplied = self.headers.get("Authorization", "").encode()
                if not hmac.compare_digest(expected, supplied):
                    return self.send(401, b"Authentication required",
                                     extra=[("WWW-Authenticate", 'Basic realm="Workspace"')])
            if path == "/revision.json":
                body = json.dumps({"role": role, "revision": revision}).encode()
                return self.send(200, body, "application/json")
            if role != "prototype" and path == "/":
                return self.send(200, render(data, prototype_base).encode(), "text/html; charset=utf-8")
            if role != "prototype" and path == "/refresh.js":
                return self.send(200, REFRESH, "text/javascript")
            if role == "prototype" and path == "/":
                return self.send(200, b"Prototype preview; use the version link from the Workspace.")
            if role != "board" and path.startswith("/prototypes/"):
                route = path.removeprefix("/prototypes/")
                if route.endswith("/"):
                    route += "index.html"
                try:
                    file = prototype_file(route)
                except ValueError:
                    return self.send(404, b"Not found")
                if file.is_file():
                    content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
                    return self.send(200, file.read_bytes(), content_type)
            return self.send(404, b"Not found")
    return WorkspaceHandler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    args = parser.parse_args()
    data = validate()
    if args.validate:
        print("Workspace validated")
        return
    role = os.environ.get("SITE_ROLE", "local")
    access = os.environ.get("SITE_ACCESS", "private")
    secret = os.environ.get("WORKSPACE_HTTP_TOKEN", "")
    base = os.environ.get("PROTOTYPE_BASE", "")
    if role not in {"local", "board", "prototype"} or access not in {"private", "public"}:
        raise ValueError("站点角色或访问设置无效")
    if role != "local" and access == "private" and len(secret) < 24:
        raise ValueError("私有站点访问凭据缺失")
    if role == "board" and not re.fullmatch(r"https://[a-z0-9][a-z0-9.-]*\.up\.railway\.app", base):
        raise ValueError("看板缺少固定的原型服务地址")
    revision = os.environ.get("RAILWAY_GIT_COMMIT_SHA", os.environ.get("WORKSPACE_REVISION", "local"))
    bind = "127.0.0.1" if role == "local" else "0.0.0.0"
    ThreadingHTTPServer((bind, args.port), handler(role, data, revision, secret, base)).serve_forever()


if __name__ == "__main__":
    main()
