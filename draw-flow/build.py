"""生成完全离线的流程回放；--test 使用真实浏览器检查每一步。"""
import argparse, pathlib, shutil, subprocess, tempfile, os, re
P = pathlib.Path
args = argparse.ArgumentParser()
args.add_argument("model", type=P)
args.add_argument("output", type=P)
args.add_argument("--test", action="store_true")
args.add_argument("--mode", choices=["standard","quick","simulation"])
args.add_argument("--html-only", action="store_true")
a = args.parse_args()
mode = a.mode or ("simulation" if a.model.suffix.lower()==".js" else "standard")
if a.output.suffix.lower() != ".html" or a.output.resolve()==a.model.resolve():
    args.error("输出应为独立的 .html 文件")
raw = a.model.read_text(encoding="utf-8-sig")
template = P(__file__).with_name("player.html").read_text(encoding="utf-8-sig")
doc = None
if mode == "simulation":
    if a.model.suffix.lower() != ".js":
        args.error("仿真模式仅支持可信 .js 模型")
    model = raw.strip().removesuffix(";")
    if re.search(r"</script", model, re.I):
        args.error("模型中请使用转义形式 <\\/script")
else:
    from compile_flow import compile_json, compact, markdown
    try:
        graphs = compile_json(raw, mode=="quick")
        # JSON.parse 保留普通数据语义，避免 JS 对象字面量将特殊键解释为原型。
        model = "JSON.parse("+compact(compact(graphs)).replace("<",r"\u003c")+")"
        if not a.html_only:
            doc = markdown(graphs)
    except (ValueError, TypeError, KeyError) as error:
        args.error(str(error))
    cases = [c for g in graphs for c in g["cases"]]
    print(mode,len(graphs),"graphs",len(cases),"cases",sum(len(c["ids"]) for c in cases),"steps")
    template = template.replace("验证全部","检查路径")
    if mode=="quick":
        template = template.replace("<h3>变量变化</h3>",'<div hidden>').replace("</details>","</details></div>")
html = template.replace("/*MODEL*/", model).replace("<!--MODE-->",dict(standard="标准 · 路径回放",quick="快速回放",simulation="仿真 · 状态机")[mode])
if a.test:
    browser = os.getenv("FLOW_BROWSER") or next((p for p in [
        shutil.which("chromium"), shutil.which("google-chrome"), shutil.which("chrome"),
        "C:/Program Files/Google/Chrome/Application/chrome.exe",
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    ] if p and P(p).exists()), None)
    if not browser:
        raise SystemExit("请设置 FLOW_BROWSER 为 Chrome 或 Edge 路径")
    probe = r"""<script>
try{
 const g=document.getElementById("graph"),c=document.getElementById("cases");
 function ok(v,m){if(!v)throw Error(m)}
 function click(id){document.getElementById(id).click();ok(!document.getElementById("error").textContent,id)}
 let total=0;
 for(let i=0;i<g.length;i++){
 g.selectedIndex=i;g.onchange();
 for(let j=0;j<c.length;j++){
 c.selectedIndex=j;c.onchange();
 const source=D29Debug.graphs[i].cases[j];const expected=source.ids||source.steps.flatMap(s=>s.expect.split(" "));
 const test=(id,k)=>{
 if(source.frames){
 const state=JSON.parse(document.getElementById('state').textContent);
 ok(JSON.stringify(state)===JSON.stringify(source.frames[k-1].state),"变量快照 "+id);
 }
 const items=document.querySelectorAll(".current"),b=items[0],v=document.getElementById("view").getBoundingClientRect();
 ok(items.length===1&&b.dataset.node===id&&D29Debug.index===k,"节点 "+id);
 const r=b.querySelector("rect"),p=r.getBoundingClientRect();
 ok(p.top>=v.top-1&&p.bottom<=v.bottom+1&&p.left>=v.left-1&&p.right<=v.right+1,"视口 "+id);
 ok(getComputedStyle(r).fill==="rgb(22, 78, 214)"&&b.textContent.includes("当前 "+k+" ·"),"高亮 "+id);
 if(k>1)ok(document.querySelectorAll("path.live").length===1&&Number(document.querySelector("path.live").dataset.edge)===D29Debug.frames[k-1].edge,"连线 "+id);
 };
 expected.forEach((id,k)=>{click("step");test(id,k+1);total++});
 if(expected.length>1){click("back");test(expected.at(-2),expected.length-1)}
 click("reset");ok(!document.querySelector(".current,.done,.live"),"重置");click("end");test(expected.at(-1),expected.length);
 }}
 ok(total>0,"没有步骤");click("all");ok(!document.getElementById("results").textContent.includes("×"),"批量");
 click("reset");click("auto");
 setTimeout(()=>{
 try{
 ok(D29Debug.index===1,"自动播放");document.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));
 const id=D29Debug.index;document.querySelector(".current").dispatchEvent(new MouseEvent("click"));
 ok(document.getElementById("inspect").textContent&&D29Debug.index===id,"查看来源");
 setTimeout(()=>{document.body.textContent=D29Debug.index===id?"FLOW_OK_"+total:"FLOW_FAIL pause"},1200);
 }catch(e){document.body.textContent="FLOW_FAIL "+e.message}
 },1250);
}catch(e){document.body.textContent="FLOW_FAIL "+e.message+" "+document.getElementById("error").textContent}
</script>"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        page = P(d)/"test.html"
        page.write_text(html.replace("</html>",probe+"</html>"),encoding="utf8")
        for size in ["1280,760","420,740"]:
            result = subprocess.run([browser,"--headless=new","--disable-gpu","--no-first-run",
                "--user-data-dir="+d+"/profile","--window-size="+size,"--virtual-time-budget=3500","--dump-dom",page.as_uri()],
                capture_output=True, timeout=45)
            dom = result.stdout.decode("utf8","replace")
            match = re.search(r"<body>FLOW_OK_(\d+)",dom)
            if not match:
                raise SystemExit(size+" "+dom[-330:]+" "+result.stderr.decode("utf8","replace")[-140:])
            print(size,match[1],"steps OK")
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(html, encoding="utf8")


if doc is not None:
    a.output.with_suffix(".md").write_text(doc,encoding="utf8")
