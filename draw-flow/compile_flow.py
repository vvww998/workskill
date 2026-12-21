"""Pure JSON to offline frames. No evaluation of input code."""
import json
import re


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "JSON 字段或节点 ID 重复")
    return obj


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def text(v):
    return isinstance(v, str) and bool(v.strip())


def fields(obj, keys):
    check(isinstance(obj, dict), "应为 JSON 对象")
    extra = obj.keys() - set(keys.split())
    check(not extra, f"未知字段 {extra}")


def scene(g, project, quick):
    fields(g, "title desc source nodes edges cases initial")
    title = g.get("title", project)
    check(text(title) and isinstance(g.get("nodes"), dict) and g["nodes"], "缺少场景或节点")
    nodes, defaults, edges, lookup = {}, {}, [], {}
    for key, v in g["nodes"].items():
        check(key!="end" and re.fullmatch("[A-Za-z][A-Za-z0-9_]*", key), f"非法节点 {key}")
        if isinstance(v, str):
            v = [v]
        if isinstance(v, list):
            check(1 <= len(v) <= 4, "节点简写为 [名称,行号,说明,变化]")
            v = dict(zip(["name", "line", "desc", "changes"], v))
        fields(v, "name source line desc changes")
        source = v.get("source", g.get("source", "业务描述"))
        if v.get("line") is not None:
            source = f"{source}:{v['line']}"
        nodes[key] = [v.get("name"), source, v.get("desc", v.get("name"))]
        defaults[key] = v.get("changes", {})
        check(all(map(text, nodes[key])) and isinstance(defaults[key], dict), f"节点格式错误 {key}")

    def connect(a, b, label=""):
        check(a in nodes and b in nodes and isinstance(label, str), f"非法边 {a} → {b}")
        check((a,b) not in lookup, f"重复边 {a} → {b}")
        lookup[a,b] = len(edges)
        edges.append([a,b,label])

    for edge in g.get("edges", []):
        check(isinstance(edge, list) and len(edge) in (2,3), f"非法边 {edge}")
        connect(*edge)
    cases = []
    check(isinstance(g.get("cases"), list) and g["cases"], "至少需要一条用例")
    for case in g["cases"]:
        fields(case, "name title path initial expect")
        label = case.get("name", case.get("title"))
        path = case.get("path")
        check(text(label) and isinstance(path, (str,list)) and path, "用例缺少名称或路径")
        initial = {**g.get("initial", {}), **case.get("initial", {})}
        state = {} if quick else initial.copy()
        last, time, frames, ids = None, 0, [], []
        for item in ([path] if isinstance(path, str) else path):
            step = {"node":item} if isinstance(item, str) else item
            fields(step, "node note at changes log")
            raw = step.get("node")
            check(text(raw), f"{label} 步骤缺少节点")
            keys = raw.split()
            check(len(keys)==1 or len(step)==1, "携带参数时一次只能指定一个节点")
            for key in keys:
                where = f"{label} 第 {len(ids)+1} 步"
                check(key in nodes, f"{where} 未定义节点 {key}")
                at = step.get("at", time)
                check(type(at) is int and at >= time, f"{where} at 应为不递减整数毫秒")
                time = at
                if last and (last,key) not in lookup:
                    check("edges" not in g, f"{where} 缺少连线 {last} → {key}")
                    connect(last,key)
                index = lookup.get((last,key), -1)
                branch = edges[index][2] if index >= 0 else ""
                note, log = step.get("note", nodes[key][2]), step.get("log", "")
                delta = step.get("changes", {})
                check(text(note) and isinstance(log,str) and isinstance(delta,dict), f"{where} 说明或变量错误")
                if not quick:
                    # 每步创建新快照，后续覆盖不会修改历史。
                    state = {**state, **defaults[key], **delta}
                frames.append(dict(id=key,edge=index,reason=note,note=branch,log=log,
                                   state=state,at=time,f={"op":branch}))
                last = key
                ids.append(key)
        expected = case.get("expect", {})
        check(isinstance(expected, dict), f"{label} expect 应为终态字段对象")
        if not quick:
            for k,v in expected.items():
                check(k in state and compact(state[k])==compact(v), f"{label} 终态不符 {k} 期望 {v} 实际 {state.get(k)}")
        cases.append(dict(title=label,initial={} if quick else initial,frames=frames,ids=ids))
    return dict(title=title,desc=g.get("desc",""),nodes=nodes,edges=edges,cases=cases,project=project)


def markdown(graphs):
    def clean(s):
        return re.sub(r'["<>&|\x60\r\n]', lambda m: "#"+str(ord(m[0]))+";", s)
    out = ["# "+graphs[0]["project"], "", "按预设路径回放。时间为模拟毫秒。"]
    for g in graphs:
        out += ["", "## "+g["title"]]
        if g["desc"] != g["title"]:
            out += ["", g["desc"]]
        out += ["", "\x60\x60\x60mermaid", "flowchart TD"]
        for k,(title,_,_) in g["nodes"].items():
            left,right = "{}" if sum(a==k for a,_,_ in g["edges"])>1 else "[]"
            out.append(f'    {k}{left}"{clean(title)}"{right}')
        for a,b,label in g["edges"]:
            part = f' -- "{clean(label)}"' if label else ""
            out.append(f"    {a}{part} --> {b}")
        out += ["\x60\x60\x60", "", "### 用例与终态", ""]
        for c in g["cases"]:
            out.append("- "+c["title"]+" · "+" → ".join(c["ids"])+" · "+compact(c["frames"][-1]["state"]))
        out += ["", "### 节点来源", ""]
        out.extend(f"- {k} · {t} · {src} · {info}" for k,(t,src,info) in g["nodes"].items())
    return "\n".join(out)+"\n"


def compile_json(raw, quick):
    data = json.loads(raw, object_pairs_hook=unique)
    check(isinstance(data,dict), "输入须为 JSON 对象")
    if "graphs" in data:
        fields(data, "title graphs")
    project = data.get("title", "流程回放")
    scenes = data.get("graphs", [data])
    check(text(project) and isinstance(scenes,list) and scenes, "缺少标题或场景")
    return [scene(g,project,quick) for g in scenes]

